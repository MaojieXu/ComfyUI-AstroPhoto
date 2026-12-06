"""Exercise the extension's online storage check directly over HTTP."""

import asyncio
from contextlib import contextmanager
import json
import subprocess
import sys
from uuid import UUID

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import pytest

from astrophoto.api.routes import register_routes
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.core.config import AppConfig
from astrophoto.app import AstroPhotoRuntime

INIT = "/astrophoto/v1/storage/init"
STATUS = "/astrophoto/v1/storage"
OPEN = "/astrophoto/v1/storage/open"
LOCAL = {"X-AstroPhoto-Local": "1"}
BROWSER = {**LOCAL, "Sec-Fetch-Site": "same-origin"}


@pytest.fixture
def root(tmp_path, monkeypatch):
    home = tmp_path / "host-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    return tmp_path / "effective-data-root"


@contextmanager
def storage_app(root, *, opened=True, on_ready=None):
    runtime = bootstrap(lambda: True, AppConfig("astrophoto", "0.0.1", root),
                        host_temp=root.parent / "host-temp", on_ready=on_ready)
    if opened:
        runtime.lifecycle.open()
        runtime.lifecycle.wait()
    runtime.trusted_local = True
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)
    try:
        yield app, runtime
    finally:
        runtime.lifecycle.close()
        runtime.runlog.close()


@pytest.fixture
def ready_app(root):
    with storage_app(root) as (app, runtime):
        assert runtime.storage is not None, runtime.storage_error
        yield app


def test_startup_closes_storage_if_final_settings_check_fails(root, monkeypatch):
    import astrophoto.storage.lifecycle as lifecycle_module

    runtime = bootstrap(lambda: True, AppConfig("astrophoto", "0.0.1", root))
    with monkeypatch.context() as patch:
        def fail(_root):
            raise RuntimeError("injected settings failure")

        patch.setattr(lifecycle_module, "load_storage_settings", fail)
        initialize_storage_runtime(runtime, coordinate=True)
    assert runtime.storage is None
    assert runtime.storage_error == "STORAGE_INITIALIZATION_FAILED"

    # A new startup must acquire the same root and instance locks.
    initialize_storage_runtime(runtime, coordinate=True)
    assert runtime.storage is not None, runtime.storage_error
    runtime.storage.close()


def test_final_settings_and_cleanup_failure_keep_root_locked(root, monkeypatch):
    import astrophoto.storage.lifecycle as lifecycle_module
    from astrophoto.core.errors import StorageError
    from astrophoto.storage.data_root import DataRoots

    runtime = bootstrap(lambda: True, AppConfig("astrophoto", "0.0.1", root))
    close = AstroPhotoRuntime.close
    captured = []
    registered = []

    def fail_settings(_root):
        raise RuntimeError("final settings failure")

    def fail_close(storage, *_args, **_kwargs):
        captured.append(storage)
        raise RuntimeError("cleanup failure")

    with monkeypatch.context() as patch:
        patch.setattr(lifecycle_module, "load_storage_settings", fail_settings)
        patch.setattr(AstroPhotoRuntime, "close", fail_close)
        patch.setattr("astrophoto.storage.runtime.atexit.register", registered.append)
        initialize_storage_runtime(runtime, coordinate=True)
    assert runtime.storage is None and runtime.storage_error == "STORAGE_INITIALIZATION_FAILED"
    assert captured[0].root_lock.is_locked and captured[0].instance_lock.is_locked
    assert len(registered) == 1
    with pytest.raises(StorageError) as error:
        DataRoots(root).open(root, lambda path: AstroPhotoRuntime.initialize(path, {}))
    assert error.value.code == "STORAGE_BUSY"
    close(captured[0])
    DataRoots(root).open(root, lambda path: AstroPhotoRuntime.initialize(path, {})).close()


@pytest.mark.parametrize("point", ["before_submit", "after_rejection"])
def test_unscheduled_import_receipt_survives_abrupt_process_exit(tmp_path, point):
    from astrophoto.storage.data_root import DataRoots

    root = tmp_path / "data"
    source = tmp_path / "input.fit"
    source.write_bytes(b"isolated synthetic input")
    script = r'''
import json, os, sys
from pathlib import Path
from astrophoto.assets.imports.schemas import ImageImport
from astrophoto.core.errors import StorageError
from astrophoto.storage.data_root import DataRoots
from astrophoto.app import AstroPhotoRuntime
root, source, point = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
service = DataRoots(root).open(root, lambda path: AstroPhotoRuntime.initialize(path, {}))
def fail(operation_id):
    if point == "before_submit":
        print(json.dumps({"operation_id": operation_id, "task": "IMP-" + operation_id.replace("-", "")[:8].upper()}), flush=True)
        os._exit(23)
    raise RuntimeError("injected scheduler failure")
service.operations.submit = fail
try:
    service.imports.import_catalog([source], ImageImport(kind="image_result", name="Sample"))
except StorageError as error:
    assert error.code == "IMPORT_SCHEDULING_FAILED"
    print(json.dumps(error.details), flush=True)
    os._exit(23)
raise AssertionError("scheduling failure was not reported")
'''
    result = subprocess.run([sys.executable, "-c", script, str(root), str(source), point], capture_output=True,
                            text=True, timeout=60, check=False)
    assert result.returncode == 23, result.stderr
    receipt = json.loads(result.stdout)
    storage = DataRoots(root).open(root, lambda path: AstroPhotoRuntime.initialize(path, {}))
    try:
        status = storage.imports.catalog_status(receipt["task"])
        assert status["operation_id"] == receipt["operation_id"]
        assert status["phase"] == "cancelled" and status["error"]["code"] == "IMPORT_SESSION_ENDED"
        assert source.read_bytes() == b"isolated synthetic input"
        assert storage.library.list_assets({})["items"] == []
    finally:
        storage.close()


def test_http_init_repairs_and_rechecks_the_host_root(root, ready_app):
    manifest = root / "config" / "manifest.json"
    settings = root / "config" / "settings.json"
    workspace_id = json.loads(settings.read_bytes())["workspace"]["default_workspace_id"]
    workspace = root / "storage" / "Local"
    source = workspace / "objects" / "user-file.fit"
    source.write_bytes(b"existing object")
    workspace_marker = workspace / ".astrophoto-workspace.json"
    original = {path: path.read_bytes() for path in (source, manifest, settings, workspace_marker)}
    outputs = workspace / "outputs"
    migrations = root / "runtime" / "migrations"
    assert {path.name for path in root.iterdir()} == {"config", "database", "storage", "runtime"}
    assert outputs.is_dir() and not migrations.exists()

    async def exercise():
        async with TestClient(TestServer(ready_app)) as client:
            request_ids = set()
            for expected_created in ([], [f"storage/{workspace_id}/outputs/"], []):
                if expected_created:
                    outputs.rmdir()
                async with client.post(INIT, json={}, headers=LOCAL) as response:
                    assert response.status == 200
                    receipt = await response.json()
                assert receipt["created"] == expected_created
                assert receipt["status"] == "ready" and receipt["data_root"] == str(root)
                assert receipt["checks"] == dict.fromkeys(("config", "database", "storage", "runtime"), "ready")
                assert "workspaces" not in receipt
                request_ids.add(UUID(receipt["request_id"]))
                assert outputs.is_dir() and not migrations.exists()
            assert len(request_ids) == 3

    asyncio.run(exercise())
    assert {path: path.read_bytes() for path in original} == original


@pytest.mark.parametrize(("filename", "reason"), [
    ("settings.json", "Invalid or missing storage settings"),
    ("manifest.json", "The active Data Root is unavailable or its storage manifest is missing"),
])
def test_http_open_preserves_missing_or_invalid_settings_then_retries(root, filename, reason):
    with storage_app(root) as (_, runtime):
        assert runtime.storage is not None, runtime.storage_error
        config = root / "config" / filename
        original = config.read_bytes()
        source = root / "storage" / "Local" / "outputs" / "user-data.fit"
        source.write_bytes(b"retained")

    database = root / "database" / "assets.db"
    db_bytes = database.read_bytes()
    if filename == "settings.json":
        config.write_bytes(b"{invalid json")
    else:
        config.unlink()

    async def exercise(app, runtime):
        async with TestClient(TestServer(app)) as client:
            response = await client.post(OPEN, json={}, headers=BROWSER)
            assert response.status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            assert runtime.storage is None
            status = await (await client.get(STATUS, headers=LOCAL)).json()
            assert status["status"] == "waiting_user"
            assert status["error"]["code"] == "RECOVERY_REQUIRED"
            assert reason in status["error"]["message"]
            assert str(root) not in status["error"]["message"]
            assert source.read_bytes() == b"retained" and database.read_bytes() == db_bytes
            if filename == "settings.json":
                assert config.read_bytes() == b"{invalid json"
            else:
                assert not config.exists()

            config.write_bytes(original)
            recovered = await client.post(OPEN, json={}, headers=BROWSER)
            assert recovered.status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            assert runtime.lifecycle.status()["status"] == "ready"
            assert source.read_bytes() == b"retained"

    with storage_app(root, opened=False) as (app, runtime):
        asyncio.run(exercise(app, runtime))


def test_http_open_waits_for_browser_and_shares_an_attempt(root):
    from threading import Event

    reached_ready = Event()
    finish_open = Event()
    ready_instances = []

    def on_ready(storage):
        ready_instances.append(storage.workspaces.instance_id)
        reached_ready.set()
        assert finish_open.wait(10)

    async def exercise(app, runtime):
        async with TestClient(TestServer(app)) as client:
            before = await client.get(STATUS, headers=LOCAL)
            assert (await before.json())["status"] == "not_open"
            assert not root.exists()
            for headers in (LOCAL, {**BROWSER, "X-AstroPhoto-Agent": "1"}):
                forbidden = await client.post(OPEN, headers=headers, json={})
                assert forbidden.status == 403 and not root.exists()
            invalid = await client.post(OPEN, headers=BROWSER, json={"path": str(root)})
            assert invalid.status == 422 and not root.exists()

            first = await client.post(OPEN, headers=BROWSER, json={})
            try:
                assert first.status == 202
                assert await asyncio.to_thread(reached_ready.wait, 10)
                opening = await client.get(STATUS, headers=LOCAL)
                assert (await opening.json())["status"] == "opening"
                second = await client.post(OPEN, headers=BROWSER, json={})
                assert second.status == 202
                assert (await second.json())["status"] == "opening"
                assert len(ready_instances) == 1
            finally:
                finish_open.set()
            await asyncio.to_thread(runtime.lifecycle.wait)
            snapshot = await (await client.get(STATUS, headers=LOCAL)).json()
            assert snapshot["database"]["assets"] == "ready"

    with storage_app(root, opened=False, on_ready=on_ready) as (app, runtime):
        asyncio.run(exercise(app, runtime))
    with storage_app(root) as (_app, reopened):
        assert reopened.storage.workspaces.instance_id == ready_instances[0]


@pytest.mark.parametrize(("missing", "missing_settings"), [
    ("database", False), ("database", True), ("workspace", False),
])
def test_open_reports_missing_database_or_default_workspace(root, missing, missing_settings):
    with storage_app(root) as (_app, ready):
        instance_id = ready.storage.workspaces.instance_id
    workspace = root / "storage/Local"
    original_photo = workspace / "objects/kept.fit"
    original_photo.write_bytes(b"retained")
    database = root / "database/assets.db"
    affected = database if missing == "database" else workspace
    retained = root.parent / "restore-later"
    affected.rename(retained)
    settings = root / "config/settings.json"
    if missing_settings:
        settings.unlink()

    async def exercise(app, runtime):
        async with TestClient(TestServer(app)) as client:
            response = await client.post(OPEN, headers=BROWSER, json={})
            assert response.status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            status = await (await client.get(STATUS, headers=LOCAL)).json()
            error = status["error"]
            assert error["details"]["path"] == str(affected)
            if missing == "database":
                assert status["step"] == "preparing_database"
                assert "Restore the original database" in error["message"]
            else:
                assert error["code"] == "WORKSPACE_OFFLINE"
            assert not affected.exists()
            if missing_settings:
                assert not settings.exists()
            retained.rename(affected)
            response = await client.post(OPEN, headers=BROWSER, json={})
            assert response.status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            assert runtime.lifecycle.status()["storage_instance_id"] == instance_id

    with storage_app(root, opened=False) as (app, runtime):
        asyncio.run(exercise(app, runtime))
        assert original_photo.read_bytes() == b"retained"


@pytest.mark.parametrize(("revision", "wal"), [
    (2, False), (3, False), (4, True),
])
def test_development_database_is_rejected(tmp_path, revision, wal):
    import sqlite3
    from contextlib import closing

    from astrophoto.core.errors import StorageError

    root = tmp_path / "data"
    with storage_app(root) as (_app, initial):
        assert initial.storage is not None, initial.storage_error
    path = root / "database/assets.db"
    path.unlink()
    original = tmp_path / "original.fit"
    original.write_bytes(b"unmanaged source")
    with closing(sqlite3.connect(path)) as conn:
        if wal:
            conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript("""
            CREATE TABLE assets (id TEXT PRIMARY KEY, original_path TEXT NOT NULL);
        """)
        conn.execute(f"PRAGMA user_version={revision}")
        conn.execute("INSERT INTO assets VALUES ('old', ?)", (str(original),))
        conn.commit()
        with pytest.raises(StorageError) as rejected:
            AstroPhotoRuntime.initialize(root, {})
        assert rejected.value.code == "DEV_SCHEMA_RESET_REQUIRED"
        assert rejected.value.details["schema"] == revision
        assert "new Data Root" in str(rejected.value)
        async def read_public_error(app, runtime):
            async with TestClient(TestServer(app)) as client:
                response = await client.post(OPEN, headers=BROWSER, json={})
                assert response.status == 202
                await asyncio.to_thread(runtime.lifecycle.wait)
                return (await (await client.get(STATUS, headers=LOCAL)).json())["error"]
        with storage_app(root, opened=False) as (app, failed):
            error = asyncio.run(read_public_error(app, failed))
            assert failed.storage is None
            assert error["code"] == "DEV_SCHEMA_RESET_REQUIRED"
            assert "Restore a supported asset database" in error["message"]


def test_missing_settings_are_rebuilt_with_persistent_notice(root):
    with storage_app(root) as (_, initial):
        instance_id = initial.storage.workspaces.instance_id
    settings = root / "config/settings.json"
    settings.unlink()

    async def exercise(app, runtime):
        async with TestClient(TestServer(app)) as client:
            response = await client.post(OPEN, headers=BROWSER, json={})
            assert response.status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            snapshot = await (await client.get(STATUS, headers=LOCAL)).json()
            assert snapshot["status"] == "ready"
            assert snapshot["storage_instance_id"] == instance_id
            notice = next(item for item in snapshot["notices"] if item["type"] == "settings_restored")
            assert notice["details"]["defaults"]
            return notice["id"]

    with storage_app(root, opened=False) as (app, runtime):
        notice_id = asyncio.run(exercise(app, runtime))
    with storage_app(root) as (_, reopened):
        assert notice_id in [notice["id"] for notice in reopened.lifecycle.status()["notices"]]
