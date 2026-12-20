"""Recovery preserves existing data and accepts only the original database."""

import sqlite3
from contextlib import closing
from threading import Event

import pytest

from astrophoto.core.config import read_json, write_json_atomically
from astrophoto.core.errors import StorageError
from astrophoto.database.manager import DatabaseManager
from astrophoto.storage.initializer import DATABASE_FILE, DATABASE_RECOVERY_GUARD
from astrophoto.storage.lifecycle import StorageLifecycle, open_storage_resources
from astrophoto.app import AstroPhotoRuntime


@pytest.fixture
def library(tmp_path):
    root = tmp_path / "library"
    storage = AstroPhotoRuntime.initialize(root, {})
    backup = tmp_path / "original.db"
    storage.db.backup(backup)
    storage.close()
    return root, backup


@pytest.fixture
def interrupted_bootstrap(tmp_path, monkeypatch):
    root = tmp_path / "interrupted"
    with monkeypatch.context() as patch:
        def interrupt(_database, _instance_id, *, creating):
            assert creating
            raise OSError("interrupted before initial database creation")

        patch.setattr(DatabaseManager, "initialize", interrupt)
        with pytest.raises(OSError, match="interrupted before initial database creation"):
            open_storage_resources(root, {})
    assert not (root / DATABASE_FILE).exists()
    assert not read_json(root / "config/manifest.json")["initialized"]
    return root


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_initial_creation_preserves_orphan_sqlite_files(interrupted_bootstrap, suffix):
    root = interrupted_bootstrap
    target = root / DATABASE_FILE
    sidecar = target.with_name(target.name + suffix)
    sidecar.write_bytes(b"user-saved data from before restart")

    with pytest.raises(StorageError) as failed:
        open_storage_resources(root, {})
    assert failed.value.code == "TARGET_NOT_EMPTY"
    assert not target.exists()
    assert sidecar.read_bytes() == b"user-saved data from before restart"


@pytest.mark.parametrize("create_sqlite_file", [False, True])
def test_initial_creation_preserves_unowned_empty_database(interrupted_bootstrap, create_sqlite_file):
    root = interrupted_bootstrap
    target = root / DATABASE_FILE
    if create_sqlite_file:
        with closing(sqlite3.connect(target)) as external:
            external.execute("PRAGMA application_id=3001")
    else:
        target.touch()
    original = target.read_bytes()

    with pytest.raises(StorageError) as failed:
        open_storage_resources(root, {})
    assert failed.value.code == "RECOVERY_REQUIRED"
    assert target.read_bytes() == original


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_incomplete_bootstrap_preserves_sidecar_next_to_published_database(tmp_path, monkeypatch, suffix):
    from astrophoto.storage.cache import CacheManager

    root = tmp_path / "pending"
    target = root / DATABASE_FILE
    with monkeypatch.context() as patch:
        def interrupt(_cache, *, creating):
            assert creating
            raise OSError("interrupted after initial database publication")

        patch.setattr(CacheManager, "initialize_node_cache", interrupt)
        with pytest.raises(OSError, match="interrupted after initial database publication"):
            open_storage_resources(root, {})

    original = target.read_bytes()
    identity = target.stat()
    manifest = read_json(root / "config/manifest.json")
    assert not manifest["initialized"]
    assert manifest["bootstrap_database"] == {"device": identity.st_dev, "inode": identity.st_ino}
    sidecar = target.with_name(target.name + suffix)
    sidecar.write_bytes(b"external sidecar after interruption")

    with pytest.raises(StorageError) as failed:
        open_storage_resources(root, {})
    assert failed.value.code == "TARGET_NOT_EMPTY"
    assert target.read_bytes() == original
    assert sidecar.read_bytes() == b"external sidecar after interruption"


def test_initialized_library_preserves_user_config_copies(library):
    root, _ = library
    copies = [root / "config" / f".{name}.20261205.tmp" for name in ("manifest.json", "settings.json")]
    for copy in copies:
        copy.write_bytes(b"manual working copy")

    storage = AstroPhotoRuntime.initialize(root, {})
    storage.close()
    assert [copy.read_bytes() for copy in copies] == [b"manual working copy"] * len(copies)


def test_restore_original_database_preserves_source_and_reopens(library):
    from astrophoto.storage.recovery import recover_database

    root, source = library
    original = source.read_bytes()
    target = root / "database/assets.db"
    target.unlink()
    recover_database(root, source)
    assert source.read_bytes() == original
    storage = AstroPhotoRuntime.initialize(root, {})
    try:
        assert storage.db.health(instance_id=storage.workspaces.instance_id)["assets"] == "ready"
    finally:
        storage.close()


def test_restore_refuses_existing_target_without_overwriting(library):
    from astrophoto.storage.recovery import recover_database

    root, source = library
    target = root / "database/assets.db"
    original = target.read_bytes()
    with pytest.raises(StorageError):
        recover_database(root, source)
    assert target.read_bytes() == original


@pytest.mark.parametrize("kind", ["invalid", "other_library"])
def test_restore_rejects_invalid_or_foreign_database_without_publishing(library, tmp_path, kind):
    from astrophoto.storage.recovery import recover_database

    root, _ = library
    target = root / "database/assets.db"
    target.unlink()
    source = tmp_path / "candidate.db"
    if kind == "invalid":
        source.write_bytes(b"not a sqlite database")
    else:
        other = AstroPhotoRuntime.initialize(tmp_path / "other", {})
        try:
            other.db.backup(source)
        finally:
            other.close()
    original = source.read_bytes()
    with pytest.raises(StorageError):
        recover_database(root, source)
    assert not target.exists()
    assert source.read_bytes() == original


@pytest.mark.parametrize("external_state", ["offline", "missing_evidence"])
def test_restore_validates_non_default_external_workspace(library, tmp_path, external_state):
    from astrophoto.storage.recovery import recover_database

    root, _ = library
    external = tmp_path / "external"
    alternate = tmp_path / "alternate"
    backup = tmp_path / "external-backup.db"
    storage = AstroPhotoRuntime.initialize(root, {})
    try:
        workspace_id = storage.workspaces.register(str(external), "External")["id"]
        assert workspace_id != storage.initial_workspace_id
        storage.db.backup(backup)
        if external_state == "missing_evidence":
            (root / "runtime" / f"workspace-{workspace_id}.json").unlink()
        else:
            external.rename(alternate)
    finally:
        storage.close()

    target = root / DATABASE_FILE
    target.unlink()
    original = backup.read_bytes()
    if external_state == "offline":
        recover_database(root, backup)
        reopened = AstroPhotoRuntime.initialize(root, {})
        try:
            location = reopened.workspaces.get(workspace_id)
            assert location.root_path == str(external)
            assert reopened.workspaces.check_status(location)["status"] == "offline"
        finally:
            reopened.close()
    else:
        with pytest.raises(StorageError) as caught:
            recover_database(root, backup)
        assert caught.value.code == "RECOVERY_REQUIRED"
        assert caught.value.details == {"workspace_id": workspace_id, "path": str(external)}
        assert not target.exists()
    assert backup.read_bytes() == original


def test_restore_rejects_conflicting_default_location_record(library):
    from astrophoto.storage.recovery import recover_database

    root, backup = library
    workspace_id = read_json(root / "config/manifest.json")["initial_workspace_id"]
    record = root / f"runtime/workspace-{workspace_id}.json"
    conflicting = read_json(record) | {"path": str(root.parent / "other-workspace")}
    write_json_atomically(record, conflicting)
    target = root / DATABASE_FILE
    target.unlink()

    with pytest.raises(StorageError) as caught:
        recover_database(root, backup)
    assert caught.value.code == "RECOVERY_REQUIRED"
    assert caught.value.details["workspace_id"] == workspace_id
    assert read_json(record) == conflicting
    assert not target.exists()


def test_restore_rejects_backup_missing_current_default_before_allowing_reselection(library, tmp_path):
    root, old_backup = library
    current_backup = tmp_path / "current.db"
    storage = AstroPhotoRuntime.initialize(root, {})
    try:
        location = storage.workspaces.register(str(tmp_path / "current-default"), "Current default")
        storage.workspaces.update(location["id"], 0, default=True)
        storage.db.backup(current_backup)
    finally:
        storage.close()
    target = root / DATABASE_FILE
    target.unlink()
    old_contents = old_backup.read_bytes()
    lifecycle = StorageLifecycle(root, lambda: AstroPhotoRuntime.initialize(root, {}))
    try:
        lifecycle.recover_database(str(old_backup))
        failed = lifecycle.wait()
        assert failed["status"] == "waiting_user"
        assert failed["error"]["code"] == "RECOVERY_REQUIRED"
        assert failed["error"]["details"]["workspace_id"] == location["id"]
        assert not target.exists()
        assert old_backup.read_bytes() == old_contents

        lifecycle.recover_database(str(current_backup))
        assert lifecycle.wait()["status"] == "ready"
        assert lifecycle.storage.workspaces.require(location["id"]) == tmp_path / "current-default"
    finally:
        lifecycle.close()


def test_restore_can_use_initial_workspace_when_settings_are_missing(library):
    from astrophoto.storage.config import load_storage_settings
    from astrophoto.storage.initializer import load_manifest
    from astrophoto.storage.recovery import recover_database

    root, source = library
    (root / DATABASE_FILE).unlink()
    (root / "config/settings.json").unlink()
    recover_database(root, source)
    storage = AstroPhotoRuntime.initialize(root, {})
    try:
        initial_id = load_manifest(root)["initial_workspace_id"]
        assert load_storage_settings(root)["workspace"]["default_workspace_id"] == initial_id
        assert storage.workspaces.require(initial_id) == root / "storage"
    finally:
        storage.close()


def test_restore_includes_committed_wal_contents(library):
    from astrophoto.storage.recovery import recover_database

    root, source = library
    target = root / "database/assets.db"
    target.unlink()
    connection = sqlite3.connect(source)
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE recovery_wal_probe (value TEXT)")
        connection.execute("INSERT INTO recovery_wal_probe VALUES ('committed')")
        connection.commit()
        recover_database(root, source)
        with closing(sqlite3.connect(target)) as restored:
            assert restored.execute("SELECT value FROM recovery_wal_probe").fetchone() == ("committed",)
    finally:
        connection.close()


def test_restore_accepts_sqlite_vacuum_snapshot_and_enables_wal_only_on_copy(library, tmp_path):
    from astrophoto.storage.recovery import recover_database

    root, source = library
    target = root / DATABASE_FILE
    compact = tmp_path / "compact.db"
    with closing(sqlite3.connect(source)) as database:
        database.execute("CREATE TABLE vacuum_probe (value TEXT)")
        database.execute("INSERT INTO vacuum_probe VALUES ('committed')")
        database.commit()
        database.execute("VACUUM INTO ?", (str(compact),))
    with closing(sqlite3.connect(compact)) as database:
        assert database.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    original = compact.read_bytes()

    target.unlink()
    recover_database(root, compact)
    storage = AstroPhotoRuntime.initialize(root, {})
    try:
        with storage.db.engine.connect() as database:
            assert database.exec_driver_sql("PRAGMA journal_mode").scalar_one() == "wal"
            assert database.exec_driver_sql("SELECT value FROM vacuum_probe").scalar_one() == "committed"
    finally:
        storage.close()
    assert compact.read_bytes() == original
    assert not list(tmp_path.glob("compact.db-*"))


def test_restore_before_first_open_does_not_claim_empty_root(tmp_path, library):
    root = tmp_path / "empty"
    root.mkdir()
    _, source = library
    lifecycle = StorageLifecycle(root, lambda: open_storage_resources(root, {}))
    try:
        lifecycle.recover_database(str(source))
        failed = lifecycle.wait()
        assert failed["status"] == "waiting_user"
        assert failed["error"]["code"] == "RECOVERY_REQUIRED"
        assert list(root.iterdir()) == []
        lifecycle.open()
        assert lifecycle.wait()["status"] == "ready"
        assert (root / DATABASE_FILE).is_file()
    finally:
        lifecycle.close()


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
@pytest.mark.parametrize("when", ["before", "after"])
def test_restore_detects_sidecar_race_and_preserves_external_files(library, monkeypatch, suffix, when):
    from astrophoto.storage import recovery

    root, source = library
    target = root / DATABASE_FILE
    guard = root / DATABASE_RECOVERY_GUARD
    sidecar = target.with_name(target.name + suffix)
    target.unlink()
    original = source.read_bytes()
    publish, rename = recovery._publish_snapshot, recovery.rename_noreplace

    if when == "before":
        def appear_before_publish(*args):
            sidecar.write_bytes(b"external sidecar")
            publish(*args)

        monkeypatch.setattr(recovery, "_publish_snapshot", appear_before_publish)
    else:
        def appear_after_publish(staging, destination):
            rename(staging, destination)
            sidecar.write_bytes(b"external sidecar")

        monkeypatch.setattr(recovery, "rename_noreplace", appear_after_publish)

    with pytest.raises(StorageError) as failed:
        recovery.recover_database(root, source)
    assert failed.value.code == "TARGET_NOT_EMPTY"
    assert sidecar.read_bytes() == b"external sidecar"
    assert source.read_bytes() == original
    assert not list(target.parent.glob(".assets-backup-*"))
    if when == "before":
        assert not target.exists()
        assert not guard.exists()
    else:
        identity = target.stat()
        marker = read_json(guard)
        assert (marker["device"], marker["inode"]) == (identity.st_dev, identity.st_ino)
        snapshot = target.read_bytes()
        with pytest.raises(StorageError) as blocked:
            AstroPhotoRuntime.initialize(root, {})
        assert blocked.value.code == "RECOVERY_REQUIRED"
        assert blocked.value.details["path"] == str(guard)
        assert sidecar.read_bytes() == b"external sidecar"
        assert target.read_bytes() == snapshot


@pytest.mark.parametrize("stage", ["health", "backup"])
def test_recovery_keeps_locked_sqlite_source_for_automatic_retry(library, monkeypatch, stage):
    root, source = library
    (root / DATABASE_FILE).unlink()
    ready = Event()
    lifecycle = StorageLifecycle(root, lambda: AstroPhotoRuntime.initialize(root, {}), on_ready=lambda _: ready.set())
    lifecycle.RETRY_SECONDS = 0.5

    from functools import partial
    from itertools import count

    from astrophoto.database import manager

    class ShortWaitConnection(sqlite3.Connection):
        def execute(self, sql, *args, **kwargs):
            # Apply the test timeout before the next PRAGMA can block on the exclusive lock.
            if sql.startswith("PRAGMA busy_timeout="):
                sql = "PRAGMA busy_timeout=25"
            return super().execute(sql, *args, **kwargs)

    def lock_database(lock):
        lock.execute("PRAGMA locking_mode=EXCLUSIVE")
        lock.execute("BEGIN EXCLUSIVE")
        lock.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()

    try:
        with closing(sqlite3.connect(source, check_same_thread=False)) as lock, monkeypatch.context() as patch:
            # Keep the real connection and lock, but bound both driver and backup waiting.
            def quick_connect(*args, **kwargs):
                kwargs["timeout"] = 0.025
                return connect(*args, **kwargs)

            connect = partial(sqlite3.connect, factory=ShortWaitConnection)
            patch.setattr(sqlite3, "connect", quick_connect)
            if stage == "health":
                lock_database(lock)
            else:
                patch.setattr(manager, "monotonic", count(step=3).__next__)
                original = DatabaseManager.backup_snapshot

                def lock_before_backup(database, target):
                    lock_database(lock)
                    return original(database, target)

                patch.setattr(DatabaseManager, "backup_snapshot", lock_before_backup)
            lifecycle.recover_database(str(source))
            failed = lifecycle.wait()
            assert failed["status"] == "waiting_retry"
            assert failed["error"]["code"] == "STORAGE_BUSY"
            assert not (root / DATABASE_FILE).exists()
        assert ready.wait(10)
        assert lifecycle.wait()["status"] == "ready"
        assert (root / DATABASE_FILE).is_file()
    finally:
        lifecycle.close()


def test_restore_detects_sidecar_added_during_final_directory_scan(library, monkeypatch):
    from astrophoto.storage import recovery

    root, source = library
    target = root / DATABASE_FILE
    guard = root / DATABASE_RECOVERY_GUARD
    sidecar = target.with_name(target.name + "-wal")
    target.unlink()
    original = recovery.os.listdir

    def add_sidecar_during_scan(path):
        entries = original(path)
        if path == target.parent and target.is_file() and guard.is_file() and not sidecar.exists():
            assert sidecar.name not in entries
            sidecar.write_bytes(b"external sidecar")
        return entries

    monkeypatch.setattr(recovery.os, "listdir", add_sidecar_during_scan)
    with pytest.raises(StorageError) as blocked:
        recovery.recover_database(root, source)
    assert blocked.value.code == "RECOVERY_REQUIRED"
    assert blocked.value.details["path"] == str(guard)
    assert target.exists()
    assert guard.exists()
    assert sidecar.read_bytes() == b"external sidecar"


@pytest.mark.parametrize("when", ["before", "after"])
def test_interrupted_snapshot_publication_requires_offline_inspection(library, monkeypatch, when):
    from astrophoto.storage import recovery

    root, source = library
    target = root / DATABASE_FILE
    guard = root / DATABASE_RECOVERY_GUARD
    target.unlink()

    class PublicationInterrupted(BaseException):
        pass

    def interrupt(*_args):
        assert target.is_file() == (when == "after")
        assert guard.is_file()
        raise PublicationInterrupted

    monkeypatch.setattr(recovery, "rename_noreplace" if when == "before" else "sync_directory", interrupt)
    with pytest.raises(PublicationInterrupted):
        recovery.recover_database(root, source)

    snapshot = target.read_bytes() if when == "after" else None
    if when == "after":
        assert read_json(guard)["inode"] == target.stat().st_ino
    with pytest.raises(StorageError) as blocked:
        AstroPhotoRuntime.initialize(root, {})
    assert blocked.value.code == "RECOVERY_REQUIRED"
    assert blocked.value.details["path"] == str(guard)
    if when == "after":
        assert target.read_bytes() == snapshot
    else:
        assert not target.exists()


def test_creation_notice_survives_reopen_and_acknowledges_only_selected_ids(library):
    from astrophoto.storage.notices import acknowledge_notices, list_notices, record_notice

    root, _ = library
    lifecycle = StorageLifecycle(root, lambda: AstroPhotoRuntime.initialize(root, {}))
    lifecycle.open()
    assert lifecycle.wait()["status"] == "ready"
    lifecycle.close()
    before = list_notices(root)
    created = next(notice for notice in before if notice["type"] == "storage_created")
    storage = AstroPhotoRuntime.initialize(root, {})
    storage.close()
    assert created in list_notices(root)
    record_notice(root, "settings_restored", {"path": str(root)}, event_id="new-event")
    acknowledge_notices(root, [created["id"]])
    acknowledge_notices(root, [created["id"]])
    assert [notice["id"] for notice in list_notices(root)] == ["new-event"]
