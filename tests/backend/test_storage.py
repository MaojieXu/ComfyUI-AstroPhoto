import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError

from astrophoto.assets.imports.schemas import ImportPreview, ImportSubmission
from astrophoto.core.config import write_json_atomically
from astrophoto.storage.config import load_storage_settings
from astrophoto.core.errors import StorageError
from astrophoto.database.models import AssetLocation
from astrophoto.equipment.devices.schemas import CreateDevice
from astrophoto.storage.initializer import WORKSPACE_MARKER
from astrophoto.app import AstroPhotoRuntime


@pytest.fixture
def service(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    storage.equipment.create_equipment(CreateDevice(
        equipment_type="camera", name="Storage test camera", product_name="Fixture",
    ))
    yield storage
    storage.operations.pool.shutdown(wait=True)


def subframes(name="Storage test frames"):
    return {"kind": "subframe_collection", "name": name, "frame_type": "dark",
            "camera": "Storage test camera"}


def file_at(path, data=b"FITS bytes\x00\xff"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def receipt(service, operation_id, kind="import", phase=None):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        result = service.operations.status(operation_id, kind)
        if result["phase"] == phase or result["phase"] in {"completed", "cancelled", "failed"} or result["error"]:
            return result
        time.sleep(0.025)
    raise AssertionError(result)


def remove_workspace(service, workspace, revision):
    impact = service.workspace_removal_impact(workspace, revision)
    return service.remove_workspace(workspace, revision, impact["impact_revision"])


def default_id(service):
    return load_storage_settings(service.root)["workspace"]["default_workspace_id"]


@pytest.mark.parametrize("offline", [False, True])
def test_remove_location_deletes_owned_records_and_only_online_files(service, tmp_path, offline):
    archive = service.workspaces.register(str(tmp_path / "archive"), "Archive")
    source = file_at(tmp_path / "original.fit", b"original")
    job = submit_subframes(service,
        sources=[str(source)], workspace_id=archive["id"],
        catalog=subframes(), idempotency_key="remove-test",
    )
    assert receipt(service, job)["receipt"]["copied"] == 1
    asset, = service.assets.list()["assets"]
    managed = service.assets.resolve_asset(asset["id"])
    workspace = Path(archive["root_path"])
    unrelated = file_at(workspace / "unrelated.fit", b"keep")
    if offline:
        detached = tmp_path / "detached"
        workspace.rename(detached)
    impact = service.workspace_removal_impact(archive["id"], archive["revision"])
    assert impact["offline"] is offline and impact["path"] == str(workspace)
    assert impact["asset_ids"] == [asset["id"]]
    with pytest.raises(StorageError, match="impact changed"):
        service.remove_workspace(archive["id"], archive["revision"], "0" * 64)
    assert service.remove_workspace(archive["id"], archive["revision"], impact["impact_revision"]) == {"removed": True}
    assert not service.assets.list()["assets"]
    assert len(service.workspaces.list()) == 1
    assert source.read_bytes() == b"original"
    if offline:
        assert (detached / managed.relative_to(workspace)).read_bytes() == b"original"
        assert (detached / unrelated.name).read_bytes() == b"keep"
    else:
        assert not managed.exists()
        assert unrelated.read_bytes() == b"keep"


@pytest.mark.parametrize("all_offline", [False, True])
def test_remove_preferred_location_respects_position_order(service, tmp_path, all_offline):
    source = service.workspaces.get(default_id(service))
    first = service.workspaces.register(str(tmp_path / "first"), "First")
    second = service.workspaces.register(str(tmp_path / "second"), "Second")
    Path(first["root_path"]).rename(tmp_path / "first-offline")
    if all_offline:
        Path(second["root_path"]).rename(tmp_path / "second-offline")
    assert remove_workspace(service, source.id, source.revision)["removed"]
    assert default_id(service) == (first if all_offline else second)["id"]
    assert remove_workspace(service, second["id"], second["revision"])["removed"]
    with pytest.raises(StorageError, match="DEFAULT_WORKSPACE_REQUIRED"):
        service.workspace_removal_impact(first["id"], first["revision"])


def test_remove_workspace_detaches_calibration_without_removing_shared_group(service, tmp_path):
    from uuid import uuid4

    from astrophoto.assets.catalog.writes import create_resource
    from astrophoto.assets.library.writes import insert_asset, insert_location
    from astrophoto.database.catalog_models import CalibrationBinding, Project, ProjectNode, Subframe, SubframeCollection

    target = service.workspaces.register(str(tmp_path / "target"), "Target")
    group, removed, kept, master, project, node = (str(uuid4()) for _ in range(6))
    with service.db.session(transaction="write") as session:
        create_resource(session, "subframe_collection", group, {
            "name": "Lights", "frame_type": "light", "calibration_state": "unknown",
        })
        for ident, workspace, name, folder in (
            (removed, target["id"], "first.fit", "subframes"),
            (kept, default_id(service), "second.fit", "subframes"),
            (master, target["id"], "dark.fit", "masters"),
        ):
            root = Path(service.workspaces.get(workspace).root_path)
            key = f"objects/{folder}/{ident}/{name}"
            path = file_at(root / key)
            insert_asset(session, ident, name, path.stat().st_size, path.stat().st_mtime_ns)
            insert_location(session, ident, workspace_id=workspace, relative_key=key)
        create_resource(session, "calibration_master", master, {"name": "Dark", "type": "dark"})
        session.add_all([Subframe(id=removed, collection_id=group, frame_index=0),
                         Subframe(id=kept, collection_id=group, frame_index=1)])
        session.add(CalibrationBinding(collection_id=group, master_id=master, created_at_utc="now"))
        session.add(Project(id=project, name="Project", name_key="project"))
        session.flush()
        session.add(ProjectNode(id=node, project_id=project, name="Lights", name_key="lights",
                                kind="subframe_collection", resource_id=group))
    impact = service.workspace_removal_impact(target["id"], target["revision"])
    assert impact["calibrations"] == ["Lights / Dark"]
    assert service.remove_workspace(target["id"], target["revision"], impact["impact_revision"])["removed"]
    with service.db.session() as session:
        assert session.get(Subframe, removed) is None
        assert session.get(Subframe, kept) is not None
        assert session.get(SubframeCollection, group) is not None
        assert session.get(ProjectNode, node).resource_id == group
        assert session.get(CalibrationBinding, (group, master)) is None


def test_workspace_deletion_can_finish_after_partial_file_failure(service, tmp_path, monkeypatch):
    archive = service.workspaces.register(str(tmp_path / "archive"), "Archive")
    sources = [file_at(tmp_path / "capture" / name) for name in ("one.fit", "two.fit")]
    job = submit_subframes(service,
        sources=[str(path) for path in sources], workspace_id=archive["id"],
        catalog=subframes(), idempotency_key="interrupted-removal",
    )
    assert receipt(service, job)["receipt"]["copied"] == 2
    impact = service.workspace_removal_impact(archive["id"], archive["revision"])
    managed = [service.assets.resolve_asset(key) for key in impact["asset_ids"]]
    unlink = Path.unlink

    def fail_second(path, *args, **kwargs):
        if path == managed[1]:
            raise PermissionError("volume became read-only")
        return unlink(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", fail_second)
        with pytest.raises(StorageError) as error:
            service.remove_workspace(archive["id"], archive["revision"], impact["impact_revision"])
    assert error.value.code == "MANAGED_FILE_DELETE_FAILED"
    assert not managed[0].exists() and managed[1].exists()
    assert service.workspaces.get(archive["id"])
    assert remove_workspace(service, archive["id"], archive["revision"])["removed"]
    assert not any(path.exists() for path in managed)
    assert all(path.exists() for path in sources)


def test_workspace_deletion_rolls_back_database_after_writer_failure(service, tmp_path, monkeypatch):
    from astrophoto.assets.library import writes

    archive = service.workspaces.register(str(tmp_path / "archive"), "Archive")
    source = file_at(tmp_path / "capture" / "rollback.fit")
    job = submit_subframes(service,
        sources=[str(source)], workspace_id=archive["id"], catalog=subframes(),
        idempotency_key="workspace-db-rollback",
    )
    assert receipt(service, job)["receipt"]["copied"] == 1
    impact = service.workspace_removal_impact(archive["id"], archive["revision"])
    asset_id = impact["asset_ids"][0]
    original = writes.remove_workspace_dependents

    def fail_after_mutations(session, workspace, outputs, record_ids):
        original(session, workspace, outputs, record_ids)
        session.flush()
        raise RuntimeError("injected failure after workspace database mutations")

    with monkeypatch.context() as patch:
        patch.setattr(writes, "remove_workspace_dependents", fail_after_mutations)
        with pytest.raises(StorageError) as error:
            service.remove_workspace(archive["id"], archive["revision"], impact["impact_revision"])
        assert error.value.code == "INTERNAL_STORAGE_ERROR"
    assert service.workspaces.get(archive["id"])
    assert any(asset["id"] == asset_id for asset in service.assets.list()["assets"])
    assert source.exists()
    assert remove_workspace(service, archive["id"], archive["revision"])["removed"]


def test_subframe_import_accepts_multiple_sources_in_one_workspace(service, tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    one = first / "one.fit"
    two = second / "two.fit"
    one.write_bytes(b"one")
    two.write_bytes(b"two")
    payload = {"sources": [str(first)], "catalog": subframes(), "settings_revision": load_storage_settings(service.root)["revision"]}
    assert service.imports.preview(ImportPreview(**payload))["file_count"] == 1
    assert service.imports.preview(ImportPreview.model_validate({**payload, "sources": [str(one), str(two)]}))["file_count"] == 2

    original = default_id(service)
    secondary = service.workspaces.register(str(tmp_path / "target"), "Secondary")["id"]
    service.capacity.update_location_policy(
        revision=load_storage_settings(service.root)["revision"],
        order=[original, secondary], quotas={original: 4, secondary: 4},
    )
    with pytest.raises(StorageError, match="NO_AVAILABLE_WORKSPACE"):
        service.imports.preview(ImportPreview(
            sources=[str(one), str(two)], catalog=payload["catalog"],
            settings_revision=load_storage_settings(service.root)["revision"],
        ))


def test_register_requires_empty_selected_directory(service, tmp_path):
    parent = tmp_path / "photos"
    original = file_at(parent / "original.fit", b"original")
    with pytest.raises(StorageError, match="TARGET_NOT_EMPTY"):
        service.workspaces.register(str(parent), "Photos")
    assert not (parent / "AstroPhoto").exists()
    assert original.read_bytes() == b"original"

    empty = tmp_path / "workspace"
    location = service.workspaces.register(str(empty), "Photos")
    assert Path(location["root_path"]) == empty
    assert (empty / WORKSPACE_MARKER).is_file()

    occupied = tmp_path / "occupied"
    existing = file_at(occupied / "AstroPhoto" / "existing.fit", b"existing")
    with pytest.raises(StorageError, match="TARGET_NOT_EMPTY"):
        service.workspaces.register(str(occupied), "Occupied")
    assert existing.read_bytes() == b"existing"


def test_register_volume_root_creates_separate_workspace(service, tmp_path, monkeypatch):
    from astrophoto.storage import locations

    volume = tmp_path / "volume"
    original = file_at(volume / "existing.fit", b"keep")
    monkeypatch.setattr(locations, "_is_volume_root", lambda path: path == volume)
    location = service.workspaces.register(str(volume), "Extra disk")
    workspace = Path(location["root_path"])
    assert workspace == volume / f"AstroPhoto-{location['id']}"
    assert (workspace / WORKSPACE_MARKER).is_file()
    assert original.read_bytes() == b"keep"
    assert not (volume / WORKSPACE_MARKER).exists()


def test_volume_root_detection(tmp_path):
    from astrophoto.storage.locations import _is_volume_root

    assert _is_volume_root(Path(tmp_path.anchor))
    assert not _is_volume_root(tmp_path)
    assert not _is_volume_root(Path("relative"))


def test_location_priority_quota_and_reservation(service, tmp_path):
    first = default_id(service)
    second = service.workspaces.register(str(tmp_path / "second"), "Second")["id"]
    revision = load_storage_settings(service.root)["revision"]
    service.capacity.update_location_policy(
        revision=revision, order=[first, second], quotas={first: 10, second: 20},
    )
    assert service.capacity.select_workspace(11) == second
    assert service.capacity.select_workspace(10) == first
    with service.capacity.reserve(service.workspaces.require(first), 6):
        assert service.capacity.select_workspace(5) == second
        with pytest.raises(StorageError, match="WORKSPACE_QUOTA_EXCEEDED"):
            service.capacity.check(service.workspaces.require(first), 5)
    revision = load_storage_settings(service.root)["revision"]
    service.capacity.update_location_policy(
        revision=revision, order=[second, first], quotas={first: 10, second: 20},
    )
    assert [row["id"] for row in service.snapshot("test")["workspaces"]] == [second, first]
    assert service.capacity.select_workspace(1) == second


def test_import_preview_freezes_automatic_location(service, tmp_path):
    first = default_id(service)
    second = service.workspaces.register(str(tmp_path / "second"), "Second")["id"]
    settings = load_storage_settings(service.root)
    service.capacity.update_location_policy(
        revision=settings["revision"], order=[first, second], quotas={first: 1},
    )
    source = file_at(tmp_path / "capture" / "automatic.fit")
    payload = {"sources": [str(source)], "settings_revision": load_storage_settings(service.root)["revision"]}
    preview = service.imports.preview(ImportPreview(**payload))
    assert preview["workspace_id"] == second
    operation = service.imports.import_assets(ImportSubmission(**payload, preview_id=preview["preview_id"], idempotency_key="auto"))
    result = receipt(service, operation)
    assert result["phase"] == "completed"
    assert result["workspace_id"] == second


def submit_subframes(service, *, idempotency_key, **selection):
    workspace = selection.pop("workspace_id", None)
    if workspace:
        snapshot = service.snapshot("test")
        order = [workspace, *(row["id"] for row in snapshot["workspaces"] if row["id"] != workspace)]
        service.capacity.update_location_policy(revision=snapshot["settings_revision"], order=order, quotas={})
    selection["settings_revision"] = load_storage_settings(service.root)["revision"]
    preview = service.imports.preview(ImportPreview(**selection))
    if workspace:
        assert preview["workspace_id"] == workspace
    return service.imports.import_assets(ImportSubmission(
        **selection, preview_id=preview["preview_id"], idempotency_key=idempotency_key,
    ))


def start_import(service, source, key="test", **options):
    return service.imports.import_assets(ImportSubmission(sources=[str(source)], idempotency_key=key, **options))


def test_first_start_and_reentry(service):
    initial = service.snapshot("test")
    other = AstroPhotoRuntime.initialize(service.root, {})
    assert initial["default_workspace_id"] == default_id(other)
    assert service.workspaces.instance_id == other.workspaces.instance_id
    assert initial["settings_revision"] == 0
    assert initial["cache"]["max_size_gb"] == 200
    assert {path.name for path in (service.root / "database").iterdir()} == {"assets.db"}
    assert initial["database"]["journal_mode"] == "wal"
    assert initial["database"]["foreign_keys"]


def test_bootstrap_interrupted_after_database_commit(tmp_path, monkeypatch):
    from astrophoto.storage.locations import WorkspaceRegistry
    from astrophoto.core.config import read_json

    root = tmp_path / "data"
    with monkeypatch.context() as patched:
        def interrupt(*_args, **_kwargs):
            raise RuntimeError("injected startup failure")
        patched.setattr(WorkspaceRegistry, "capture_existing_identities", interrupt)
        with pytest.raises(RuntimeError, match="injected"):
            AstroPhotoRuntime.initialize(root, {})
    before = read_json(root / "config/manifest.json")
    after = AstroPhotoRuntime.initialize(root, {})
    assert after.workspaces.instance_id == before["instance_id"]
    assert default_id(after) == before["initial_workspace_id"]


@pytest.mark.parametrize(("change", "code"), [
    ("manifest", "RECOVERY_REQUIRED"), ("missing_db", "RECOVERY_REQUIRED"),
    ("corrupt", "DATABASE_INVALID"), ("revision", "DEV_SCHEMA_RESET_REQUIRED"),
])
def test_never_replaces_an_existing_asset_database(service, change, code):
    file = service.db.path
    if change == "manifest":
        (service.root / "config/manifest.json").unlink()
    if change == "missing_db":
        file.rename(file.with_suffix(".saved"))
    if change == "corrupt":
        file.write_bytes(b"not sqlite")
    if change == "revision":
        with sqlite3.connect(file) as conn:
            conn.execute("PRAGMA user_version=9999")
    before = file.read_bytes() if file.exists() else None
    with pytest.raises(StorageError) as error:
        AstroPhotoRuntime.initialize(service.root, {})
    assert error.value.code == code
    assert (file.read_bytes() if file.exists() else None) == before


def test_multi_process_bootstrap(tmp_path):
    code = ("import sys; from pathlib import Path; from astrophoto.app import AstroPhotoRuntime; "
            "s=AstroPhotoRuntime.initialize(Path(sys.argv[1]), {}); print(s.workspaces.instance_id)")
    args = [sys.executable, "-c", code, str(tmp_path / "data")]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as a, subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as b:
        a_result, a_error = a.communicate(timeout=20)
        b_result, b_error = b.communicate(timeout=20)
    assert a.returncode == b.returncode == 0, (a_error, b_error)
    assert a_result and a_result == b_result


def test_foreign_keys_busy_rollback_and_backup(service, tmp_path):
    with pytest.raises(IntegrityError):
        with service.db.session() as session:
            session.add(AssetLocation(id="orphan", asset_id="missing", workspace_id=default_id(service), relative_key="one"))
    with service.db.session() as session:
        assert not list(session.scalars(select(AssetLocation)))
    with service.db.engine.connect() as owner, service.db.engine.connect() as contender:
        owner.exec_driver_sql("BEGIN IMMEDIATE")
        contender.exec_driver_sql("PRAGMA busy_timeout=25")
        with pytest.raises(OperationalError, match="locked"):
            contender.exec_driver_sql("BEGIN IMMEDIATE")
    target = tmp_path / "backup.db"
    service.db.backup(target)
    with sqlite3.connect(target) as copied:
        assert copied.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert copied.execute("SELECT id FROM storage_locations").fetchone() == (default_id(service),)


def test_multiple_workspaces_default_disable_and_offline_status(service, tmp_path):
    a = service.workspaces.register(str(tmp_path / "A"), "A")
    b = service.workspaces.register(str(tmp_path / "B"), "B")
    assert a["id"] != b["id"]
    with pytest.raises(StorageError, match="STORAGE_PATH_CONFLICT"):
        service.workspaces.register(str(tmp_path / "A/nested"), "Nested")
    with pytest.raises(StorageError, match="STORAGE_PATH_CONFLICT"):
        service.cache.configure(str(tmp_path / "B/cache"), 10, 0)
    service.update_settings(0, workspace=a["id"])
    previous = file_at(service.root / "storage" / "outputs/prior.fits")
    service.workspaces.update(b["id"], b["revision"], enabled=False)
    assert service.workspaces.check_status(service.workspaces.get(b["id"]))["status"] == "disabled"
    old = tmp_path / "A"
    new = tmp_path / "Relocated"
    old.rename(new)
    assert service.workspaces.check_status(service.workspaces.get(a["id"]))["status"] == "offline"
    assert not old.exists()
    old.mkdir()
    assert service.workspaces.check_status(service.workspaces.get(a["id"]))["status"] == "identity_mismatch"
    assert previous.is_file()


def test_cache_owner_entries_only_with_live_lease(service, tmp_path):
    first = service.cache.store("previews", b"old")
    root = tmp_path / "alternate"
    assert service.cache.configure(root, 7, 0)["max_size_gb"] == 7
    assert first.read_bytes() == b"old"
    kept = service.cache.store("previews", b"active")
    removed = service.cache.store("previews", b"remove")
    unknown = file_at(root / "previews" / ("a" * 32 + ".cache"), b"not owned")
    managed = file_at(service.root / "storage" / "outputs/keep.fits")
    with service.cache.entry_lock(kept):
        result = service.cache.clear_owned_cache("all")
    assert result == {"removed": 1, "removed_bytes": 6, "skipped": 1, "failed": 0}
    assert unknown.exists() and kept.exists() and not removed.exists() and managed.exists()


def test_processing_scratch_recovers_only_owned_producer_files_without_a_live_lease(service):
    cache = service.cache
    policy = {"prefix": "processor-", "files": ("known.dat",)}
    with cache.scratch(0, **policy) as live:
        assert live.name.startswith("processor-")
        file_at(live / "known.dat")

        def abandoned(name, instance_id=cache.registry.instance_id):
            folder = live.parent / name
            file_at(folder / "known.dat")
            write_json_atomically(folder / "owner.json", {"instance_id": instance_id, "scratch": name})
            return folder

        stale = abandoned("processor-12345678")
        extra = abandoned("processor-abcdefgh")
        file_at(extra / "user.dat")
        foreign = abandoned("processor-ijklmnop", "another-instance")
        other = abandoned("other-12345678")
        with cache.scratch(0, **policy) as fresh:
            assert fresh.is_dir()
            assert not stale.exists()
            assert not (extra / "known.dat").exists()
            assert (extra / "user.dat").exists()
            assert (extra / "owner.json").exists()
            assert all((folder / "known.dat").exists() for folder in (live, foreign, other))
        assert not fresh.exists()
    assert not live.exists()

    with pytest.raises(ValueError, match="Invalid processing scratch policy"):
        with cache.scratch(0, prefix="processor-", files=("../user.dat",)):
            pytest.fail("Unsafe processing policy created a lease")


def test_processing_scratch_retries_transient_windows_cleanup(service, monkeypatch):
    from astrophoto.core import paths
    from astrophoto.storage import cache

    cleanup = cache.TemporaryDirectory.cleanup
    attempts = []

    def cleanup_after_release(directory):
        attempts.append(directory.name)
        if len(attempts) == 1:
            error = PermissionError("briefly locked")
            error.winerror = 32
            raise error
        cleanup(directory)

    with monkeypatch.context() as patch:
        patch.setattr(paths.time, "sleep", lambda _delay: None)
        patch.setattr(cache.TemporaryDirectory, "cleanup", cleanup_after_release)
        with service.cache.scratch(0, prefix="processor-", files=("known.dat",)) as folder:
            file_at(folder / "known.dat")
        assert attempts == [str(folder), str(folder)]
        assert not folder.exists()


def test_multiple_source_roots_are_copied_without_modifying_originals(service, tmp_path):
    a = file_at(tmp_path / "capture/one/a.fits")
    b = file_at(tmp_path / "capture/two/b.ser")
    operation = service.imports.import_assets(ImportSubmission(sources=[str(a.parent), str(b.parent)], idempotency_key="copy"))
    assert receipt(service, operation)["receipt"]["copied"] == 2
    assets = service.assets.list()["assets"]
    assert {service.assets.resolve_asset(row["id"]).read_bytes() for row in assets} == {a.read_bytes(), b.read_bytes()}
    assert all(service.assets.resolve_asset(row["id"]) not in {a, b} for row in assets)
    assert a.exists() and b.exists()


def test_copy_import_idempotency_and_real_bytes(service, tmp_path):
    source = file_at(tmp_path / "capture/photo.fit")
    operation = start_import(service, source)
    result = receipt(service, operation)
    assert result["phase"] == "completed"
    assert result["receipt"]["copied"] == 1
    assert result["receipt"]["verification"] == "size_and_stat"
    asset, = service.assets.list()["assets"]
    managed = service.assets.resolve_asset(asset["id"])
    assert managed.read_bytes() == source.read_bytes()
    assert managed.stat().st_ino != source.stat().st_ino
    assert start_import(service, source) == operation
    with pytest.raises(StorageError, match="IDEMPOTENCY_CONFLICT"):
        start_import(service, file_at(tmp_path / "capture/other.fit"))
    assert not list((service.root / "storage" / ".staging").iterdir())


def test_copy_preflight_blocks_offline_read_only_full_and_unauthorized(service, tmp_path, monkeypatch):
    path = file_at(tmp_path / "capture/file.fits")
    root = service.root / "storage"
    workspace = default_id(service)
    root.rename(service.root / "offline")
    with pytest.raises(StorageError, match="WORKSPACE_OFFLINE"):
        start_import(service, path, workspace_id=workspace)
    (service.root / "offline").rename(root)
    with monkeypatch.context() as patched:
        patched.setattr(os, "access", lambda *_: False)
        with pytest.raises(StorageError, match="WORKSPACE_READ_ONLY"):
            start_import(service, path, workspace_id=workspace)
    with monkeypatch.context() as patched:
        patched.setattr(shutil, "disk_usage", lambda *_: shutil._ntuple_diskusage(20, 20, 0))
        with pytest.raises(StorageError, match="INSUFFICIENT_DISK_SPACE"):
            service.imports.preview(ImportPreview(sources=[str(path)], workspace_id=workspace))
        operation = start_import(service, path, workspace_id=workspace)
        assert receipt(service, operation)["error"]["code"] == "INSUFFICIENT_DISK_SPACE"
    with pytest.raises(StorageError, match="SOURCE_NOT_AUTHORIZED"):
        start_import(service, service.root / "config/settings.json", key="unsafe")
    assert service.assets.list()["assets"] == []


def test_copy_detects_inflight_source_change(service, tmp_path, monkeypatch):
    source = file_at(tmp_path / "capture/a.fits")
    original = service.operations.checkpoint

    def modify(operation):
        original(operation)
        stage = service.root / "storage" / ".staging" / operation
        if stage.exists() and list(stage.glob("*.part")):
            with source.open("ab") as stream:
                stream.write(b"new content")

    monkeypatch.setattr(service.operations, "checkpoint", modify)
    operation = start_import(service, source)
    assert receipt(service, operation)["receipt"]["errors"][0]["code"] == "SOURCE_CHANGED"
    assert not service.assets.list()["assets"]
    assert not list((service.root / "storage" / ".staging").iterdir())


def test_restart_discards_published_copy_without_db_commit(service, tmp_path):
    source = file_at(tmp_path / "capture/a.fits")
    from sqlalchemy import event

    def rollback_before_commit(session, _context):
        if any(isinstance(row, AssetLocation) for row in session.new):
            raise RuntimeError("injected DB rollback after flushing the managed asset")

    event.listen(service.db.sessions.class_, "after_flush", rollback_before_commit)
    try:
        operation = start_import(service, source)
        result = receipt(service, operation)
        assert result["phase"] == "publishing"
        assert result["error"]["code"] == "INTERNAL_STORAGE_ERROR"
        assert not service.assets.list()["assets"]
    finally:
        event.remove(service.db.sessions.class_, "after_flush", rollback_before_commit)
    recovered = AstroPhotoRuntime.initialize(service.root, service.environ)
    recovered.operations.pool.shutdown(wait=True)
    result = receipt(recovered, operation)
    assert result["phase"] == "cancelled" and result["error"]["code"] == "IMPORT_SESSION_ENDED"
    assert result["receipt"]["copied"] == 0
    assert not list((service.root / "storage" / "objects").glob("*/*"))
    assert source.read_bytes() == b"FITS bytes\x00\xff"
    assert not list((service.root / "storage" / ".staging").iterdir())


def test_copy_name_race_finishes_without_leaving_staged_bytes(service, tmp_path, monkeypatch):
    from astrophoto.storage import import_planner

    # Emulate separate disks while retaining actual writes, locks and SQLite transactions.
    monkeypatch.setattr(import_planner, "_physical_disks", lambda root, _volume: {str(root)})
    loser_workspace = service.workspaces.register(str(tmp_path / "other"), "Other")["id"]
    loser_path = file_at(tmp_path / "capture/loser.fit")
    winner_path = file_at(tmp_path / "capture/winner.fit", b"winner")
    publishing, release = Event(), Event()
    advance = service.operations.advance

    def pause_after_checkpoint(operation_id, **changes):
        advance(operation_id, **changes)
        if changes.get("phase") == "publishing" and not publishing.is_set():
            publishing.set()
            assert release.wait(15)

    monkeypatch.setattr(service.operations, "advance", pause_after_checkpoint)
    config = {"kind": "image_result", "asset_type": "image_result", "name": "Same result"}
    settings = load_storage_settings(service.root)
    targets = iter((loser_workspace, default_id(service)))
    monkeypatch.setattr(service.capacity, "select_workspace", lambda _total: next(targets))

    def request_for(path, key):
        body = {"sources": [str(path)], "catalog": config, "settings_revision": settings["revision"]}
        preview = service.imports.preview(ImportPreview(**body))
        return ImportSubmission(**body, preview_id=preview["preview_id"], idempotency_key=key)

    loser_request = request_for(loser_path, "loser")
    winner_request = request_for(winner_path, "winner")
    loser = service.imports.import_assets(loser_request)
    try:
        assert publishing.wait(10)
        winner = service.imports.import_assets(winner_request)
        assert receipt(service, winner)["phase"] == "completed"
    finally:
        release.set()
    result = receipt(service, loser)
    assert result["phase"] == "failed"
    failure, = result["receipt"]["errors"]
    assert failure["entry"] == 1
    assert failure["code"] == "ASSET_NAME_CONFLICT"
    assert failure["stage"]
    assert failure["reason_code"]
    other = service.workspaces.require(loser_workspace)
    assert not list((other / ".staging").iterdir())
    assert not (other / "objects/images/Same result").exists()
    assert (service.workspaces.require(default_id(service)) / "objects/images/Same result/winner.fit").read_bytes() == b"winner"


def remove_registered_asset(service, asset_id):
    from astrophoto.assets.library.managed_delete import remove_file

    return remove_file(service, "asset_lookup", asset_id, None, {})


def test_copy_group_members_and_delete_individually(service, tmp_path):
    first = file_at(tmp_path / "capture/a/light.fit", b"first")
    second = file_at(tmp_path / "capture/b/light2.fit", b"second")
    job = submit_subframes(service,
        sources=[str(first), str(second)], catalog=subframes(),
        idempotency_key="group",
    )
    assert receipt(service, job)["receipt"]["copied"] == 2
    ids = [row["id"] for row in service.assets.list()["assets"]]
    before = [service.assets.resolve_asset(asset_id) for asset_id in ids]
    assert before[0].parent == before[1].parent and before[0] != before[1]
    assert before[0].parent.parent.name == "subframes"
    assert {path.name for path in before} == {"light.fit", "light2.fit"}
    contents = [path.read_bytes() for path in before]
    assert set(contents) == {b"first", b"second"}
    after = before
    remove_registered_asset(service, ids[0])
    assert not after[0].exists() and after[1].read_bytes() == contents[1]
    assert first.read_bytes() == b"first" and second.read_bytes() == b"second"


def test_copied_subframes_are_grouped_and_visible(service, tmp_path):
    from astrophoto.assets.groups.queries import group_summaries
    from astrophoto.database.library_models import AssetImportFrame

    source = tmp_path / "capture"
    file_at(source / "a.fit")
    file_at(source / "b.fit")
    payload = {
        "sources": [str(source)], "settings_revision": service.snapshot("test")["settings_revision"],
        "catalog": subframes("Capture"),
    }
    checked = service.imports.preview(ImportPreview(**payload))
    operation = service.imports.import_assets(ImportSubmission(
        **payload, preview_id=checked["preview_id"], idempotency_key="copied-group",
    ))
    assert receipt(service, operation)["receipt"]["copied"] == 2
    with service.db.session() as session:
        links = list(session.scalars(select(AssetImportFrame).order_by(AssetImportFrame.frame_index)))
        groups = group_summaries(session)
    assert [link.frame_index for link in links] == [0, 1]
    assert len({link.group_id for link in links}) == 1
    assert len(groups) == 1 and groups[0]["count"] == 2 and len(groups[0]["workspaces"]) == 1


def test_group_retry_after_publication_preserves_original_indices_and_sibling(service, tmp_path):
    from sqlalchemy import event

    from astrophoto.database.library_models import AssetImportFrame

    a = file_at(tmp_path / "a.fit")
    b = file_at(tmp_path / "b.fit")

    def rollback_second(session, _context):
        if any(isinstance(row, AssetLocation) and row.relative_key.endswith("/b.fit") for row in session.new):
            raise RuntimeError("interrupt publication of second group member")

    event.listen(service.db.sessions.class_, "after_flush", rollback_second)
    try:
        operation = submit_subframes(service,
            sources=[str(a), str(b)], catalog=subframes(), idempotency_key="restart-group",
        )
        assert receipt(service, operation)["phase"] == "publishing"
    finally:
        event.remove(service.db.sessions.class_, "after_flush", rollback_second)
    service.imports.recover_interrupted(service.operations.get(operation))
    first, = service.assets.list()["assets"]
    path = service.assets.resolve_asset(first["id"])
    assert path.name == "a.fit" and [file.name for file in path.parent.iterdir()] == ["a.fit"]
    retry = service.imports.retry_remaining(operation)
    assert receipt(service, retry)["receipt"]["copied"] == 1
    with service.db.session() as session:
        members = list(session.scalars(select(AssetImportFrame).order_by(AssetImportFrame.frame_index)))
    assert [row.frame_index for row in members] == [0, 1]
    assert members[0].group_id == members[1].group_id and members[0].asset_id == first["id"]
    assert path.read_bytes() == a.read_bytes() and (path.parent / "b.fit").read_bytes() == b.read_bytes()


def test_named_group_key_protects_unowned_files(service, tmp_path):

    capture = tmp_path / "capture"
    picked = file_at(capture / "full-capture-name.fit")
    job = submit_subframes(service, sources=[str(capture)], catalog=subframes(), idempotency_key="named-group")
    assert receipt(service, job)["receipt"]["copied"] == 1
    asset, = service.assets.list()["assets"]
    assert asset["name"] == picked.name
    physical = service.assets.resolve_asset(asset["id"])
    decoy = physical.with_name("unowned.fit")
    shutil.copy2(physical, decoy)
    with service.db.session() as session:
        row = session.get(AssetLocation, asset["id"])
        saved_key = row.relative_key
        row.relative_key = saved_key.rpartition("/")[0] + "/" + decoy.name
    with pytest.raises(StorageError, match="MANAGED_FILE_OWNERSHIP_UNKNOWN"):
        remove_registered_asset(service, asset["id"])
    with service.db.session() as session:
        session.get(AssetLocation, asset["id"]).relative_key = saved_key
    migrated = physical
    remove_registered_asset(service, asset["id"])
    assert not migrated.exists() and picked.exists() and decoy.exists()


def test_direct_write_intent_protects_removal(service, tmp_path):
    from uuid import uuid4

    from astrophoto.database.library_models import LibraryRecord

    workspace = service.workspaces.get(default_id(service))
    service.workspaces.register(str(tmp_path / "second"), "Second")
    job_id, frame_id = str(uuid4()), str(uuid4())
    with service.db.session() as session:
        session.add(LibraryRecord(id=job_id, kind="direct_import", data={"phase": "importing"}))
        session.add(LibraryRecord(id=frame_id, kind="direct_import_entry", data={
            "job_id": job_id, "workspace_id": workspace.id, "status": "pending", "writing": True}))
    with pytest.raises(StorageError, match="STORAGE_BUSY"):
        service.workspace_removal_impact(workspace.id, workspace.revision)
    with service.db.session() as session:
        frame = session.get(LibraryRecord, frame_id)
        frame.data = {"job_id": job_id, "workspace_id": workspace.id, "status": "failed"}
    assert remove_workspace(service, workspace.id, workspace.revision) == {"removed": True}


def test_cancel_partial_staging(service, tmp_path, monkeypatch):
    source = file_at(tmp_path / "capture/a.fits")
    original = service.operations.checkpoint

    def cancel(operation):
        staging = service.root / "storage" / ".staging" / operation
        if staging.exists() and list(staging.glob("*.part")):
            service.operations.cancel(operation, "import")
        original(operation)

    monkeypatch.setattr(service.operations, "checkpoint", cancel)
    operation = start_import(service, source)
    assert receipt(service, operation)["phase"] == "cancelled"
    assert not service.assets.list()["assets"]
    assert source.exists() and not list((service.root / "storage" / ".staging").iterdir())


def test_process_exit_during_copy_discards_own_staging(service, tmp_path):
    source = file_at(tmp_path / "capture/abrupt.fits")
    child = """
import os
import sys
from pathlib import Path
from astrophoto.assets.imports.schemas import ImportSubmission
from astrophoto.app import AstroPhotoRuntime
root, capture = (Path(p) for p in sys.argv[1:])
service = AstroPhotoRuntime.initialize(root, {})
original = service.operations.checkpoint
def stop(operation_id):
    staging = root / "storage" / ".staging" / operation_id
    if staging.exists() and list(staging.glob("*.part")):
        os._exit(77)
    original(operation_id)
service.operations.checkpoint = stop
service.imports.import_assets(ImportSubmission(sources=[str(capture)], idempotency_key="abrupt"))
service.operations.pool.shutdown(wait=True)
"""
    process = subprocess.run([sys.executable, "-c", child, str(service.root), str(source)], timeout=20)
    assert process.returncode == 77
    pending, = service.operations.recent()
    assert pending["phase"] == "importing"
    assert service.assets.list()["assets"] == []
    recovered = AstroPhotoRuntime.initialize(service.root, service.environ)
    recovered.operations.pool.shutdown(wait=True)
    result = receipt(recovered, pending["operation_id"])
    assert result["phase"] == "cancelled" and result["error"]["code"] == "IMPORT_SESSION_ENDED"
    assert not recovered.assets.list()["assets"]
    assert source.read_bytes() == b"FITS bytes\x00\xff"
    assert not list((service.root / "storage" / ".staging").iterdir())


def test_pending_formal_intake_blocks_workspace_changes(service, tmp_path):
    from uuid import uuid4

    from astrophoto.assets.library.writes import begin_node_result_intake
    from astrophoto.database.library_models import LibraryRecord

    workspace = service.workspaces.register(str(tmp_path / "archive"), "Archive")
    job_id = str(uuid4())
    with service.db.session(transaction="write") as session:
        begin_node_result_intake(session, job_id, {"workspace_id": workspace["id"]})
    with pytest.raises(StorageError, match="STORAGE_BUSY"):
        remove_workspace(service, workspace["id"], workspace["revision"])
    assert service.workspaces.get(workspace["id"]).root_path == workspace["root_path"]
    with service.db.session(transaction="write") as session:
        session.delete(session.get(LibraryRecord, f"node_result_intake_{job_id}"))
    assert remove_workspace(service, workspace["id"], workspace["revision"])["removed"]


def test_volume_budget_uses_all_space_until_quota_is_set(service, tmp_path, monkeypatch):
    default = default_id(service)
    other = service.workspaces.register(str(tmp_path / "other"), "Other")
    root = service.workspaces.require(default)
    monkeypatch.setattr(shutil, "disk_usage", lambda path: shutil._ntuple_diskusage(100, 0, 100))
    assert service.capacity.check(root, 100) == 100
    with service.capacity.reserve(root, 40):
        with pytest.raises(StorageError, match="INSUFFICIENT_DISK_SPACE"):
            service.capacity.check(Path(other["root_path"]), 61)
    service.capacity.configure(default, 10, 0)
    with pytest.raises(StorageError, match="VOLUME_QUOTA_EXCEEDED"):
        service.capacity.check(Path(other["root_path"]), 11)
    service.capacity.configure(other["id"], None, 1)
    assert service.capacity.check(root, 100) == 100


def test_close_clears_nonempty_session_cache_and_keeps_managed_assets(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {}, host_temp=tmp_path / "host-temp")
    reference = file_at(tmp_path / "capture/asset.fit")
    job = start_import(storage, reference)
    assert receipt(storage, job)["phase"] == "completed"
    asset = storage.assets.resolve_asset(storage.assets.list()["assets"][0]["id"])
    preview = storage.cache.store("previews", b"preview")
    diagnostic = storage.cache.store("processing", b"diagnostic")
    unknown = file_at(preview.parent / "user-file", b"user")
    storage.close()
    assert not preview.exists() and not diagnostic.exists()
    assert asset.read_bytes() == reference.read_bytes() and unknown.read_bytes() == b"user"


def test_reject_links_unc_and_relative_paths(service, tmp_path):
    from astrophoto.storage.paths import canonicalize_root, safe_join_workspace

    for unsafe in ("relative", r"\\server\share", str(tmp_path.anchor)):
        with pytest.raises(StorageError):
            canonicalize_root(unsafe)
    for unsafe in ("../outside", "objects//a", "objects/CON", "objects/a:stream"):
        with pytest.raises(StorageError):
            safe_join_workspace(service.root / "storage", unsafe)
    real = tmp_path / "real"
    real.mkdir()
    redirect = tmp_path / "redirect"
    try:
        redirect.symlink_to(real, target_is_directory=True)
    except (NotImplementedError, OSError):
        if os.name != "nt":
            raise
        subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/j", str(redirect), str(real)], check=True, capture_output=True)
    with pytest.raises(StorageError):
        service.workspaces.register(redirect / "new", "unsafe")
    assert not list(real.iterdir())


def test_copy_from_distinct_windows_volumes(service, tmp_path):
    volume = os.environ.get("ASTROPHOTO_TEST_SECOND_VOLUME")
    if not volume:
        pytest.skip("Second local volume unavailable")
    with TemporaryDirectory(prefix="astrophoto-reference-", dir=volume) as temporary:
        capture_a = tmp_path / "capture"
        capture_b = Path(temporary).resolve()
        first = file_at(capture_a / "first.fit", b"from first volume")
        second = file_at(capture_b / "second.ser", b"from second volume")
        assert first.stat().st_dev != second.stat().st_dev
        operation = service.imports.import_assets(ImportSubmission(
            sources=[str(capture_a), str(capture_b)], idempotency_key="cross-volume-reference",
        ))
        result = receipt(service, operation)
        assert result["receipt"]["copied"] == 2
        assert {service.assets.resolve_asset(asset["id"]).read_bytes() for asset in service.assets.list()["assets"]} == {first.read_bytes(), second.read_bytes()}
        assert first.read_bytes() == b"from first volume" and second.read_bytes() == b"from second volume"
        assert any((service.root / "storage" / "objects").iterdir())


def test_explicit_wal_failure_has_no_fake_ready(tmp_path):
    from sqlalchemy import event
    from astrophoto.database.manager import DatabaseManager

    database = DatabaseManager(tmp_path / "wal-unavailable.db")

    @event.listens_for(database.engine, "before_cursor_execute", retval=True)
    def previous_journal(connection, cursor, statement, parameters, context, executemany):
        if statement == "PRAGMA journal_mode=WAL":
            return "PRAGMA journal_mode=DELETE", parameters
        return statement, parameters

    with pytest.raises(StorageError, match="WAL_UNAVAILABLE"):
        database.initialize("test", creating=True)
    with sqlite3.connect(database.path) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        assert not connection.execute("SELECT name FROM sqlite_schema WHERE type='table'").fetchall()


def test_v1_reopens_with_schema_only_in_committed_wal(tmp_path, monkeypatch):
    from contextlib import closing

    from astrophoto.database import manager
    from astrophoto.database.manager import DatabaseManager

    path = tmp_path / "assets.db"
    with closing(sqlite3.connect(path)) as keeper:
        assert keeper.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        keeper.execute("PRAGMA wal_autocheckpoint=0")
        keeper.execute("BEGIN")
        keeper.execute("SELECT name FROM sqlite_schema").fetchall()
        DatabaseManager(path).initialize("test", creating=True)
        with closing(sqlite3.connect(f"{path.as_uri()}?immutable=1", uri=True)) as main_only:
            assert main_only.execute("SELECT name FROM sqlite_schema").fetchall() == []
        assert path.with_name("assets.db-wal").stat().st_size > 0
        def forbid_temporary_copy(*_args, **_kwargs):
            raise AssertionError("revision probing must not copy the database")

        monkeypatch.setattr(manager.tempfile, "TemporaryDirectory", forbid_temporary_copy)
        restarted = DatabaseManager(path)
        restarted.initialize("test", creating=False)
        with restarted.engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT instance_id FROM storage_identity").scalar_one() == "test"
        keeper.rollback()


def test_incompatible_schema_is_preserved(service):
    file = service.db.path
    with sqlite3.connect(file) as conn:
        conn.execute("PRAGMA user_version=1")
        conn.execute("INSERT INTO assets VALUES ('existing', 'existing.fits', 1, 0, '', '')")
    original = file.read_bytes()
    with pytest.raises(StorageError) as rejected:
        AstroPhotoRuntime.initialize(service.root, {})
    assert rejected.value.code == "DEV_SCHEMA_RESET_REQUIRED"
    assert file.read_bytes() == original
