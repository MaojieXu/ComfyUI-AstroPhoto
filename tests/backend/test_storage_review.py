"""Regression coverage for storage review findings R-01 through R-05."""

import shutil
import time
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from astrophoto.assets.imports.schemas import ImportSubmission
from astrophoto.storage.config import load_storage_settings
from astrophoto.core.errors import StorageError
from astrophoto.database.models import StorageOperation
from astrophoto.storage import data_root
from astrophoto.storage.data_root import DataRoots
from astrophoto.storage.initializer import TRANSFER_MARKER
from astrophoto.app import AstroPhotoRuntime


@pytest.mark.parametrize("failure", [StorageError("RECOVERY_REQUIRED"), PermissionError("unreadable")])
def test_marker_read_propagates_access_and_internal_failures(tmp_path, monkeypatch, failure):
    from astrophoto.storage import initializer

    (tmp_path / "owner.json").write_text("{}", encoding="utf-8")
    def fail_read(_path):
        raise failure
    monkeypatch.setattr(initializer, "read_json", fail_read)
    with pytest.raises(type(failure)):
        initializer.marker_matches(tmp_path, "owner.json", {})


def test_marker_missing_or_invalid_is_not_a_match(tmp_path):
    from astrophoto.storage.initializer import marker_matches

    assert not marker_matches(tmp_path, "owner.json", {})
    (tmp_path / "owner.json").write_text("invalid json", encoding="utf-8")
    assert not marker_matches(tmp_path, "owner.json", {})


def test_marker_path_internal_value_error_is_not_invalid_json(tmp_path, monkeypatch):
    from astrophoto.storage import initializer

    def fail_path(_path):
        raise ValueError("internal path defect")
    monkeypatch.setattr(initializer, "checked_path", fail_path)
    with pytest.raises(ValueError, match="internal path defect"):
        initializer.marker_matches(tmp_path, "owner.json", {})


def test_workspace_status_propagates_corrupt_location_evidence(tmp_path, monkeypatch):
    from astrophoto.storage.locations import WorkspaceRegistry

    registry = object.__new__(WorkspaceRegistry)
    def fail_evidence(_workspace):
        raise StorageError("RECOVERY_REQUIRED")
    monkeypatch.setattr(registry, "_evidence", fail_evidence)
    location = SimpleNamespace(id="workspace", root_path=str(tmp_path), enabled=True)
    with pytest.raises(StorageError) as error:
        registry.check_status(location, probe_migration=False)
    assert error.value.code == "RECOVERY_REQUIRED"


def test_workspace_evidence_stat_defect_is_not_invalid_json(tmp_path, monkeypatch):
    from astrophoto.storage.locations import WorkspaceRegistry

    registry = WorkspaceRegistry(tmp_path, "instance", None)
    def fail_stat():
        raise ValueError("internal stat defect")
    monkeypatch.setattr(registry, "_evidence_path", lambda _id: SimpleNamespace(stat=fail_stat))
    with pytest.raises(ValueError, match="internal stat defect"):
        registry._evidence("workspace")


def test_workspace_evidence_disappearing_during_read_requires_recovery(tmp_path, monkeypatch):
    from astrophoto.storage import locations

    registry = locations.WorkspaceRegistry(tmp_path, "instance", None)
    record = tmp_path / "evidence.json"
    record.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(registry, "_evidence_path", lambda _id: record)
    def disappear(_path):
        raise FileNotFoundError("removed after stat")
    monkeypatch.setattr(locations, "read_json", disappear)
    with pytest.raises(StorageError) as error:
        registry._evidence("workspace")
    assert error.value.code == "RECOVERY_REQUIRED"


def test_workspace_status_reports_unavailable_filesystem(tmp_path, monkeypatch):
    from astrophoto.storage.locations import WorkspaceRegistry

    registry = object.__new__(WorkspaceRegistry)
    def fail_evidence(_workspace):
        raise PermissionError("workspace unreadable")
    monkeypatch.setattr(registry, "_evidence", fail_evidence)
    location = SimpleNamespace(id="workspace", name="Workspace", root_path=str(tmp_path), enabled=True, revision=1)
    assert registry.check_status(location, probe_migration=False)["status"] == "error"


def test_workspace_startup_propagates_corrupt_identity_evidence(tmp_path, monkeypatch):
    from astrophoto.storage import locations

    registry = locations.WorkspaceRegistry(tmp_path, "instance", None)
    location = SimpleNamespace(id="workspace", root_path=str(tmp_path))
    record = tmp_path / "evidence.json"
    record.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(registry, "list", lambda: [location])
    monkeypatch.setattr(registry, "_evidence_path", lambda _id: record)
    monkeypatch.setattr(locations, "marker_matches", lambda *_args: True)
    def fail_evidence(_id):
        raise StorageError("RECOVERY_REQUIRED")
    monkeypatch.setattr(registry, "_evidence", fail_evidence)
    with pytest.raises(StorageError) as error:
        registry.capture_existing_identities()
    assert error.value.code == "RECOVERY_REQUIRED"


def test_workspace_startup_skips_unavailable_identity_marker(tmp_path, monkeypatch):
    from astrophoto.storage import locations

    registry = locations.WorkspaceRegistry(tmp_path, "instance", None)
    monkeypatch.setattr(registry, "list", lambda: [SimpleNamespace(id="workspace", root_path=str(tmp_path))])
    def unavailable(*_args):
        raise PermissionError("workspace unavailable")
    monkeypatch.setattr(locations, "marker_matches", unavailable)
    registry.capture_existing_identities()
    assert registry._known_evidence == {}


def test_workspace_verification_does_not_hide_evidence_access_failure(tmp_path, monkeypatch):
    from astrophoto.storage.locations import WorkspaceRegistry

    registry = WorkspaceRegistry(tmp_path, "instance", None)
    monkeypatch.setattr(registry, "directory_identity", lambda _path: {"volume": "volume", "inode": 1})
    def unavailable(_id):
        raise PermissionError("evidence unavailable")
    monkeypatch.setattr(registry, "_evidence", unavailable)
    with pytest.raises(PermissionError, match="evidence unavailable"):
        registry.verify_location("workspace", tmp_path)


def test_cache_status_propagates_internal_storage_error(tmp_path, monkeypatch):
    from astrophoto.storage import cache

    manager = cache.CacheManager(SimpleNamespace(root=tmp_path, instance_id="instance"))
    def fail_path(_path):
        raise StorageError("RECOVERY_REQUIRED")
    monkeypatch.setattr(cache, "checked_path", fail_path)
    with pytest.raises(StorageError) as error:
        manager.status({"cache": {"path": str(tmp_path), "max_size_gb": 1}})
    assert error.value.code == "RECOVERY_REQUIRED"


@pytest.mark.parametrize("kind", ["cache", "scratch"])
def test_marker_access_failure_reaches_cache_consumer(tmp_path, monkeypatch, kind):
    from astrophoto.storage import cache, initializer

    manager = cache.CacheManager(SimpleNamespace(root=tmp_path, instance_id="instance"))
    if kind == "cache":
        bucket = tmp_path / "previews"
        bucket.mkdir()
        entry = bucket / ("a" * 32 + ".cache")
        entry.write_bytes(b"data")
        (bucket / (entry.name + ".json")).write_text("{}", encoding="utf-8")
    else:
        bucket = tmp_path / "processing"
        folder = bucket / "aggregate-12345678"
        folder.mkdir(parents=True)
        (folder / "owner.json").write_text("{}", encoding="utf-8")
    def fail_read(_path):
        raise PermissionError("marker access failed")
    monkeypatch.setattr(initializer, "read_json", fail_read)
    with pytest.raises(PermissionError, match="marker access failed"):
        if kind == "cache":
            manager._check_budget(tmp_path, {"cache": {"max_size_gb": 1}}, 0)
        else:
            manager._recover_processing_scratch(bucket, "aggregate-", ("mapping.json",), "files")


@pytest.mark.parametrize("failure", [StorageError("RECOVERY_REQUIRED"), PermissionError("unreadable")])
def test_cache_entry_scan_propagates_unexpected_failures(tmp_path, monkeypatch, failure):
    from astrophoto.storage import cache

    bucket = tmp_path / "previews"
    bucket.mkdir()
    entry = bucket / ("a" * 32 + ".cache")
    entry.write_bytes(b"data")
    checked = cache.checked_path
    def fail_candidate(path):
        if path == entry:
            raise failure
        return checked(path)
    monkeypatch.setattr(cache, "checked_path", fail_candidate)
    manager = cache.CacheManager(SimpleNamespace(root=tmp_path, instance_id="instance"))
    with pytest.raises(type(failure)):
        list(manager._entries(tmp_path, ("previews",)))


@pytest.mark.parametrize("failure", [StorageError("INVALID_STORAGE_PATH"), FileNotFoundError()])
def test_cache_entry_scan_skips_unsafe_or_disappeared_entries(tmp_path, monkeypatch, failure):
    from astrophoto.storage import cache

    bucket = tmp_path / "previews"
    bucket.mkdir()
    entry = bucket / ("a" * 32 + ".cache")
    entry.write_bytes(b"data")
    checked = cache.checked_path
    def fail_candidate(path):
        if path == entry:
            raise failure
        return checked(path)
    monkeypatch.setattr(cache, "checked_path", fail_candidate)
    manager = cache.CacheManager(SimpleNamespace(root=tmp_path, instance_id="instance"))
    assert list(manager._entries(tmp_path, ("previews",))) == []


@pytest.mark.parametrize("failure", [StorageError("RECOVERY_REQUIRED"), PermissionError("unreadable")])
def test_scratch_recovery_propagates_unexpected_failures(tmp_path, monkeypatch, failure):
    from astrophoto.storage import cache

    folder = tmp_path / "aggregate-12345678"
    folder.mkdir()
    checked = cache.checked_path
    def fail_folder(path):
        if path == folder:
            raise failure
        return checked(path)
    monkeypatch.setattr(cache, "checked_path", fail_folder)
    manager = cache.CacheManager(SimpleNamespace(root=tmp_path, instance_id="instance"))
    with pytest.raises(type(failure)):
        manager._recover_processing_scratch(tmp_path, "aggregate-", ("mapping.json",), "files")


def test_volume_snapshot_propagates_invalid_configuration(monkeypatch):
    from astrophoto.storage import capacity

    service = capacity.VolumeCapacity(None)
    monkeypatch.setattr(capacity, "volume_identity", lambda _path: "volume")
    def fail(_path):
        raise StorageError("RECOVERY_REQUIRED")
    monkeypatch.setattr(service, "_balance", fail)
    with pytest.raises(StorageError) as error:
        service.snapshot([{"root_path": "workspace", "free_bytes": 1}])
    assert error.value.code == "RECOVERY_REQUIRED"


def test_volume_snapshot_skips_unavailable_volume(monkeypatch):
    from astrophoto.storage import capacity

    service = capacity.VolumeCapacity(None)
    def unavailable(_path):
        raise OSError("volume unavailable")
    monkeypatch.setattr(capacity, "volume_identity", unavailable)
    assert service.snapshot([{"root_path": "workspace", "free_bytes": 1}]) == []


@pytest.mark.parametrize("code", ["SOURCE_CHANGED", "COPY_VERIFY_FAILED", "INTERNAL_STORAGE_ERROR"])
def test_discard_target_only_skips_verified_file_mismatch(tmp_path, monkeypatch, code):
    from astrophoto.storage import migration

    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    target.mkdir()
    (source / "file.fit").write_bytes(b"source")
    (target / "file.fit").write_bytes(b"target")
    operation = SimpleNamespace(phase="failed", plan={"source": str(source), "target": str(target),
        "workspace_id": "workspace", "files": {"file.fit": [6, 0]}}, receipt={})
    registry = SimpleNamespace(instance_id="instance", lease=lambda _workspace: nullcontext(),
                               require=lambda _workspace: source)
    runtime = SimpleNamespace(workspaces=registry, operations=SimpleNamespace(get=lambda *_args: operation),
                              db=None, capacity=None)
    service = migration.WorkspaceMigrationService(runtime)
    monkeypatch.setattr(migration, "marker_matches", lambda *_args: True)
    def fail(*_args):
        raise StorageError(code)
    monkeypatch.setattr(service, "_matches", fail)
    if code == "INTERNAL_STORAGE_ERROR":
        with pytest.raises(StorageError) as caught:
            service.discard_target("operation")
        assert caught.value.code == code
    else:
        assert service.discard_target("operation")["files"] == []
    assert (target / "file.fit").exists()


@pytest.mark.parametrize("requested", [5, 10])
@pytest.mark.parametrize("code", ["OBJECT_CONFLICT", "MANAGED_PATH_TOO_LONG", "INSUFFICIENT_DISK_SPACE", "INTERNAL_STORAGE_ERROR"])
def test_partial_preflight_only_turns_option_conflicts_into_reasons(monkeypatch, requested, code):
    from astrophoto.storage import migration

    service = migration.WorkspaceMigrationService(SimpleNamespace(workspaces=None, operations=None, db=None, capacity=None))
    def fail(*_args):
        raise StorageError(code)
    monkeypatch.setattr(migration, "_check_target_keys", fail)
    groups = [{"id": "one", "bytes": 10, "members": ["file.fit"]}]
    if code == "INTERNAL_STORAGE_ERROR":
        with pytest.raises(StorageError) as caught:
            service._partial_options(None, None, groups, requested, [])
        assert caught.value.code == code
    else:
        options, reason = service._partial_options(None, None, groups, requested, [])
        assert options == [] and reason == code


def test_partial_preflight_checks_next_group_after_path_too_long(monkeypatch):
    from astrophoto.storage import migration

    service = migration.WorkspaceMigrationService(SimpleNamespace(workspaces=None, operations=None, db=None, capacity=None))
    def check(_target, members, *_args):
        if list(members) == ["long.fit"]:
            raise StorageError("MANAGED_PATH_TOO_LONG")
    monkeypatch.setattr(migration, "_check_target_keys", check)
    monkeypatch.setattr(service, "_check_capacity", lambda *_args: None)
    groups = [{"id": "long", "bytes": 10, "members": ["long.fit"]},
              {"id": "short", "bytes": 11, "members": ["short.fit"]}]
    options, reason = service._partial_options(None, None, groups, 5, [])
    assert options[0]["groups"] == ["short"] and reason is None


def wait(service, operation_id, kind="import"):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        status = service.operations.status(operation_id, kind)
        if status["phase"] in {"completed", "cancelled", "failed"} or status["error"]:
            return status
        time.sleep(0.025)
    raise AssertionError(status)


def copied_asset(service, tmp_path, name="a.fit"):
    source = tmp_path / "capture" / name
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(f"FITS payload {name}".encode())
    job = service.imports.import_assets(ImportSubmission(
        sources=[str(source)], idempotency_key=name,
    ))
    assert wait(service, job)["phase"] == "completed"
    asset = next(row for row in service.assets.list()["assets"] if row["name"] == name)
    return asset["id"], service.assets.resolve_asset(asset["id"])


def test_r01_cleanup_verifies_target_before_reporting_cleared(tmp_path, monkeypatch):
    service = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        workspace = load_storage_settings(service.root)["workspace"]["default_workspace_id"]
        asset, managed = copied_asset(service, tmp_path)
        content = managed.read_bytes()
        source_root = service.workspaces.require(workspace)
        relative = managed.relative_to(source_root)
        target = tmp_path / "target"
        def interrupt_cleanup(*_args):
            raise StorageError("RECOVERY_REQUIRED")

        with monkeypatch.context() as patch:
            patch.setattr(service.migrations, "_complete", interrupt_cleanup)
            operation = service.migrations.start({"workspace_id": workspace, "target_path": str(target),
                                                  "idempotency_key": "r01"})
            interrupted = wait(service, operation, "migration")
            assert interrupted["phase"] == "committed" and interrupted["error"]["code"] == "RECOVERY_REQUIRED"

        shutil.rmtree(source_root)
        migrated = target / relative
        migrated.unlink()
        for damaged in (None, b"x" * len(content)):
            if damaged is not None:
                migrated.write_bytes(damaged)
            service.operations.retry(operation, "migration")
            result = wait(service, operation, "migration")
            assert result["phase"] == "committed" and result["error"]["code"] == "SOURCE_CLEANUP_PENDING"
            assert result["receipt"]["cleanup_remaining"] == [relative.as_posix()]
            assert result["receipt"]["cleared"] == 0
            assert service.workspaces.get(workspace).root_path == str(target)
        migrated.write_bytes(content)
        service.operations.retry(operation, "migration")
        result = wait(service, operation, "migration")
        assert result["phase"] == "completed" and result["error"] is None
        assert result["receipt"]["cleared"] == 1 and result["receipt"]["cleanup_remaining"] == []
        assert service.assets.resolve_asset(asset).read_bytes() == content and not source_root.exists()
    finally:
        service.close()


def test_r02_validate_reports_registered_files_that_are_missing(tmp_path):
    service = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        workspace = load_storage_settings(service.root)["workspace"]["default_workspace_id"]
        asset, managed = copied_asset(service, tmp_path)
        kept, kept_path = copied_asset(service, tmp_path, "kept.fit")
        kept_content = kept_path.read_bytes()
        content = managed.read_bytes()
        relative = managed.relative_to(service.workspaces.require(workspace)).as_posix()
        managed.unlink()
        for view in (service.workspaces.validate(workspace), service.snapshot("test")["workspaces"][0]):
            assert view["status"] == "partial" and view["missing_count"] == 1, view
            assert view["missing"] == [{"asset_id": asset, "relative_key": relative}]
        assert service.assets.resolve_asset(kept).read_bytes() == kept_content
        _, new = copied_asset(service, tmp_path, "new.fit")
        assert new.is_file()
        managed.write_bytes(content)
        view = service.workspaces.validate(workspace)
        assert view["status"] == "online" and view["missing_count"] == 0 and view["missing"] == []
    finally:
        service.close()


def test_r05_remove_blocks_the_target_of_an_active_migration(tmp_path):
    service = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        source = load_storage_settings(service.root)["workspace"]["default_workspace_id"]
        target = service.workspaces.register(str(tmp_path / "target"), "Target")
        with service.db.session() as session:
            session.add(StorageOperation(id="active-migration", kind="migration", key="synthetic", phase="copying",
                                         request={}, plan={"workspace_id": source, "target_workspace_id": target["id"]},
                                         receipt={}))
        with pytest.raises(StorageError, match="STORAGE_BUSY"):
            service.workspaces.remove(target["id"], target["revision"])
    finally:
        service.close()


def test_r04_data_root_preflight_reports_missing_registered_files(tmp_path):
    source, target = tmp_path / "old", tmp_path / "new"
    roots = DataRoots(source)
    service = roots.open(source, lambda path: AstroPhotoRuntime.initialize(path, {}))
    try:
        asset, managed = copied_asset(service, tmp_path)
        workspace = load_storage_settings(service.root)["workspace"]["default_workspace_id"]
        workspace_root = service.workspaces.require(workspace)
    finally:
        service.close()
    managed.unlink()
    expected = {"workspace_id": workspace, "path": str(workspace_root), "missing_count": 1,
                "missing": [{"asset_id": asset, "relative_key": managed.relative_to(workspace_root).as_posix()}]}
    before = roots.catalog.read_bytes()
    for action in (roots.plan, roots.move):
        with pytest.raises(StorageError) as error:
            action(source, target)
        assert error.value.code == "WORKSPACE_FILES_MISSING" and error.value.details == expected
        assert not target.exists() and roots.catalog.read_bytes() == before


def test_r03_offline_move_crash_before_catalog_update_stays_recoverable(tmp_path, monkeypatch):
    source, target = tmp_path / "old", tmp_path / "new"
    roots = DataRoots(source)
    def factory(path):
        return AstroPhotoRuntime.initialize(path, {})

    service = roots.open(source, factory)
    try:
        asset, managed = copied_asset(service, tmp_path)
        relative = managed.relative_to(source)
        content = managed.read_bytes()
    finally:
        service.close()
    before = roots.catalog.read_bytes()
    write = data_root.write_json_atomically

    def interrupt_switch(path, value, **options):
        if path == roots.catalog:
            assert (source / TRANSFER_MARKER).is_file() and (target / relative).read_bytes() == content
            raise OSError("interrupted before catalog replace")
        write(path, value, **options)

    with monkeypatch.context() as patch:
        patch.setattr(data_root, "write_json_atomically", interrupt_switch)
        with pytest.raises(StorageError) as failed_move:
            roots.move(source, target)
        assert failed_move.value.code == "RECOVERY_REQUIRED"
        assert failed_move.value.details == {"source": str(source), "target": str(target), "activated": None}
    assert roots.catalog.read_bytes() == before
    with pytest.raises(StorageError, match="does not match its active instance"):
        DataRoots(target).open(target, factory)
    recovered = roots.open(source, factory)
    try:
        assert recovered.root == source and recovered.assets.resolve_asset(asset) == managed
        assert not (source / TRANSFER_MARKER).exists() and managed.read_bytes() == content
    finally:
        recovered.close()

    target = tmp_path / "rolled-back"
    roots.move(source, target)

    def interrupt_rollback(path):
        assert path == source and (source / TRANSFER_MARKER).is_file()
        raise OSError("interrupted after rollback catalog replace")

    with monkeypatch.context() as patch:
        patch.setattr(roots, "_clear_active_transfer_marker", interrupt_rollback)
        with pytest.raises(StorageError) as failed_rollback:
            roots.rollback(target)
        assert failed_rollback.value.code == "RECOVERY_REQUIRED"
        assert failed_rollback.value.details == {"active": str(source), "rolled_back": True}
    restored = roots.open(target, factory)
    try:
        assert restored.root == source and restored.data_root_receipt["rolled_back"]
        assert restored.assets.resolve_asset(asset).read_bytes() == content and (target / TRANSFER_MARKER).is_file()
    finally:
        restored.close()
