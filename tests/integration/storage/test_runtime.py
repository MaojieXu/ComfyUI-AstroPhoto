import asyncio
import ctypes
import json
import os
from pathlib import Path
from threading import Event

import pytest
from filelock import FileLock
from tests.support.http import client_for

from astrophoto.api.registry import build_routes
from astrophoto.api.router import BASE
from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.logging import get_module_logger
from astrophoto.database.models.identity import LibraryIdentityRecord
from astrophoto.services.environment.service import _check_home
from astrophoto.storage.library import postgres
from astrophoto.storage.library.layout import StorageLayout


def app(root):
    return Application(RuntimeAppSettings(data_home=root), trusted_local=True, services=lambda db, layout: db)


def snapshot(root):
    return {p.relative_to(root): (p.stat().st_mtime_ns, p.read_bytes()) for p in root.rglob("*") if p.is_file()}


def test_home_selection_ignores_write_predictions(tmp_path, monkeypatch):
    target = tmp_path / "other"
    monkeypatch.setattr(os, "access", lambda *args, **kwargs: False)
    _check_home(tmp_path / "current", target)
    assert not target.exists()
    target.mkdir()
    _check_home(tmp_path / "current", target)
    assert not list(target.iterdir())


def test_denied_stage_creation_releases_lock(tmp_path, monkeypatch):
    root = tmp_path / "library"
    mkdir = Path.mkdir
    modes = []

    def deny_stage(path, mode=0o777, parents=False, exist_ok=False):
        """Simulate a denied create without changing any real directory permissions."""
        if path.parent == tmp_path and path.name.startswith(".ap-init-"):
            modes.append(mode)
            raise PermissionError
        mkdir(path, mode, parents, exist_ok)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "mkdir", deny_stage)
        failed = app(root)
        failed.storage.open()
        assert failed.storage.reason == "PermissionError"
        assert modes == [0o777] and not list(root.iterdir())
        with FileLock(StorageLayout(root).lock, timeout=0):
            assert failed.storage.status == "unavailable"


@pytest.mark.parametrize("existing", [True, False])
def test_exclusive_open_and_reopen(tmp_path, existing):
    root = tmp_path / ".astrophoto"
    if existing:
        root.mkdir()
    layout = StorageLayout(root)
    layout.lock.touch()

    async def exercise():
        """Check exclusive ownership followed by a clean reopen."""
        first, second = app(root), app(root)
        await first.start()
        try:
            identity = first.storage.instance_id
            assert identity and json.loads((root / "database/identity.json").read_bytes()) == {"instance_id": identity}
            assert not (root / "config").exists()
            with first.storage.acquire() as binding, binding.services.open_read_session() as session:
                assert session.get(LibraryIdentityRecord, 1).library_instance_id == identity
            before = layout.identity.read_bytes()
            await second.start()
            assert second.storage.reason == "storage_in_use"
            await second.close()
            assert before == layout.identity.read_bytes()
        finally:
            await first.close()
        reopened = app(root)
        await reopened.start()
        assert reopened.storage.instance_id == identity
        assert reopened.runtime.runtime_id != first.runtime.runtime_id
        await reopened.close()

    asyncio.run(exercise())


def test_database_from_another_root_is_not_adopted(tmp_path):
    async def exercise():
        """Reject a library identity belonging to another root."""
        left, right = app(tmp_path / "left"), app(tmp_path / "right")
        for instance in (left, right):
            await instance.start()
            assert instance.storage.status == "ready"
            await instance.close()
        layout = left.storage.layout
        layout.identity.write_bytes(right.storage.layout.identity.read_bytes())
        before = layout.identity.read_bytes()
        failed = app(layout.root)
        await failed.start()
        assert failed.storage.status == "unavailable"
        assert not failed.storage.instance_id
        assert before == layout.identity.read_bytes()
        await failed.close()

    asyncio.run(exercise())


@pytest.mark.parametrize("failure", ["competing", "denied"])
def test_failed_publication_never_overwrites(tmp_path, monkeypatch, failure):
    root = tmp_path / "data"
    publish = postgres.rename_without_replacement

    def race(stage, destination):
        if failure == "denied":
            raise PermissionError
        destination.mkdir()
        (destination / "original").write_bytes(b"keep")
        publish(stage, destination)

    monkeypatch.setattr(postgres, "rename_without_replacement", race)

    async def exercise():
        """Keep a competing database intact and expose no partial publication."""
        failed = app(root)
        await failed.start()
        assert failed.storage.status == "unavailable"
        assert not (root / "logs").exists()
        if failure == "competing":
            assert (root / "database/original").read_bytes() == b"keep"
        else:
            assert not (root / "database").exists()
        await failed.close()

    asyncio.run(exercise())


def test_mapping_rejected_before_root_creation(tmp_path, monkeypatch):
    monkeypatch.setattr(ctypes.windll.kernel32, "GetDriveTypeW", lambda _: 4)
    with pytest.raises(ValueError, match="local volume"):
        StorageLayout(tmp_path / "root").check_volume()
    assert not list(tmp_path.iterdir())


def test_lease_drains_before_release_even_when_close_cancelled(tmp_path):
    async def exercise():
        instance = app(tmp_path)
        await instance.start()
        entered, release = Event(), Event()

        def use():
            with instance.storage.acquire() as binding:
                entered.set()
                assert release.wait(5)
                with binding.services.open_read_session() as session:
                    assert session.get(LibraryIdentityRecord, 1)

        worker = asyncio.create_task(asyncio.to_thread(use))
        assert await asyncio.to_thread(entered.wait, 3)
        closing = asyncio.create_task(instance.close())
        try:
            await asyncio.sleep(0)
            with pytest.raises(AstroPhotoError):
                with instance.storage.acquire():
                    pytest.fail("Acquired during shutdown")
            contender = app(tmp_path)
            await contender.start()
            assert contender.storage.reason == "storage_in_use"
            await contender.close()
            closing.cancel()
            assert not (await asyncio.wait({closing}, timeout=0.05))[0]
        finally:
            release.set()
        await worker
        with pytest.raises(asyncio.CancelledError):
            await closing
        await instance.close()
        reopened = app(tmp_path)
        await reopened.start()
        assert reopened.storage.status == "ready"
        await reopened.close()

    asyncio.run(exercise())


def test_log_failure_preserves_valid_database(tmp_path, capsys):
    async def exercise():
        first = app(tmp_path)
        await first.start()
        identity = first.storage.instance_id
        await first.close()
        logs = tmp_path / "logs"
        logs.rename(tmp_path / "saved")
        logs.touch()
        second = app(tmp_path)
        await second.start()
        assert identity and second.storage.instance_id == identity
        with second.operation() as admitted:
            assert admitted
        logger = get_module_logger("test.degraded")
        logger.error("test.disk_unavailable", error=OSError("private-message"))
        output = capsys.readouterr().err
        assert "test.disk_unavailable" in output and second.runtime.runtime_id in output
        assert "private-message" not in output
        await second.close()
        logger.error("test.after_close")
        assert "test.after_close" not in capsys.readouterr().err
        assert logs.read_bytes() == b""

    asyncio.run(exercise())


def test_foreign_lock_file_is_preserved(tmp_path):
    layout = StorageLayout(tmp_path / "data")
    layout.lock.write_bytes(b"foreign")
    instance = app(layout.root)
    asyncio.run(instance.start())
    assert instance.storage.status == "unavailable"
    assert layout.lock.read_bytes() == b"foreign"
    assert not layout.root.exists()


@pytest.mark.parametrize("target", ["root", "lock"])
def test_junction_cannot_redirect_open(tmp_path, target):
    import _winapi

    layout = StorageLayout(tmp_path / "managed")
    outside = tmp_path / "outside"
    outside.mkdir()
    link = getattr(layout, target)
    _winapi.CreateJunction(str(outside), str(link))
    try:
        instance = app(layout.root)
        asyncio.run(instance.start())
        assert instance.storage.status == "unavailable"
        assert not list(outside.iterdir())
    finally:
        link.rmdir()


def test_cancelled_shutdown_waits_for_admitted_operation(tmp_path):
    async def exercise():
        instance = app(tmp_path)
        await instance.start()
        with instance.operation() as admitted:
            assert admitted
            closing = asyncio.create_task(instance.close())
            await asyncio.sleep(0)
            closing.cancel()
            await asyncio.sleep(0)
            assert not closing.done()
        with pytest.raises(asyncio.CancelledError):
            await closing
        assert instance.storage.status == "closed"

    asyncio.run(exercise())


def test_invalid_version_degrades_storage_without_repair(tmp_path):
    async def exercise():
        """Reject an unsupported library version without modifying it."""
        initial = app(tmp_path)
        await initial.start()
        path = initial.storage.layout.postgres / "PG_VERSION"
        await initial.close()
        path.write_bytes(b"invalid")
        instance = app(tmp_path)
        await instance.start()
        try:
            async with client_for(*build_routes(instance), runtime=instance.runtime) as http:
                response = await http.get(BASE + "/status", headers={"X-AstroPhoto-Local": "1"})
                assert response.status == 200
                data = await response.json()
                assert data["status"] == "degraded" and data["storage"]["status"] == "unavailable"
            with FileLock(instance.storage.layout.lock, timeout=0):
                assert path.read_bytes() == b"invalid"
        finally:
            await instance.close()

    asyncio.run(exercise())
