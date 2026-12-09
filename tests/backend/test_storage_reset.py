"""Reset keeps the media workspace and never loses the moved settings or database."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from filelock import FileLock
from sqlalchemy import select

from astrophoto.app import AstroPhotoRuntime
from astrophoto.core.config import read_json, write_json_atomically
from astrophoto.core.errors import StorageError
from astrophoto.database.manager import SIDECAR_SUFFIXES, DatabaseManager
from astrophoto.database.models import StorageLocation
from astrophoto.storage import reset as reset_module
from astrophoto.storage.config import load_storage_settings
from astrophoto.storage.initializer import DATABASE_FILE
from astrophoto.storage.lifecycle import StorageLifecycle, open_storage_resources
from astrophoto.storage.reset import (
    BACKUP_DIRECTORY, RESET_MARKER, committed_reset, complete_pending_reset, load_reset, recovery_hints,
    require_idle, reset_storage as rebuild_storage,
)


@pytest.fixture
def storage(tmp_path):
    service = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    yield service
    service.close()


def workspace_of(service) -> Path:
    return Path(service.workspaces.get(service.initial_workspace_id).root_path)


def media_in(workspace: Path) -> Path:
    media = workspace / "objects" / "2026" / "keep.fit"
    media.parent.mkdir(parents=True, exist_ok=True)
    media.write_bytes(b"frame bytes")
    return media


def write_media_asset(service, workspace: Path):
    from astrophoto.database.models import Asset, AssetLocation

    media = media_in(workspace)
    with service.db.session() as session:
        session.add(Asset(id="11111111-1111-4111-8111-111111111111", name="keep",
                          size_bytes=media.stat().st_size, mtime_ns=media.stat().st_mtime_ns))
        session.add(AssetLocation(id="22222222-2222-4222-8222-222222222222",
                                  asset_id="11111111-1111-4111-8111-111111111111",
                                  workspace_id=service.initial_workspace_id,
                                  relative_key="objects/2026/keep.fit"))
    return media


def reset_storage(root: Path) -> dict:
    return rebuild_storage(root, backup_directory=root.parent if load_reset(root) is None else None)


def backups(root: Path) -> list[Path]:
    directory = root.parent
    return sorted(directory.glob("AstroPhoto-backup-*"))


def corrupt_settings(root: Path) -> None:
    (root / "config/settings.json").write_text("{\"revision\": 1, \"unknown\": true}", encoding="utf-8")


def register_second_workspace(service, tmp_path):
    target = tmp_path / "second"
    target.mkdir()
    return service.workspaces.register(target, "Second")


def test_reset_leaves_originals_intact_when_default_backup_location_is_occupied(storage):
    root = storage.root
    storage.close()
    default = root.parent / "AstroPhoto Backups"
    default.write_bytes(b"existing content")
    originals = {relative: (root / relative).read_bytes() for relative in reset_module._reset_files(root)}
    with pytest.raises(StorageError) as failed:
        rebuild_storage(root)
    assert failed.value.code == "INVALID_STORAGE_PATH"
    assert load_reset(root) is None
    assert default.read_bytes() == b"existing content"
    assert all((root / relative).read_bytes() == contents for relative, contents in originals.items())


def test_reset_with_held_diagnostics_lock_never_moves_business_files(storage):
    root = storage.root
    storage.close()
    originals = {relative: (root / relative).read_bytes() for relative in reset_module._reset_files(root)}
    with FileLock(str(root / "runtime/locks/diagnostics.lock")):
        with pytest.raises(StorageError) as exc:
            reset_storage(root)
    assert exc.value.code == "DIAGNOSTICS_RESET_BLOCKED"
    assert exc.value.details == {"stage": "lock_diagnostics", "reason_code": "store_lock_held"}
    assert load_reset(root) is None and backups(root) == []
    assert all((root / relative).read_bytes() == contents for relative, contents in originals.items())


def test_reset_moves_settings_and_database_into_a_unique_backup(storage):
    root = storage.root
    workspace = workspace_of(storage)
    media = write_media_asset(storage, workspace)
    workspace_id = storage.initial_workspace_id
    settings = load_storage_settings(root)
    database = (root / DATABASE_FILE).read_bytes()
    storage.close()

    result = reset_storage(root)

    backup = Path(result["backup_path"])
    assert backup.parent == root.parent
    assert backups(root) == [backup]
    assert {"config/settings.json", "database/assets.db"} <= set(result["moved"])
    assert {path.relative_to(backup).as_posix() for path in backup.rglob("*") if path.is_file()} == set(result["moved"])
    assert read_json(backup / "config/settings.json") == settings
    assert (backup / DATABASE_FILE).read_bytes() == database
    assert result["workspace"] == {"id": workspace_id, "name": "Local", "path": str(workspace)}
    assert media.read_bytes() == b"frame bytes"

    rebuilt = load_storage_settings(root)
    assert rebuilt["revision"] == 0 and rebuilt["workspace"]["default_workspace_id"] == workspace_id
    database = DatabaseManager(root / DATABASE_FILE, read_only=True)
    try:
        with database.session() as session:
            locations = list(session.scalars(select(StorageLocation)))
    finally:
        database.engine.dispose()
    assert [(row.id, row.name, row.root_path) for row in locations] == [(workspace_id, "Local", str(workspace))]
    assert committed_reset(root) is not None
    complete_pending_reset(root)
    assert load_reset(root) is None


def test_reset_registers_a_second_default_workspace_in_the_rebuilt_database(storage, tmp_path):
    root = storage.root
    second = register_second_workspace(storage, tmp_path)
    storage.update_settings(0, workspace=second["id"])
    media = media_in(Path(second["root_path"]))
    storage.close()

    result = reset_storage(root)

    assert result["workspace"]["id"] == second["id"]
    assert load_storage_settings(root)["workspace"]["default_workspace_id"] == second["id"]
    assert media.read_bytes() == b"frame bytes"


def test_invalid_settings_with_one_workspace_resets_from_the_database(storage):
    root = storage.root
    workspace = workspace_of(storage)
    workspace_id = storage.initial_workspace_id
    media = write_media_asset(storage, workspace)
    storage.close()
    corrupt_settings(root)

    result = reset_storage(root)

    assert result["workspace"]["id"] == workspace_id
    assert load_storage_settings(root)["workspace"]["default_workspace_id"] == workspace_id
    assert media.read_bytes() == b"frame bytes"


def test_ambiguous_original_workspace_creates_empty_location_after_backup(storage, tmp_path):
    root = storage.root
    workspace = workspace_of(storage)
    media = write_media_asset(storage, workspace)
    register_second_workspace(storage, tmp_path)
    storage.close()
    corrupt_settings(root)
    original = (root / "config/settings.json").read_bytes()

    result = reset_storage(root)

    rebuilt = Path(result["workspace"]["path"])
    assert result["workspace"]["new"] is True
    assert rebuilt.parent == root / "storage-recovery" and not rebuilt.is_relative_to(workspace)
    assert not list((rebuilt / "objects").iterdir())
    assert media.read_bytes() == b"frame bytes"
    assert (Path(result["backup_path"]) / "config/settings.json").read_bytes() == original
    assert load_storage_settings(root)["workspace"]["default_workspace_id"] == result["workspace"]["id"]


def test_interrupted_new_workspace_reset_reuses_the_recorded_directory(storage, tmp_path, monkeypatch):
    root = storage.root
    register_second_workspace(storage, tmp_path)
    storage.close()
    corrupt_settings(root)

    with monkeypatch.context() as patch:
        def stop_rebuild(*_args):
            raise StorageError("INSUFFICIENT_DISK_SPACE")

        patch.setattr(reset_module, "_rebuild_database", stop_rebuild)
        with pytest.raises(StorageError, match="INSUFFICIENT_DISK_SPACE"):
            reset_storage(root)

    journal = load_reset(root)
    assert Path(journal["workspace"]["path"]).is_dir()
    result = reset_storage(root)
    assert result["workspace"] == journal["workspace"]
    assert result["backup_path"] == journal["backup"]
    assert len(list((root / "storage-recovery").glob("Local-*"))) == 1

def test_reset_moves_database_sidecars(storage):
    root = storage.root
    workspace = workspace_of(storage)
    settings = load_storage_settings(root)
    workspace_id = storage.initial_workspace_id
    storage.close()
    (root / DATABASE_FILE).write_bytes(b"not a database")
    for suffix in SIDECAR_SUFFIXES:
        Path(str(root / DATABASE_FILE) + suffix).write_bytes(b"sidecar")

    result = reset_storage(root)

    assert sorted(result["moved"]) == ["config/settings.json", "database/assets.db",
                                       "database/assets.db-journal", "database/assets.db-shm",
                                       "database/assets.db-wal"]
    backup = Path(result["backup_path"])
    assert sorted(path.relative_to(backup).as_posix() for path in backup.rglob("*") if path.is_file()) == sorted(
        result["moved"])
    assert load_storage_settings(root)["revision"] == 0
    reopened = AstroPhotoRuntime.initialize(root, {})
    try:
        assert reopened.initial_workspace_id == workspace_id
        assert Path(reopened.workspaces.get(workspace_id).root_path) == workspace
        assert settings["workspace"]["default_workspace_id"] == workspace_id
    finally:
        reopened.close()


def test_failed_copy_preserves_live_files_and_keeps_the_journal(storage, monkeypatch):
    root = storage.root
    workspace = workspace_of(storage)
    settings = load_storage_settings(root)
    database = (root / DATABASE_FILE).read_bytes()
    storage.close()
    original = reset_module.rename_noreplace

    def fail_database_move(source, destination):
        if Path(destination).name == DATABASE_FILE.name:
            raise OSError("interrupted move")
        return original(source, destination)

    monkeypatch.setattr(reset_module, "rename_noreplace", fail_database_move)
    with pytest.raises(OSError):
        reset_storage(root)
    assert load_storage_settings(root) == settings
    assert (root / DATABASE_FILE).read_bytes() == database
    assert load_reset(root)["stage"] == "copying"
    assert workspace.is_dir()


def test_new_default_backup_id_does_not_resume_another_rebuild(storage, monkeypatch):
    root = storage.root
    storage.close()
    originals = {relative: (root / relative).read_bytes() for relative in reset_module._reset_files(root)}
    saved_id = "11111111-1111-4111-8111-111111111111"
    different_id = "22222222-2222-4222-8222-222222222222"

    def interrupt_copy(source, destination):
        raise OSError("stopped during backup")

    with monkeypatch.context() as patch:
        patch.setattr(reset_module, "rename_noreplace", interrupt_copy)
        with pytest.raises(OSError, match="stopped during backup"):
            rebuild_storage(root, backup_id=saved_id)

    journal = load_reset(root)
    assert journal["stage"] == "copying" and journal["backup_id"] == saved_id
    with pytest.raises(StorageError, match="Resume using the available backup location") as failed:
        rebuild_storage(root, backup_id=different_id)
    assert failed.value.code == "RECOVERY_REQUIRED"
    assert load_reset(root) == journal
    assert all((root / relative).read_bytes() == contents for relative, contents in originals.items())
    assert rebuild_storage(root)["backup_path"] == journal["backup"]


def test_interrupted_copy_can_change_unavailable_backup_destination(storage, tmp_path, monkeypatch):
    root = storage.root
    storage.close()
    originals = {relative: (root / relative).read_bytes() for relative in reset_module._reset_files(root)}
    first = tmp_path / "original-choice"
    alternate = tmp_path / "new-choice"
    first.mkdir()
    alternate.mkdir()
    publish = reset_module.rename_noreplace

    def stop_after_first_file(source, destination):
        if destination.name == "assets.db":
            raise OSError("backup disconnected")
        publish(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(reset_module, "rename_noreplace", stop_after_first_file)
        with pytest.raises(OSError, match="backup disconnected"):
            rebuild_storage(root, backup_directory=first)
    assert all((root / name).read_bytes() == data for name, data in originals.items())
    interrupted = load_reset(root)
    unpublished = tmp_path / "offline-drive"
    first.rename(unpublished)
    assert reset_module.reset_backup_status(interrupted)["backup_reselect"] is True

    result = rebuild_storage(root, backup_directory=alternate)
    backup = Path(result["backup_path"])
    assert backup.parent == alternate
    assert all((backup / name).read_bytes() == data for name, data in originals.items())
    assert (unpublished / Path(interrupted["backup"]).name / "config/settings.json").is_file()


def test_interrupted_cutover_requires_the_original_verified_backup(storage, tmp_path, monkeypatch):
    root = storage.root
    storage.close()
    first = tmp_path / "original-choice"
    alternate = tmp_path / "new-choice"
    first.mkdir()
    alternate.mkdir()
    unlink = Path.unlink

    def interrupt(path, *args, **kwargs):
        if path == root / DATABASE_FILE:
            raise OSError("stopped during cutover")
        return unlink(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", interrupt)
        with pytest.raises(OSError, match="stopped during cutover"):
            rebuild_storage(root, backup_directory=first)
    journal = load_reset(root)
    assert journal["stage"] == "moving" and not (root / "config/settings.json").exists()
    offline = tmp_path / "offline-drive"
    first.rename(offline)
    with pytest.raises(StorageError, match="backup location is unavailable"):
        rebuild_storage(root, backup_directory=alternate)
    assert not list(alternate.iterdir())
    offline.rename(first)
    assert rebuild_storage(root)["backup_path"] == journal["backup"]


def test_reset_copies_bytes_to_a_second_volume(storage):
    target = os.environ.get("ASTROPHOTO_TEST_BACKUP_VOLUME")
    if not target:
        pytest.skip("Set ASTROPHOTO_TEST_BACKUP_VOLUME to a writable directory on another volume")
    root = storage.root
    storage.close()
    originals = {relative: (root / relative).read_bytes() for relative in reset_module._reset_files(root)}
    with TemporaryDirectory(prefix="astrophoto-reset-test-", dir=target) as directory:
        assert root.stat().st_dev != Path(directory).stat().st_dev
        events = []
        result = rebuild_storage(root, backup_directory=directory,
                                 progress=lambda step, _file, **metrics: events.append((step, metrics)))
        backup = Path(result["backup_path"])
        assert backup.parent == Path(directory)
        assert all((backup / name).read_bytes() == data for name, data in originals.items())
        stages = [step for step, _ in events]
        assert stages.index("backing_up") < stages.index("verifying") < stages.index("rebuilding")
        # Inspecting a WAL database can create its shared-memory sidecar
        # before the rebuild takes its source snapshot.
        total = sum((backup / name).stat().st_size for name in result["moved"])
        assert ("backing_up", {"copied_bytes": total, "total_bytes": total}) in events
        assert committed_reset(root) is not None


def test_reset_cross_volume_failure_keeps_originals(storage, monkeypatch):
    target = os.environ.get("ASTROPHOTO_TEST_BACKUP_VOLUME")
    if not target:
        pytest.skip("Set ASTROPHOTO_TEST_BACKUP_VOLUME to a writable directory on another volume")
    root = storage.root
    storage.close()
    originals = {relative: (root / relative).read_bytes() for relative in reset_module._reset_files(root)}
    with TemporaryDirectory(prefix="astrophoto-reset-test-", dir=target) as directory:
        backup_root = Path(directory).resolve()
        assert root.stat().st_dev != backup_root.stat().st_dev
        digest = reset_module._check_digest

        def corrupt_backup_copy(path, expected):
            if Path(path).resolve().is_relative_to(backup_root):
                raise StorageError("RECOVERY_REQUIRED", "The reset file does not match its saved checksum",
                                   details={"path": str(path)})
            return digest(path, expected)

        monkeypatch.setattr(reset_module, "_check_digest", corrupt_backup_copy)
        with pytest.raises(StorageError, match="does not match its saved checksum"):
            rebuild_storage(root, backup_directory=directory)
        assert all((root / relative).read_bytes() == data for relative, data in originals.items())
        journal = load_reset(root)
        assert journal["stage"] == "copying" and journal["moved"] == []
        assert committed_reset(root) is None


def test_interrupted_rebuild_is_not_resumed_by_open_but_resumes_on_request(storage, monkeypatch):
    root = storage.root
    workspace = workspace_of(storage)
    media = write_media_asset(storage, workspace)
    settings = load_storage_settings(root)
    storage.close()

    def stop_before_rebuild(*_args, **_kwargs):
        raise StorageError("INSUFFICIENT_DISK_SPACE", "Backup volume is full")

    with monkeypatch.context() as patch:
        patch.setattr(reset_module, "_rebuild", stop_before_rebuild)
        with pytest.raises(StorageError) as stopped:
            reset_storage(root)
    assert stopped.value.code == "INSUFFICIENT_DISK_SPACE"
    journal = load_reset(root)
    assert journal["stage"] == "rebuilding" and journal["moved"] == journal["files"]
    backup = Path(journal["backup"])
    assert read_json(backup / "config/settings.json") == settings

    lifecycle = StorageLifecycle(root, lambda: open_storage_resources(root, {}, coordinate=False))
    try:
        lifecycle.open()
        status = lifecycle.wait()
        assert status["status"] == "waiting_user"
        assert status["error"]["code"] == "RECOVERY_REQUIRED"
        assert status["error"]["details"]["reason"] == "reset_interrupted"
        assert status["error"]["details"]["config_invalid"] is False
        assert status["reset"]["step"] == "failed"
        assert status["reset"]["backup_path"] == str(backup)
        assert status["reset"]["moved"] == journal["moved"]
        assert status["reset"]["error"]["code"] == "RECOVERY_REQUIRED"
        # Opening did not move or rebuild anything.
        assert not (root / "config/settings.json").exists()
        assert not (root / DATABASE_FILE).exists()
        assert read_json(backup / "config/settings.json") == settings
        assert backups(root) == [backup]
    finally:
        lifecycle.close()

    result = reset_storage(root)
    assert result["backup_path"] == str(backup)
    assert result["moved"] == journal["moved"]
    assert backups(root) == [backup]
    assert media.read_bytes() == b"frame bytes"
    assert committed_reset(root) is not None


def test_committed_rebuild_reopens_without_touching_its_files(storage):
    root = storage.root
    workspace = workspace_of(storage)
    workspace_id = storage.initial_workspace_id
    storage.close()
    reset_storage(root)
    backup = Path(load_reset(root)["backup"])
    rebuilt = (root / DATABASE_FILE, root / "config/settings.json")
    identities = [(path.stat().st_dev, path.stat().st_ino, path.stat().st_mtime_ns) for path in rebuilt]

    lifecycle = StorageLifecycle(root, lambda: open_storage_resources(root, {}, coordinate=False))
    try:
        lifecycle.open()
        status = lifecycle.wait()
        assert status["status"] == "ready"
        assert status["reset"]["step"] == "completed"
        assert status["reset"]["backup_path"] == str(backup)
        assert load_reset(root) is None
        assert [(path.stat().st_dev, path.stat().st_ino, path.stat().st_mtime_ns) for path in rebuilt] == identities
        assert load_storage_settings(root)["workspace"]["default_workspace_id"] == workspace_id
        assert Path(lifecycle.storage.workspaces.get(workspace_id).root_path) == workspace
    finally:
        lifecycle.close()


def test_missing_backup_file_stops_the_resume(storage, monkeypatch):
    root = storage.root
    workspace = workspace_of(storage)
    storage.close()

    def stop_before_rebuild(*_args, **_kwargs):
        raise StorageError("INSUFFICIENT_DISK_SPACE")

    with monkeypatch.context() as patch:
        patch.setattr(reset_module, "_rebuild", stop_before_rebuild)
        with pytest.raises(StorageError):
            reset_storage(root)
    journal = load_reset(root)
    backup = Path(journal["backup"])
    (backup / DATABASE_FILE).unlink()

    with pytest.raises(StorageError) as rejected:
        reset_storage(root)

    assert rejected.value.code == "RECOVERY_REQUIRED"
    assert rejected.value.details["backup"] == str(backup)
    assert not (root / DATABASE_FILE).exists()
    assert not (root / "config/settings.json").exists()
    assert workspace.is_dir()


def test_changed_backup_file_stops_the_resume(storage, monkeypatch):
    root = storage.root
    workspace = workspace_of(storage)
    storage.close()

    def stop_before_rebuild(*_args, **_kwargs):
        raise StorageError("INSUFFICIENT_DISK_SPACE")

    with monkeypatch.context() as patch:
        patch.setattr(reset_module, "_rebuild", stop_before_rebuild)
        with pytest.raises(StorageError):
            reset_storage(root)
    journal = load_reset(root)
    (Path(journal["backup"]) / DATABASE_FILE).write_bytes(b"damaged backup")

    with pytest.raises(StorageError) as rejected:
        reset_storage(root)

    assert rejected.value.code == "RECOVERY_REQUIRED"
    assert "checksum" in str(rejected.value)
    assert workspace.is_dir()


def test_journal_must_point_at_a_direct_child_of_the_backup_directory(storage, tmp_path):
    root = storage.root
    workspace = workspace_of(storage)
    storage.close()
    outside = tmp_path / "outside"
    outside.mkdir()
    journal = {"format_version": 1, "instance_id": read_json(root / "config/manifest.json")["instance_id"],
               "stage": "moving", "backup": str(outside), "files": [], "moved": [], "created": [],
               "identities": {}, "created_identities": {},
               "workspace": {"id": storage.initial_workspace_id, "name": "Local", "path": str(workspace)}}
    write_json_atomically(root / RESET_MARKER, journal)

    with pytest.raises(StorageError) as rejected:
        load_reset(root)

    assert rejected.value.code == "RECOVERY_REQUIRED"
    assert rejected.value.details["path"] == str(root / RESET_MARKER)


def test_replaced_database_stops_the_rebuild(storage):
    root = storage.root
    workspace = workspace_of(storage)
    storage.close()
    reset_storage(root)
    journal = load_reset(root)
    assert set(journal["created_identities"]) == {"config/settings.json", "database/assets.db"}
    (root / DATABASE_FILE).unlink()
    (root / DATABASE_FILE).write_bytes(b"foreign database")

    with pytest.raises(StorageError) as rejected:
        reset_storage(root)

    assert rejected.value.code == "RECOVERY_REQUIRED"
    assert "replaced" in str(rejected.value)
    assert rejected.value.details["backup"] == journal["backup"]
    assert workspace.is_dir()


def test_recovery_hints_follow_the_actual_cause(storage):
    root = storage.root
    workspace = workspace_of(storage)
    storage.close()
    assert recovery_hints(root) == {"config_invalid": False, "database_recovery_available": False}

    original = (root / DATABASE_FILE).read_bytes()
    (root / DATABASE_FILE).unlink()
    assert recovery_hints(root) == {"config_invalid": False, "database_recovery_available": True}
    Path(str(root / DATABASE_FILE) + "-wal").write_bytes(b"sidecar")
    assert recovery_hints(root)["database_recovery_available"] is False
    Path(str(root / DATABASE_FILE) + "-wal").unlink()
    (root / DATABASE_FILE).write_bytes(original)

    corrupt_settings(root)
    assert recovery_hints(root) == {"config_invalid": True, "database_recovery_available": False}
    (root / "config/settings.json").unlink()
    assert recovery_hints(root) == {"config_invalid": False, "database_recovery_available": False}
    (root / DATABASE_FILE).unlink()
    assert recovery_hints(root)["database_recovery_available"] is True

    journal = {"format_version": 1, "instance_id": read_json(root / "config/manifest.json")["instance_id"],
               "stage": "moving", "backup": str(root / BACKUP_DIRECTORY / "pending"), "files": [], "moved": [],
               "created": [], "identities": {}, "created_identities": {},
               "workspace": {"id": storage.initial_workspace_id, "name": "Local", "path": str(workspace)}}
    (root / BACKUP_DIRECTORY).mkdir(parents=True)
    (root / BACKUP_DIRECTORY / "pending").mkdir()
    write_json_atomically(root / RESET_MARKER, journal)
    assert recovery_hints(root)["database_recovery_available"] is False


def test_reset_refuses_active_storage_work(storage):
    operation = storage.operations.create("import", "blocking", {}, {"workspace_id": storage.initial_workspace_id})
    try:
        with pytest.raises(StorageError) as rejected:
            require_idle(storage)
        assert rejected.value.code == "STORAGE_BUSY"
        assert rejected.value.details["active_operations"] == [
            {"id": operation.id, "kind": "import", "phase": "queued"}]
    finally:
        storage.operations.advance(operation.id, phase="cancelled")


def test_reset_refuses_a_pending_database_restore(storage):
    root = storage.root
    workspace = workspace_of(storage)
    storage.close()
    (root / "database/.assets-recovery.json").write_text("{}", encoding="utf-8")

    with pytest.raises(StorageError) as rejected:
        reset_storage(root)

    assert rejected.value.code == "RECOVERY_REQUIRED"
    assert not (root / RESET_MARKER).exists()
    assert workspace.is_dir()


def test_rebuild_missing_workspace_directory_keeps_the_journal(storage):
    root = storage.root
    workspace = workspace_of(storage)
    storage.close()
    reset_storage(root)
    (workspace / ".staging").rmdir()

    assert committed_reset(root) is None
    with pytest.raises(StorageError) as caught:
        open_storage_resources(root, {}, coordinate=False)
    assert "Resume the interrupted rebuild" in str(caught.value)
    assert load_reset(root) is not None

    reset_storage(root)
    assert (workspace / ".staging").is_dir()
    assert committed_reset(root) is not None
    service = open_storage_resources(root, {}, coordinate=False)
    try:
        complete_pending_reset(root)
    finally:
        service.close()
    assert load_reset(root) is None


def test_layout_check_accepts_the_workspace_the_reset_created(storage, tmp_path):
    root = storage.root
    register_second_workspace(storage, tmp_path)
    storage.close()
    corrupt_settings(root)
    rebuilt = reset_storage(root)["workspace"]
    assert rebuilt["new"] is True and Path(rebuilt["path"]).parent == root / "storage-recovery"

    service = open_storage_resources(root, {}, coordinate=False)
    try:
        assert service.ensure_layout()["status"] == "ready"
    finally:
        service.close()
