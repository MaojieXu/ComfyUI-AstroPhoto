"""Live layout reconciliation against isolated roots and real SQLite instances."""

import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Barrier, Event

import pytest

from astrophoto.core.config import read_json, write_json_atomically
from astrophoto.storage.config import load_storage_settings
from astrophoto.core.errors import StorageError
from astrophoto.database.models import Asset, AssetLocation
from astrophoto.host.bundles import StorageHooks
from astrophoto.storage.data_root import DataRoots
from astrophoto.storage.initializer import WORKSPACE_MARKER
from astrophoto.app import AstroPhotoRuntime


class _Bundle:
    @property
    def storage_hooks(self):
        return StorageHooks(self.initialize_storage, self.shutdown)


@pytest.fixture
def storage(tmp_path):
    service = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    yield service
    service.close()


def initial_root(storage):
    return storage.root / "storage"


def _mcp_logs(root):
    logs = root / "runtime/logs"
    (logs / "mcp").mkdir(parents=True)
    artifacts = {
        logs / ".retention.lock": b"",
        logs / "mcp/2026-12-04-1234567890abcdef1234567890abcdef-000001.jsonl": b'{"phase":"finished"}\n',
        logs / "mcp/2026-12-04-1234567890abcdef1234567890abcdef-000002.jsonl.active": b'{"phase":"started"}\n',
        logs / "mcp/2026-12-04-1234567890abcdef1234567890abcdef-000002.jsonl.active.lock": b"",
    }
    for path, content in artifacts.items():
        path.write_bytes(content)
    return artifacts


@pytest.mark.parametrize("coordinate", [False, True])
def test_mcp_log_only_root_can_initialize_a_library(tmp_path, coordinate):
    root = tmp_path / "data"
    artifacts = _mcp_logs(root)
    service = (DataRoots(root).open(root, lambda path: AstroPhotoRuntime.initialize(path, {})) if coordinate
               else AstroPhotoRuntime.initialize(root, {}))
    try:
        assert read_json(root / "config/manifest.json")["instance_id"] == service.workspaces.instance_id
        assert service.db.health()["assets"] == "ready"
        assert {path: path.read_bytes() for path in artifacts} == artifacts
    finally:
        service.close()


@pytest.mark.parametrize("library_evidence", [
    "runtime/logs/host",
    "runtime/logs/mcp/unknown.jsonl",
    "database/assets.db",
    "storage/objects/preserved.fit",
])
def test_mcp_logs_do_not_allow_reinitialization_over_unverified_data(tmp_path, library_evidence):
    root = tmp_path / "data"
    artifacts = _mcp_logs(root)
    evidence = root / library_evidence
    if library_evidence == "runtime/logs/host":
        evidence.mkdir()
    else:
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.write_bytes(b"preserve")
        artifacts[evidence] = b"preserve"
    with pytest.raises(StorageError, match="Active Data Root is unavailable") as failure:
        DataRoots(root).open(root, lambda _path: pytest.fail("unverified data must not open as a new library"))
    assert failure.value.code == "RECOVERY_REQUIRED"
    assert not (root / "config/manifest.json").exists()
    assert not (root / "config/roots.json").exists()
    assert {path: path.read_bytes() for path in artifacts} == artifacts


@pytest.mark.parametrize("corrupt", [b"invalid json", b"{}", b'{"path":"p","volume":"v","inode":true,"partial":false}'])
def test_corrupt_workspace_evidence_aborts_startup_and_releases_resources(tmp_path, corrupt):
    root = tmp_path / "data"
    service = AstroPhotoRuntime.initialize(root, {})
    service.close()
    evidence = next((root / "runtime").glob("workspace-*.json"))
    original = evidence.read_bytes()
    evidence.write_bytes(corrupt)
    with pytest.raises(StorageError) as error:
        AstroPhotoRuntime.initialize(root, {})
    assert error.value.code == "RECOVERY_REQUIRED"
    assert evidence.read_bytes() == corrupt
    evidence.write_bytes(original)
    recovered = AstroPhotoRuntime.initialize(root, {})
    recovered.close()


def test_import_task_alias_and_operation_commit_or_rollback_together(storage):
    from sqlalchemy import event, select
    from astrophoto.database.library_models import LibraryRecord
    from astrophoto.database.models import StorageOperation

    operation = storage.operations.create("import", "with-alias", {}, {}, short_task=True)
    task = "IMP-" + operation.id.replace("-", "")[:8].upper()
    with storage.db.session(transaction="read") as session:
        assert session.get(LibraryRecord, task).data["operation_id"] == operation.id
        assert session.get(StorageOperation, operation.id) is not None

    def fail_alias(session, _context, _instances):
        if any(isinstance(item, LibraryRecord) and item.kind == "catalog_task" for item in session.new):
            raise RuntimeError("alias write failed")

    event.listen(storage.db.sessions.class_, "before_flush", fail_alias)
    try:
        with pytest.raises(RuntimeError, match="alias write failed"):
            storage.operations.create("import", "failed-alias", {}, {}, short_task=True)
    finally:
        event.remove(storage.db.sessions.class_, "before_flush", fail_alias)
    with storage.db.session(transaction="read") as session:
        assert session.scalar(select(StorageOperation).where(StorageOperation.key == "failed-alias")) is None
    storage.operations.advance(operation.id, phase="completed")


def test_import_task_creation_retries_colliding_short_id(storage, monkeypatch):
    from uuid import UUID
    from astrophoto.database.library_models import LibraryRecord
    from astrophoto.storage import operations

    with storage.db.session(transaction="write") as session:
        session.add(LibraryRecord(id="IMP-12345678", kind="catalog_task", data={"operation_id": str(UUID(int=1))}))
    choices = iter([UUID("12345678-0000-4000-8000-000000000001"), UUID("abcdef01-0000-4000-8000-000000000002")])
    monkeypatch.setattr(operations, "uuid4", lambda: next(choices))
    operation = storage.operations.create("import", "collision", {}, {}, short_task=True)
    assert operation.id.startswith("abcdef01-")
    with storage.db.session(transaction="read") as session:
        assert session.get(LibraryRecord, "IMP-ABCDEF01").data["operation_id"] == operation.id
    storage.operations.advance(operation.id, phase="completed")


def test_atomic_json_create_never_overwrites_existing_destination(tmp_path):
    path = tmp_path / "state.json"
    write_json_atomically(path, {"value": 1}, replace=False)
    with pytest.raises(FileExistsError):
        write_json_atomically(path, {"value": 2}, replace=False)
    assert read_json(path) == {"value": 1}
    assert [item.name for item in tmp_path.iterdir()] == ["state.json"]


def test_close_stops_the_configured_processing_bundle(tmp_path):
    class Bundle(_Bundle):
        stopped = False

        def initialize_storage(self, _storage):
            pass

        def shutdown(self):
            self.stopped = True

    bundle = Bundle()
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {}, processing_bundle=bundle)
    storage.close()
    assert bundle.stopped


def test_close_continues_stopping_independent_services_after_bundle_failure(tmp_path, monkeypatch):
    class BrokenBundle(_Bundle):
        fail = True

        def initialize_storage(self, _storage):
            pass

        def shutdown(self):
            if self.fail:
                raise RuntimeError("bundle stop failed")

    bundle = BrokenBundle()
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {}, processing_bundle=bundle)
    closed = []
    close_direct = storage.direct_imports.close
    close_operations = storage.operations.close

    def stop_direct():
        closed.append("direct")
        close_direct()

    def stop_operations(*, startup_failure=False):
        closed.append("operations")
        close_operations(startup_failure=startup_failure)

    monkeypatch.setattr(storage.direct_imports, "close", stop_direct)
    monkeypatch.setattr(storage.operations, "close", stop_operations)
    clear_cache = storage.cache.clear_after_session
    monkeypatch.setattr(storage.cache, "clear_after_session", lambda: pytest.fail("cache is not known to be idle"))
    with pytest.raises(RuntimeError, match="bundle stop failed"):
        storage.close()
    assert closed == ["direct", "operations"]
    assert storage.operations.pool._shutdown
    bundle.fail = False
    monkeypatch.setattr(storage.cache, "clear_after_session", clear_cache)
    storage.close()
    assert closed == ["direct", "operations"]


def test_close_preserves_first_stop_error_and_logs_later_errors(tmp_path, monkeypatch, caplog):
    class BrokenBundle(_Bundle):
        fail = True

        def initialize_storage(self, _storage):
            pass

        def shutdown(self):
            if self.fail:
                raise RuntimeError("first failure")

    def fail_direct():
        raise RuntimeError("second failure")

    bundle = BrokenBundle()
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {}, processing_bundle=bundle)
    close_direct = storage.direct_imports.close
    monkeypatch.setattr(storage.direct_imports, "close", fail_direct)
    with pytest.raises(RuntimeError, match="first failure"):
        storage.close()
    assert "second failure" in caplog.text
    assert storage.operations.pool._shutdown
    bundle.fail = False
    monkeypatch.setattr(storage.direct_imports, "close", close_direct)
    storage.close()


def test_failed_stop_keeps_instance_locked_until_worker_stops_and_close_retries(tmp_path):
    from threading import Event, Thread

    root = tmp_path / "data"
    roots = DataRoots(root)
    release = Event()
    started = Event()

    def work():
        started.set()
        release.wait()

    class Bundle(_Bundle):
        def initialize_storage(self, _storage):
            pass

        def shutdown(self):
            if worker.is_alive() and not release.is_set():
                raise RuntimeError("worker still active")
            worker.join()

    worker = Thread(target=work)
    worker.start()
    assert started.wait(5)
    bundle = Bundle()
    storage = roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {}, processing_bundle=bundle))
    try:
        with pytest.raises(RuntimeError, match="worker still active"):
            storage.close()
        assert worker.is_alive() and storage.root_lock.is_locked and storage.instance_lock.is_locked
        with pytest.raises(StorageError) as error:
            roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {}))
        assert error.value.code == "STORAGE_BUSY"
        release.set()
        storage.close()
        assert not worker.is_alive()
        assert not storage.root_lock.is_locked and not storage.instance_lock.is_locked
        roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {})).close()
    finally:
        release.set()
        worker.join()
        storage.close()


@pytest.mark.parametrize("timeout", [False, True])
def test_failed_initialization_and_cleanup_keep_root_locked_until_worker_stops(tmp_path, timeout):
    import gc
    import weakref
    from threading import Event, Thread
    from filelock import Timeout

    root = tmp_path / "data"
    roots = DataRoots(root)
    release = Event()
    captured = []
    worker = Thread(target=release.wait)

    class BrokenBundle(_Bundle):
        def initialize_storage(self, storage):
            captured.append(storage)
            worker.start()
            if timeout:
                raise Timeout("startup lock")
            raise RuntimeError("startup failure")

        def shutdown(self):
            if not release.is_set():
                raise RuntimeError("worker still active")
            worker.join()

    bundle = BrokenBundle()
    unclosed = None
    try:
        with pytest.raises(StorageError if timeout else RuntimeError) as error:
            roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {}, processing_bundle=bundle))
        if timeout:
            assert error.value.code == "STORAGE_BUSY"
        else:
            assert str(error.value) == "startup failure"
        unclosed = weakref.ref(captured.pop())
        del error
        gc.collect()
        assert unclosed() is not None and worker.is_alive() and unclosed()._cleanup_registered
        assert unclosed().root_lock.is_locked and unclosed().instance_lock.is_locked
        with pytest.raises(StorageError) as error:
            roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {}))
        assert error.value.code == "STORAGE_BUSY"
        release.set()
        unclosed().close()
        roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {})).close()
    finally:
        release.set()
        if worker.ident is not None:
            worker.join()
        if unclosed and unclosed() is not None:
            unclosed().close()
        elif captured:
            captured[0].close()


def test_data_root_closes_factory_service_if_catalog_write_fails(tmp_path, monkeypatch):
    from astrophoto.storage import data_root

    root = tmp_path / "data"
    roots = DataRoots(root)
    roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {})).close()
    write = data_root.write_json_atomically
    created = []

    def factory(path):
        service = AstroPhotoRuntime.initialize(path, {})
        created.append(service)
        return service

    def fail_catalog(path, value, **kwargs):
        if path == roots.catalog and created:
            raise OSError("injected catalog failure")
        return write(path, value, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(data_root, "write_json_atomically", fail_catalog)
        with pytest.raises(OSError, match="injected catalog failure"):
            roots.open(root, factory)
    assert created[0].closing.is_set()
    assert created[0].operations.pool._shutdown
    roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {})).close()


def test_catalog_write_and_cleanup_failure_keep_root_locked(tmp_path, monkeypatch):
    from threading import Event, Thread
    from astrophoto.storage import data_root

    root = tmp_path / "data"
    roots = DataRoots(root)
    roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {})).close()
    release = Event()
    worker = Thread(target=release.wait)
    captured = []
    write = data_root.write_json_atomically

    class Bundle(_Bundle):
        def initialize_storage(self, _storage):
            pass

        def shutdown(self):
            if not release.is_set():
                raise RuntimeError("worker still active")
            worker.join()

    bundle = Bundle()
    def factory(path):
        service = AstroPhotoRuntime.initialize(path, {}, processing_bundle=bundle)
        captured.append(service)
        worker.start()
        return service

    def fail_catalog(path, value, **kwargs):
        if path == roots.catalog and captured:
            raise OSError("catalog write failed")
        return write(path, value, **kwargs)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(data_root, "write_json_atomically", fail_catalog)
            with pytest.raises(OSError, match="catalog write failed"):
                roots.open(root, factory)
        assert worker.is_alive() and captured[0]._cleanup_registered
        assert captured[0].root_lock.is_locked and captured[0].instance_lock.is_locked
        with pytest.raises(StorageError) as error:
            roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {}))
        assert error.value.code == "STORAGE_BUSY"
        release.set()
        captured[0].close()
        roots.open(root, lambda path: AstroPhotoRuntime.initialize(path, {})).close()
    finally:
        release.set()
        if worker.ident is not None:
            worker.join()
        if captured:
            captured[0].close()


def test_initialize_closes_bundle_and_workers_if_recovery_fails(tmp_path, monkeypatch):
    from astrophoto.database.manager import DatabaseManager
    from astrophoto.database.models import StorageOperation
    from astrophoto.storage.operations import Operations
    from astrophoto_software.siril.bundle import SirilBundle

    root = tmp_path / "data"
    original = AstroPhotoRuntime.initialize(root, {})
    operation_id = original.operations.create("import", "pending-import", {}, {}).id
    original.operations.pool.shutdown()
    original.db.engine.dispose()
    bundle = SirilBundle()
    observed = []
    prepare = bundle.initialize_storage

    def initialize_bundle(service):
        observed.append(service)
        prepare(service)

    def fail_recovery(_operations):
        raise RuntimeError("injected recovery failure")

    monkeypatch.setattr(bundle, "initialize_storage", initialize_bundle)
    with monkeypatch.context() as patch:
        patch.setattr(Operations, "recover", fail_recovery)
        with pytest.raises(RuntimeError, match="injected recovery failure"):
            AstroPhotoRuntime.initialize(root, {}, processing_bundle=bundle)
    assert observed[0].closing.is_set()
    assert observed[0].operations.pool._shutdown
    assert bundle.previews is None
    database = DatabaseManager(root / "database/assets.db")
    with database.session() as session:
        operation = session.get(StorageOperation, operation_id)
        assert operation.phase == "queued" and not operation.cancel_requested
    database.engine.dispose()


def test_operation_close_stops_workers_when_cancellation_transaction_fails():
    from types import SimpleNamespace
    from astrophoto.storage.operations import Operations

    class BrokenDatabase:
        def session(self):
            raise RuntimeError("cancellation transaction failed")

    operations = Operations(SimpleNamespace(db=BrokenDatabase(), closing=Event()))
    assert operations.pool.submit(lambda: 42).result() == 42
    with pytest.raises(RuntimeError, match="cancellation transaction failed"):
        operations.close()
    with pytest.raises(RuntimeError, match="shutdown"):
        operations.pool.submit(lambda: None)


def test_operation_close_preserves_cancellation_error_if_worker_shutdown_also_fails(monkeypatch, caplog):
    from types import SimpleNamespace
    from astrophoto.storage.operations import Operations

    class BrokenDatabase:
        def session(self):
            raise RuntimeError("cancellation transaction failed")

    operations = Operations(SimpleNamespace(db=BrokenDatabase(), closing=Event()))
    shutdown = operations.pool.shutdown

    def fail_shutdown():
        shutdown()
        raise RuntimeError("worker shutdown failed")

    monkeypatch.setattr(operations.pool, "shutdown", fail_shutdown)
    with pytest.raises(RuntimeError, match="cancellation transaction failed"):
        operations.close()
    assert "worker shutdown failed" in caplog.text


def test_init_confirms_default_and_repairs_only_safe_gaps(storage):
    root = storage.root
    original = {key: (root / key).read_bytes() for key in ("config/settings.json", "config/manifest.json")}
    assert storage.ensure_layout() == {
        "status": "ready", "data_root": str(root), "created": [],
        "checks": dict.fromkeys(("config", "database", "storage", "runtime"), "ready"),
    }
    evidence = next((root / "runtime").glob("workspace-*.json"))
    assert {child.name for child in root.iterdir()} == {"config", "database", "storage", "runtime"}
    assert {item.name for item in (root / "runtime/cache").iterdir()} == {".astrophoto-cache.json"}
    evidence.unlink()
    staging = initial_root(storage) / ".staging"
    staging.rmdir()
    result = storage.ensure_layout()
    assert result["created"] == [f"storage/{storage.initial_workspace_id}/.staging/"]
    assert staging.is_dir() and not (root / "runtime/migrations").exists()
    assert not evidence.exists()
    assert storage.ensure_layout()["created"] == []
    assert all((root / key).read_bytes() == data for key, data in original.items())


@pytest.mark.parametrize("key", ["config/manifest.json", "config/settings.json", "runtime/cache/.astrophoto-cache.json",
                                 "storage/.astrophoto-workspace.json", "database/assets.db"])
def test_init_preserves_missing_identity_or_data(storage, key):
    if key.startswith("runtime/cache"):
        storage.cache.store("tmp", b"cache")
    path = storage.root / key.format(id=storage.initial_workspace_id)
    backup = path.with_suffix(".saved")
    path.rename(backup)
    migration_dir = storage.root / "runtime/migrations"
    try:
        with pytest.raises(StorageError):
            storage.ensure_layout()
        assert not migration_dir.exists() and not path.exists() and backup.is_file()
    finally:
        backup.rename(path)


def test_init_cannot_recreate_directory_over_missing_registered_asset(storage):
    workspace_id = load_storage_settings(storage.root)["workspace"]["default_workspace_id"]
    with storage.db.session() as session:
        session.add(Asset(id="known", name="known.fit", size_bytes=128, mtime_ns=1))
        session.flush()
        session.add(AssetLocation(id="managed", asset_id="known",                                   workspace_id=workspace_id, relative_key="objects/known.fit"))
    (initial_root(storage) / "objects").rmdir()
    with pytest.raises(StorageError) as exc:
        storage.ensure_layout()
    assert exc.value.code == "WORKSPACE_FILES_MISSING"
    assert not (initial_root(storage) / "objects").exists()


def test_reentry_preserves_conflicting_evidence_and_accepts_absent_record(tmp_path):
    root = tmp_path / "data"
    service = AstroPhotoRuntime.initialize(root, {})
    service.close()
    evidence = next((root / "runtime").glob("workspace-*.json"))
    altered = read_json(evidence) | {"path": str(tmp_path / "different")}
    write_json_atomically(evidence, altered)
    migrations = root / "runtime/migrations"
    for conflict in (True, False):
        if not conflict:
            evidence.unlink()
        service = AstroPhotoRuntime.initialize(root, {})
        try:
            if conflict:
                with pytest.raises(StorageError) as exc:
                    service.ensure_layout()
                assert exc.value.code == "WORKSPACE_IDENTITY_MISMATCH"
                assert read_json(evidence) == altered
            else:
                assert service.ensure_layout()["created"] == []
                assert not evidence.exists()
            assert not migrations.exists()
        finally:
            service.close()


def test_missing_record_opens_ready_and_reconciles_asset_free_root(tmp_path):
    root = tmp_path / "data"
    service = AstroPhotoRuntime.initialize(root, {})
    workspace_id = service.initial_workspace_id
    service.close()
    record = root / f"runtime/workspace-{workspace_id}.json"
    record.unlink()
    configs = {name: (root / "config" / name).read_bytes() for name in ("manifest.json", "settings.json")}

    service = AstroPhotoRuntime.initialize(root, {}, validate_default=True)
    try:
        snapshot = service.snapshot("host")
        assert snapshot["status"] == "ready"
        assert [(row["id"], row["status"]) for row in snapshot["workspaces"]] == [(workspace_id, "online")]
        assert service.ensure_layout()["created"] == []
        assert not record.exists()
    finally:
        service.close()
    assert all((root / "config" / name).read_bytes() == data for name, data in configs.items())
    assert (root / "storage/objects").is_dir() and (root / "storage/.staging").is_dir()


def test_missing_record_and_marker_keeps_site_and_reports_identity_mismatch(tmp_path):
    root = tmp_path / "data"
    service = AstroPhotoRuntime.initialize(root, {})
    workspace_id = service.initial_workspace_id
    service.close()
    record = root / f"runtime/workspace-{workspace_id}.json"
    record.unlink()
    workspace = root / "storage"
    marker = workspace / WORKSPACE_MARKER
    marker.unlink()
    staging = workspace / ".staging"
    staging.rmdir()
    payload = workspace / "objects/unregistered.fit"
    payload.write_bytes(b"preserve")

    service = AstroPhotoRuntime.initialize(root, {})
    try:
        assert service.snapshot("host")["status"] == "degraded"
        with pytest.raises(StorageError) as exc:
            service.ensure_layout()
        assert exc.value.code == "WORKSPACE_IDENTITY_MISMATCH"
        assert exc.value.details == {"workspace_id": workspace_id, "path": str(workspace)}
    finally:
        service.close()
    assert not marker.exists() and not staging.exists() and not record.exists()
    assert payload.read_bytes() == b"preserve"


def test_init_uses_effective_workspace_and_persistent_cache(storage, tmp_path):
    location = storage.workspaces.register(str(tmp_path / "external"), "External")
    settings = storage.update_settings(0, workspace=location["id"])
    cache = tmp_path / "custom-cache"
    storage.cache.configure(str(cache), 8, settings["revision"])
    storage.cache.use_host_temp(tmp_path / "host-temp")
    external = Path(location["root_path"])
    (external / "objects").rmdir()
    (initial_root(storage) / ".staging").rmdir()
    assert set(storage.ensure_layout()["created"]) == {
        f"storage/{location['id']}/objects/", f"storage/{storage.initial_workspace_id}/.staging/",
    }
    assert (external / "objects").is_dir() and (initial_root(storage) / ".staging").is_dir()
    offline = external.with_name("removed-volume")
    external.rename(offline)
    with pytest.raises(StorageError) as exc:
        storage.ensure_layout()
    assert exc.value.code == "WORKSPACE_OFFLINE" and exc.value.details["path"] == str(external)
    assert not external.exists()
    offline.rename(external)
    assert storage.ensure_layout()["created"] == []
    assert not storage.cache.session_path.exists()


def test_init_does_not_replace_a_live_lock_directory(storage):
    lock_dir = storage.root / "runtime/locks"
    backup = lock_dir.with_name("old-locks")
    lock_dir.rename(backup)
    lock_dir.mkdir()
    try:
        with pytest.raises(StorageError) as exc:
            storage.ensure_layout()
        assert exc.value.code == "RECOVERY_REQUIRED" and list(lock_dir.iterdir()) == []
    finally:
        lock_dir.rmdir()
        backup.rename(lock_dir)


def test_init_rechecks_lock_directory_after_acquiring_locks(storage, monkeypatch):
    lock_dir = storage.root / "runtime/locks"
    migration_dir = storage.root / "runtime/migrations"
    original_lease = storage.workspaces.lease

    @contextmanager
    def replace_before_acquiring(workspace_id):
        lock_dir.rename(lock_dir.with_name("old-locks"))
        lock_dir.mkdir()
        with original_lease(workspace_id):
            yield

    monkeypatch.setattr(storage.workspaces, "lease", replace_before_acquiring)
    with pytest.raises(StorageError) as exc:
        storage.ensure_layout()
    assert exc.value.code == "RECOVERY_REQUIRED"
    assert not migration_dir.exists()


def test_init_defers_repair_while_workspace_lease_is_held(storage):
    workspace_id = load_storage_settings(storage.root)["workspace"]["default_workspace_id"]
    staging = initial_root(storage) / ".staging"
    staging.rmdir()
    with storage.workspaces.lease(workspace_id):
        with pytest.raises(StorageError) as exc:
            storage.ensure_layout()
        assert exc.value.code == "STORAGE_BUSY"
        assert not staging.exists()
    assert storage.ensure_layout()["created"] == [f"storage/{workspace_id}/.staging/"]


def test_concurrent_init_converges_and_retry_preserves_completed_steps(storage, monkeypatch):
    staging = initial_root(storage) / ".staging"
    objects = initial_root(storage) / "objects"
    staging.rmdir()
    objects.rmdir()
    original_mkdir = Path.mkdir

    def fail_staging(path, *args, **kwargs):
        if path == staging:
            raise PermissionError("injected mkdir failure")
        return original_mkdir(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "mkdir", fail_staging)
        with pytest.raises(PermissionError):
            storage.ensure_layout()
    assert objects.is_dir() and not staging.exists()
    barrier = Barrier(2)

    def invoke():
        barrier.wait(timeout=5)
        try:
            return storage.ensure_layout()["created"]
        except StorageError as exc:
            assert exc.code == "STORAGE_BUSY"
            return []

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(invoke) for _ in range(2)]
    assert sorted(key for f in futures for key in f.result()) == [f"storage/{storage.initial_workspace_id}/.staging/"]
    assert storage.ensure_layout()["created"] == []


def test_reopening_library_preserves_extension_directory(tmp_path):
    root = tmp_path / "data"
    roots = DataRoots(root)

    def start(path):
        return AstroPhotoRuntime.initialize(path, {})

    roots.open(root, start).close()
    directory = root / "extensions" / "siril"
    assert not directory.parent.exists()
    directory.mkdir(parents=True)
    record = directory / "extension.txt"
    record.write_text("preserve", encoding="utf-8")
    roots.open(root, start).close()
    assert record.read_text(encoding="utf-8") == "preserve"


def test_registered_root_never_reenters_creation_after_manifest_regression(tmp_path):
    root = tmp_path / "data"
    roots = DataRoots(root)

    def start(path):
        return AstroPhotoRuntime.initialize(path, {})

    roots.open(root, start).close()
    manifest_path = root / "config/manifest.json"
    original = read_json(manifest_path)
    write_json_atomically(manifest_path, original | {"initialized": False})
    db_path = root / "database/assets.db"
    db_path.rename(tmp_path / "saved.db")
    with pytest.raises(StorageError) as exc:
        roots.open(root, start)
    assert exc.value.code == "RECOVERY_REQUIRED"
    assert not db_path.exists() and read_json(manifest_path) == original | {"initialized": False}


@pytest.mark.parametrize(("missing", "conflict"), [
    (("runtime",), None),
    (("database", "storage", "runtime"), None),
    (("database", "storage"), "runtime"),
])
def test_host_startup_checks_and_repairs_top_level_directories(tmp_path, missing, conflict):
    root = tmp_path / "data"
    DataRoots(root).open(root, lambda path: AstroPhotoRuntime.initialize(path, {})).close()
    original = {name: (root / "config" / name).read_bytes() for name in ("manifest.json", "settings.json")}
    for name in missing:
        (root / name).rename(tmp_path / name)

    class ReachedBusinessFactory(Exception):
        pass

    def factory(path):
        assert path == root
        assert all((root / name).is_dir() for name in ("config", "database", "runtime"))
        assert (root / "storage").exists() == ("storage" not in missing)
        raise ReachedBusinessFactory

    if conflict:
        blocked = root / conflict
        blocked.rename(tmp_path / conflict)
        blocked.write_bytes(b"existing content")
        with pytest.raises(StorageError) as error:
            DataRoots(root).open(root, factory)
        assert error.value.code == "INVALID_STORAGE_PATH"
        assert error.value.details == {"path": str(blocked)}
        assert blocked.read_bytes() == b"existing content"
        assert all(not (root / name).exists() for name in missing)
        blocked.rename(tmp_path / "blocked")

    with pytest.raises(ReachedBusinessFactory):
        DataRoots(root).open(root, factory)
    assert all((root / "config" / name).read_bytes() == content for name, content in original.items())


@pytest.mark.parametrize("phase", ["queued", "cancelled"])
def test_staging_repair_waits_for_import_or_pending_cleanup(storage, phase):
    workspace = load_storage_settings(storage.root)["workspace"]["default_workspace_id"]
    operation = storage.operations.create("import", "init-test", {}, {"workspace_id": workspace})
    storage.operations.advance(operation.id, phase=phase, receipt={"cleanup_pending": phase == "cancelled"})
    staging = initial_root(storage) / ".staging"
    staging.rmdir()
    with pytest.raises(StorageError) as exc:
        storage.ensure_layout()
    assert exc.value.code == "STORAGE_BUSY" and not staging.exists()
    storage.operations.advance(operation.id, phase="cancelled", receipt={})
    assert storage.ensure_layout()["created"] == [f"storage/{workspace}/.staging/"]


@pytest.mark.parametrize("change", ["directory", "hardlink", "invalid_json"])
def test_unreadable_or_unsafe_evidence_blocks_repairs(storage, tmp_path, change):
    record = next((storage.root / "runtime").glob("workspace-*.json"))
    original = record.read_bytes()
    record.unlink()
    if change == "directory":
        record.mkdir()
    elif change == "hardlink":
        second = tmp_path / "second"
        second.write_bytes(original)
        record.hardlink_to(second)
    else:
        record.write_text("{", encoding="utf-8")
    staging = initial_root(storage) / ".staging"
    staging.rmdir()
    with pytest.raises(StorageError) as exc:
        storage.ensure_layout()
    assert exc.value.code == "RECOVERY_REQUIRED" and not staging.exists()


def test_bootstrap_lock_timeout_and_restart_reuse_identity(tmp_path, monkeypatch):
    """TC-120: lock timeouts map to STORAGE_BUSY; a second start reuses the instance identity."""
    from filelock import Timeout

    root = tmp_path / "data"
    original = AstroPhotoRuntime._initialize.__func__

    def busy(cls, *_args, **_kwargs):
        raise Timeout("bootstrap")

    monkeypatch.setattr(AstroPhotoRuntime, "_initialize", classmethod(busy))
    with pytest.raises(StorageError) as exc:
        AstroPhotoRuntime.initialize(root, {})
    assert exc.value.code == "STORAGE_BUSY"
    assert not (root / "database" / "assets.db").exists()

    monkeypatch.setattr(AstroPhotoRuntime, "_initialize", classmethod(original))
    first = AstroPhotoRuntime.initialize(root, {})
    identity = first.workspaces.instance_id
    first.close()
    again = AstroPhotoRuntime.initialize(root, {})
    try:
        assert again.workspaces.instance_id == identity
        assert again.ensure_layout()["created"] == []
    finally:
        again.close()


_COORDINATION_CHILD = r"""
import json
import sys
import time
from pathlib import Path

from astrophoto.app import AstroPhotoRuntime
from astrophoto.core.errors import StorageError
from astrophoto.storage.data_root import DataRoots

mode, root_value, receipt_value = sys.argv[1:]
root, receipt = Path(root_value), Path(receipt_value)


def record(payload):
    temporary = receipt.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload), encoding="utf-8")
    temporary.replace(receipt)


def open_root():
    return DataRoots(root, expected_root=root).open(root, lambda path: AstroPhotoRuntime.initialize(path, {}))


service = None
try:
    if mode == "hold":
        service = open_root()
        record({"instance_id": service.workspaces.instance_id})
        release = receipt.with_name("release")
        deadline = time.monotonic() + 120
        while not release.exists():
            if time.monotonic() > deadline:
                raise SystemExit("timed out waiting for the release signal")
            time.sleep(0.02)
    elif mode == "contend":
        try:
            service = open_root()
        except StorageError as exc:
            record({"code": exc.code})
        else:
            record({"code": None})
    else:
        service = open_root()
        record({"instance_id": service.workspaces.instance_id})
finally:
    if service is not None:
        service.close()
"""


def _coordination_child(mode, root, receipt):
    return subprocess.Popen([sys.executable, "-c", _COORDINATION_CHILD, mode, str(root), str(receipt)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _wait_for_receipt(path, process, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        if process.poll() is not None:
            break
        time.sleep(0.02)
    _out, error = process.communicate(timeout=10)
    raise AssertionError(f"coordination child {process.returncode} did not report: {error.decode()}")


def test_coordination_records_and_locks_live_inside_the_data_root(tmp_path, monkeypatch):
    root = tmp_path / "data"
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    roots = DataRoots(root, expected_root=root)
    held = {}

    def start(path):
        catalog = read_json(path / "config/roots.json")
        held.update(instance=next(iter(catalog)), config=sorted(child.name for child in (path / "config").iterdir()),
                    locks=sorted(child.name for child in (path / "runtime/locks").iterdir()))
        return AstroPhotoRuntime.initialize(path, {})

    service = roots.open(root, start)
    try:
        instance = service.workspaces.instance_id
        assert roots.catalog == root / "config/roots.json"
        assert roots.lock_path == root / "config/root-catalog.lock"
        assert held["instance"] == instance
        assert {"roots.json", "root-catalog.lock", f"{instance}.lock"} <= set(held["config"])
        assert held["locks"] == ["host.lock"]
        catalog = read_json(root / "config/roots.json")
        assert catalog[instance]["active"] == str(root) and catalog[instance]["opened"] is True
        assert (root / "config" / f"{instance}.lock").exists()
        assert (root / "runtime/locks/host.lock").exists()
    finally:
        service.close()
    assert list(home.iterdir()) == []
    reopened = roots.open(root, start)
    try:
        assert reopened.workspaces.instance_id == instance
        assert (root / "config" / f"{instance}.lock").exists()
    finally:
        reopened.close()
    assert list(home.iterdir()) == []


def test_second_process_cannot_open_a_held_root_and_reopens_after_release(tmp_path, monkeypatch):
    root = tmp_path / "data"
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    receipt = tmp_path / "holder.json"
    holder = _coordination_child("hold", root, receipt)
    try:
        instance = _wait_for_receipt(receipt, holder)["instance_id"]
        catalog = (root / "config/roots.json").read_bytes()
        manifest = (root / "config/manifest.json").read_bytes()
        assert (root / "config" / f"{instance}.lock").exists()
        assert (root / "runtime/locks/host.lock").exists()
        assert list(home.iterdir()) == []

        contender_receipt = tmp_path / "contender.json"
        contender = subprocess.run([sys.executable, "-c", _COORDINATION_CHILD, "contend", str(root), str(contender_receipt)],
                                   capture_output=True, timeout=120)
        assert contender.returncode == 0, contender.stderr.decode()
        assert json.loads(contender_receipt.read_text(encoding="utf-8"))["code"] == "STORAGE_BUSY"
        assert holder.poll() is None
        assert (root / "config/roots.json").read_bytes() == catalog
        assert (root / "config/manifest.json").read_bytes() == manifest
        with pytest.raises(StorageError) as busy:
            DataRoots(root, expected_root=root).open(root, lambda path: AstroPhotoRuntime.initialize(path, {}))
        assert busy.value.code == "STORAGE_BUSY"

        (tmp_path / "release").write_text("", encoding="utf-8")
        _out, error = holder.communicate(timeout=120)
        assert holder.returncode == 0, error.decode()
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.communicate()

    reopened_receipt = tmp_path / "reopened.json"
    reopened = subprocess.run([sys.executable, "-c", _COORDINATION_CHILD, "open", str(root), str(reopened_receipt)],
                              capture_output=True, timeout=120)
    assert reopened.returncode == 0, reopened.stderr.decode()
    assert json.loads(reopened_receipt.read_text(encoding="utf-8"))["instance_id"] == instance
    assert list(home.iterdir()) == []


def test_schema_revision_and_triggers_are_initialized(tmp_path):
    import sqlite3

    from astrophoto.database.manager import DatabaseManager, SCHEMA_REVISION, expected_schema

    path = tmp_path / "assets.db"
    database = DatabaseManager(path)
    database.initialize("instance", creating=True)
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_REVISION
        names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
        assert "alembic_version" not in names
        assert set(expected_schema()) <= names
        connection.execute("DROP TRIGGER immutable_equipment_type")
    with pytest.raises(StorageError) as error:
        database.initialize("instance", creating=False)
    assert error.value.code == "DEV_SCHEMA_RESET_REQUIRED"
