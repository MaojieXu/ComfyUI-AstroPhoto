"""Exercise the extension's online storage check directly over HTTP."""

import asyncio
from contextlib import contextmanager
import errno
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from threading import Event
from uuid import UUID

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import pytest

from astrophoto.api.routes import register_routes
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.core.config import AppConfig, read_json, write_json_atomically
from astrophoto.app import AstroPhotoRuntime
from astrophoto.database.manager import DatabaseManager
from astrophoto.database.models import StorageLocation
from astrophoto.storage.config import load_storage_settings
from astrophoto.storage import initializer as initializer_module
from astrophoto.storage import runtime as runtime_module
from astrophoto.storage.lifecycle import _public_failure
from astrophoto.storage.initializer import DATABASE_FILE, WORKSPACE_MARKER, load_manifest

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


def test_first_open_creates_declared_directories_and_identity_configs(root):
    async def exercise(app, runtime):
        async with TestClient(TestServer(app)) as client:
            response = await client.post(OPEN, headers=BROWSER, json={})
            assert response.status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            assert runtime.lifecycle.status()["status"] == "ready"

    assert not root.exists()
    with storage_app(root, opened=False) as (app, runtime):
        asyncio.run(exercise(app, runtime))

    assert {path.name for path in root.iterdir()} == {"config", "database", "storage", "runtime"}
    manifest = load_manifest(root)
    settings = load_storage_settings(root)
    initial_workspace = UUID(manifest["initial_workspace_id"])
    default_workspace = UUID(settings["workspace"]["default_workspace_id"])
    assert str(initial_workspace) == manifest["initial_workspace_id"]
    assert str(default_workspace) == settings["workspace"]["default_workspace_id"]
    assert initial_workspace == default_workspace
    assert (manifest["format_version"], manifest["initialized"]) == (1, True)
    assert (settings["schema_version"], settings["revision"]) == (1, 0)
    assert settings["workspace"]["write_policy"] == "default"
    assert settings["cache"]["max_size_gb"] == 200


def test_custom_cache_limit_survives_reopen_and_reset_uses_factory_default(root):
    with storage_app(root) as (_app, runtime):
        assert runtime.storage is not None, runtime.storage_error
        settings = load_storage_settings(root)
        assert settings["cache"]["max_size_gb"] == 200
        settings["cache"]["max_size_gb"] = 37
        write_json_atomically(root / "config/settings.json", settings)

    async def exercise(app, runtime):
        async with TestClient(TestServer(app)) as client:
            snapshot = await (await client.get(STATUS, headers=LOCAL)).json()
            assert snapshot["cache"]["max_size_gb"] == 37
            accepted = await client.post(
                "/astrophoto/v1/storage/reset", headers=BROWSER,
                json={},
            )
            assert accepted.status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            assert runtime.lifecycle.status()["status"] == "ready"
            rebuilt = await (await client.get(STATUS, headers=LOCAL)).json()
            assert rebuilt["cache"]["max_size_gb"] == 200

    with storage_app(root) as (app, runtime):
        assert load_storage_settings(root)["cache"]["max_size_gb"] == 37
        asyncio.run(exercise(app, runtime))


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
    workspace = root / "storage"
    source = workspace / "objects" / "user-file.fit"
    source.write_bytes(b"existing object")
    workspace_marker = workspace / ".astrophoto-workspace.json"
    original = {path: path.read_bytes() for path in (source, manifest, settings, workspace_marker)}
    staging = workspace / ".staging"
    migrations = root / "runtime" / "migrations"
    assert {path.name for path in root.iterdir()} == {"config", "database", "storage", "runtime"}
    assert staging.is_dir() and not migrations.exists()

    async def exercise():
        async with TestClient(TestServer(ready_app)) as client:
            request_ids = set()
            for expected_created in ([], [f"storage/{workspace_id}/.staging/"], []):
                if expected_created:
                    staging.rmdir()
                async with client.post(INIT, json={}, headers=LOCAL) as response:
                    assert response.status == 200
                    receipt = await response.json()
                assert receipt["created"] == expected_created
                assert receipt["status"] == "ready" and receipt["data_root"] == str(root)
                assert receipt["checks"] == dict.fromkeys(("config", "database", "storage", "runtime"), "ready")
                assert "workspaces" not in receipt
                request_ids.add(UUID(receipt["request_id"]))
                assert staging.is_dir() and not migrations.exists()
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
        source = root / "storage" / "objects" / "user-data.fit"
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
    workspace = root / "storage"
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


def test_open_reports_conflicting_default_location_record(root):
    with storage_app(root) as (_app, runtime):
        workspace_id = runtime.lifecycle.storage.initial_workspace_id
        workspace = root / "storage"
        photo = workspace / "objects/kept.fit"
        photo.write_bytes(b"retained")
    record = root / f"runtime/workspace-{workspace_id}.json"
    conflicting = read_json(record) | {"path": str(root.parent / "other-workspace")}
    write_json_atomically(record, conflicting)
    marker = workspace / WORKSPACE_MARKER
    marker_bytes = marker.read_bytes()

    async def exercise(app, runtime):
        async with TestClient(TestServer(app)) as client:
            response = await client.post(OPEN, headers=BROWSER, json={})
            assert response.status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            assert runtime.storage is None
            status = await (await client.get(STATUS, headers=LOCAL)).json()
            assert status["status"] == "waiting_user"
            error = status["error"]
            assert error["code"] == "WORKSPACE_IDENTITY_MISMATCH"
            assert {key: error["details"][key] for key in ("workspace_id", "path")} == {
                "workspace_id": workspace_id, "path": str(workspace)}

    with storage_app(root, opened=False) as (app, runtime):
        asyncio.run(exercise(app, runtime))

    assert read_json(record) == conflicting
    assert marker.read_bytes() == marker_bytes
    assert photo.read_bytes() == b"retained"
    database = DatabaseManager(root / "database/assets.db", read_only=True)
    try:
        with database.session() as session:
            assert session.get(StorageLocation, workspace_id).root_path == str(workspace)
    finally:
        database.engine.dispose()


@pytest.mark.parametrize(("revision", "wal"), [
    (1, False), (2, False), (4, True),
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
            assert snapshot["cache"]["max_size_gb"] == 200
            notice = next(item for item in snapshot["notices"] if item["type"] == "settings_restored")
            assert notice["details"]["defaults"]
            return notice["id"]

    with storage_app(root, opened=False) as (app, runtime):
        notice_id = asyncio.run(exercise(app, runtime))
    with storage_app(root) as (_, reopened):
        assert notice_id in [notice["id"] for notice in reopened.lifecycle.status()["notices"]]


def _wait_for_phase(lifecycle, phase, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and lifecycle.phase != phase:
        time.sleep(0.01)
    assert lifecycle.phase == phase


def _write_failure(failure, filename):
    if failure == "insufficient_space":
        return OSError(errno.ENOSPC, "No space left on device", filename)
    if failure == "insufficient_space_winerror":
        error = OSError(errno.EIO, "There is not enough space on the disk", filename)
        error.winerror = 112
        return error
    return PermissionError(errno.EACCES, "Access is denied", filename)


@pytest.mark.parametrize("failure,code,reason", [
    ("denied", "STORAGE_PATH_UNWRITABLE", "storage_path_permission_denied"),
    ("insufficient_space", "INSUFFICIENT_DISK_SPACE", "insufficient_disk_space"),
    ("insufficient_space_winerror", "INSUFFICIENT_DISK_SPACE", "insufficient_disk_space"),
])
def test_initialization_write_error_mapping(failure, code, reason):
    error = _public_failure(_write_failure(failure, "settings.json"))
    assert (error.code, error.diagnostic.reason_code) == (code, reason)


@pytest.mark.parametrize("stage,failure,expected", [
    ("settings", "denied", "STORAGE_PATH_UNWRITABLE"),
    ("final_manifest", "insufficient_space", "INSUFFICIENT_DISK_SPACE"),
])
def test_failed_initialization_write_keeps_state_and_recovers_without_another_open(
        root, monkeypatch, stage, failure, expected):
    check_write_recovery(root, monkeypatch, stage, failure, expected)


def check_write_recovery(root, monkeypatch, stage, failure, expected):
    """Verify recovery without a second open request at each write boundary."""
    module, denied = {"settings": (initializer_module, "settings.json"),
                      "final_manifest": (runtime_module, "manifest.json")}[stage]
    write = module.write_json_atomically
    retrying = {"active": True}

    def fail_while_retrying(path, data, **kwargs):
        if retrying["active"] and path.name == denied:
            raise _write_failure(failure, denied)
        return write(path, data, **kwargs)

    ready = Event()

    async def exercise(app, runtime):
        async with TestClient(TestServer(app)) as client:
            opened = await client.post(OPEN, headers=BROWSER, json={})
            assert opened.status == 202
            await asyncio.to_thread(_wait_for_phase, runtime.lifecycle, "waiting_retry")
            failed = await (await client.get(STATUS + "/lifecycle", headers=LOCAL)).json()
            assert failed["status"] == "waiting_retry"
            assert failed["error"]["code"] == expected
            # Without a bound diagnostic writer at the write retry, the receipt
            # carries no event id yet; the failure stays observable through code and details.
            assert "event_id" not in failed["error"] or failed["error"]["event_id"]
            assert failed["next_retry_at"]
            assert failed["storage_instance_id"] is None
            assert failed["capabilities"] == {"write": False, "import": False}
            assert failed["notices"] == []
            assert runtime.storage is None

            manifest = read_json(root / "config/manifest.json")
            assert manifest["initialized"] is False
            assert {path.name for path in root.iterdir()} == {"config", "database", "storage", "runtime"}
            assert read_json(root / "config/roots.json")[manifest["instance_id"]]["opened"] is False
            if stage == "settings":
                assert not (root / "config/settings.json").exists()
                assert not (root / DATABASE_FILE).exists()
            else:
                assert load_storage_settings(root)["revision"] == 0
                identity = (root / DATABASE_FILE).stat()
                assert manifest["bootstrap_database"] == {"device": identity.st_dev, "inode": identity.st_ino}

            retrying["active"] = False
            assert await asyncio.to_thread(ready.wait, 10)
            recovered = await (await client.get(STATUS + "/lifecycle", headers=LOCAL)).json()
            assert recovered["status"] == "ready"
            assert recovered["error"] is None and recovered["next_retry_at"] is None
            assert recovered["capabilities"] == {"write": True, "import": True}
            assert [notice["type"] for notice in recovered["notices"]] == ["storage_created"]
            final_manifest = load_manifest(root)
            assert final_manifest["initialized"] is True and "bootstrap_database" not in final_manifest
            assert final_manifest["instance_id"] == manifest["instance_id"] == recovered["storage_instance_id"]
            settings = load_storage_settings(root)
            assert settings["workspace"]["default_workspace_id"] == final_manifest["initial_workspace_id"]
            assert read_json(root / "config/roots.json")[manifest["instance_id"]]["opened"] is True

    with storage_app(root, opened=False, on_ready=lambda _storage: ready.set()) as (app, runtime):
        runtime.lifecycle.RETRY_SECONDS = 0.2
        monkeypatch.setattr(module, "write_json_atomically", fail_while_retrying)
        asyncio.run(exercise(app, runtime))


def test_required_directory_missing_after_preparation_retries_and_recovers_without_another_open(root, monkeypatch):
    with storage_app(root) as (_app, initial):
        instance_id = initial.storage.workspaces.instance_id
    vanished = root / "runtime/locks"
    shutil.rmtree(root / "runtime/logs")
    mkdir = Path.mkdir
    racing = {"active": True}

    def racing_mkdir(self, *args, **kwargs):
        if racing["active"] and self == root / "runtime/logs":
            racing["active"] = False
            shutil.rmtree(vanished)
        return mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", racing_mkdir)
    ready = Event()

    async def exercise(app, runtime):
        async with TestClient(TestServer(app)) as client:
            opened = await client.post(OPEN, headers=BROWSER, json={})
            assert opened.status == 202
            await asyncio.to_thread(_wait_for_phase, runtime.lifecycle, "waiting_retry")
            failed = await (await client.get(STATUS + "/lifecycle", headers=LOCAL)).json()
            assert failed["status"] == "waiting_retry"
            assert failed["error"]["code"] == "STORAGE_INITIALIZATION_FAILED"
            assert failed["error"]["details"]["path"] == str(vanished)
            assert failed["next_retry_at"]
            assert failed["storage_instance_id"] is None
            assert runtime.storage is None
            # Only the externally removed directory is missing; the prepared phase is kept.
            assert (root / "runtime/logs").is_dir()
            assert (root / "config/manifest.json").is_file()

            assert await asyncio.to_thread(ready.wait, 10)
            recovered = await (await client.get(STATUS + "/lifecycle", headers=LOCAL)).json()
            assert recovered["status"] == "ready" and recovered["error"] is None
            assert recovered["storage_instance_id"] == instance_id
            assert (vanished / "host.lock").is_file()
            assert (root / "storage").is_dir()

    with storage_app(root, opened=False, on_ready=lambda _storage: ready.set()) as (app, runtime):
        runtime.lifecycle.RETRY_SECONDS = 0.2
        asyncio.run(exercise(app, runtime))
