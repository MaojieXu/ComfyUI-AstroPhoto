import asyncio
import ctypes
import json
import sqlite3
from contextlib import closing
from threading import Event

import pytest
from filelock import FileLock
from tests_new.support.http import client_for

from astrophoto_new.api.registry import build_routes
from astrophoto_new.api.router import BASE
from astrophoto_new.app import Application
from astrophoto_new.core.config import AppSettings
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.core.logging import get_logger
from astrophoto_new.database.models.identity import StorageIdentity
from astrophoto_new.storage import initialization
from astrophoto_new.storage.layout import StorageLayout


def app(root):
    return Application(AppSettings(extension_id="test", version="1", data_home=root), trusted_local=True, services=lambda db: db)


def snapshot(root):
    return {p.relative_to(root): (p.stat().st_mtime_ns, p.read_bytes()) for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("existing", [True, False])
def test_exclusive_open_and_reopen(tmp_path, existing):
    root = tmp_path / ".astrophoto"
    if existing:
        root.mkdir()
    layout = StorageLayout(root)
    layout.lock.touch()

    async def exercise():
        first, second = app(root), app(root)
        await first.start()
        try:
            identity = first.storage.instance_id
            assert identity and json.loads(layout.identity.read_bytes()) == {"instance_id": identity}
            with first.storage.acquire() as binding, binding.services.read() as session:
                assert session.get(StorageIdentity, 1).instance_id == identity
            before = snapshot(root)
            await second.start()
            assert second.storage.reason == "storage_in_use"
            await second.close()
            assert before == snapshot(root)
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
        left, right = app(tmp_path / "left"), app(tmp_path / "right")
        for instance in (left, right):
            await instance.start()
            assert instance.storage.status == "ready"
            await instance.close()
        layout = left.storage.layout
        layout.database.write_bytes(right.storage.layout.database.read_bytes())
        before = layout.database.read_bytes()
        failed = app(layout.root)
        await failed.start()
        assert failed.storage.status == "unavailable"
        assert not failed.storage.instance_id
        assert before == layout.database.read_bytes()
        await failed.close()

    asyncio.run(exercise())


@pytest.mark.parametrize("failure", ["competing", "denied"])
def test_failed_publication_never_overwrites(tmp_path, monkeypatch, failure):
    root = tmp_path / "data"
    publish = initialization.rename_noreplace

    def race(stage, destination):
        if failure == "denied":
            raise PermissionError
        destination.mkdir()
        (destination / "original").write_bytes(b"keep")
        publish(stage, destination)

    monkeypatch.setattr(initialization, "rename_noreplace", race)

    async def exercise():
        failed = app(root)
        await failed.start()
        assert failed.storage.status == "unavailable"
        assert not (root / "logs").exists()
        if failure == "competing":
            assert (root / "original").read_bytes() == b"keep"
        else:
            assert not root.exists()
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
                with binding.services.read() as session:
                    assert session.get(StorageIdentity, 1)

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
        logger = get_logger("test.degraded")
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


def test_untyped_identity_degrades_storage_without_repair(tmp_path):
    async def exercise():
        initial = app(tmp_path)
        await initial.start()
        path = initial.storage.layout.database
        await initial.close()
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DROP TABLE storage_identity")
            db.execute("CREATE TABLE storage_identity(id INTEGER NOT NULL PRIMARY KEY CHECK(id=1), instance_id NOT NULL)")
        instance = app(tmp_path)
        await instance.start()
        try:
            async with client_for(*build_routes(instance), runtime=instance.runtime) as http:
                response = await http.get(BASE + "/status", headers={"X-AstroPhoto-Local": "1"})
                assert response.status == 200
                data = await response.json()
                assert data["status"] == "degraded" and data["storage"]["status"] == "unavailable"
            with FileLock(instance.storage.layout.lock, timeout=0), closing(sqlite3.connect(path)) as db:
                assert db.execute("PRAGMA table_info(storage_identity)").fetchall()[1][2] == ""
        finally:
            await instance.close()

    asyncio.run(exercise())
