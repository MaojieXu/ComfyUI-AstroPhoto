import sqlite3
from contextlib import closing
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from astrophoto_new.core.config import DatabaseSettings
from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.database import backup, backup_database
from astrophoto_new.database.engine import create_database_engine
from astrophoto_new.database.schema import validate_database


def test_snapshot_is_independent_and_can_be_moved_as_one_file(database_path, tmp_path):
    target = tmp_path / "snapshot.db"
    backup_database(database_path, target, instance_id="first")
    with closing(sqlite3.connect(database_path)) as db:
        db.execute("UPDATE storage_identity SET instance_id='second'")
        db.commit()
    moved = target.rename(tmp_path / "restored.db")
    assert not list(tmp_path.glob("snapshot.db-*"))
    assert validate_database(create_database_engine(moved), "first").journal_mode == "wal"


def test_copy_sees_committed_wal_but_not_pending_changes(database_path, tmp_path):
    target = tmp_path / "snapshot.db"
    with closing(sqlite3.connect(database_path)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("CREATE TABLE samples (id INTEGER)")
        writer.execute("INSERT INTO samples VALUES (1)")
        writer.commit()
        writer.execute("INSERT INTO samples VALUES (2)")
        assert Path(str(database_path) + "-wal").stat().st_size > 0
        backup_database(database_path, target, instance_id="first")
        writer.commit()
    with closing(sqlite3.connect(target)) as copy:
        assert copy.execute("SELECT id FROM samples").fetchall() == [(1,)]


def test_snapshot_spans_multiple_page_batches(database_path, tmp_path, monkeypatch):
    target = tmp_path / "large.db"
    with closing(sqlite3.connect(database_path)) as db:
        size = db.execute("PRAGMA page_size").fetchone()[0] * 300
        db.execute("CREATE TABLE frames(payload BLOB)")
        db.execute("INSERT INTO frames VALUES (zeroblob(?))", (size,))
        db.commit()
    remaining_pages = []

    class TrackedSource(sqlite3.Connection):
        def backup(self, target, *, pages, progress):
            def observe(status, remaining, total):
                if status in (sqlite3.SQLITE_OK, sqlite3.SQLITE_DONE):
                    remaining_pages.append(remaining)
                progress(status, remaining, total)

            return super().backup(target, pages=pages, progress=observe)

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", partial(sqlite3.connect, factory=TrackedSource))
        backup_database(database_path, target, instance_id="first")
    assert any(remaining > 0 for remaining in remaining_pages)
    assert remaining_pages[-1] == 0
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT length(payload) FROM frames").fetchone() == (size,)


def test_commit_between_validation_and_copy_does_not_change_pinned_snapshot(database_path, tmp_path, monkeypatch):
    target = tmp_path / "snapshot.db"
    original = backup._copy_database

    def write_then_copy(source, destination, settings):
        with pytest.raises(sqlite3.OperationalError) as caught:
            source.execute("UPDATE storage_identity SET instance_id='forbidden'")
        assert caught.value.sqlite_errorcode & 0xFF == sqlite3.SQLITE_READONLY
        with closing(sqlite3.connect(database_path)) as writer:
            writer.execute("UPDATE storage_identity SET instance_id='second'")
            writer.commit()
        original(source, destination, settings)

    monkeypatch.setattr(backup, "_copy_database", write_then_copy)
    backup_database(database_path, target, instance_id="first")
    assert validate_database(create_database_engine(database_path), "second").foreign_keys
    assert validate_database(create_database_engine(target), "first").foreign_keys


def test_vacuum_source_stays_unchanged_and_only_copy_switches_to_wal(database_path, tmp_path):
    compact = tmp_path / "compact.db"
    target = tmp_path / "copy.db"
    with closing(sqlite3.connect(database_path)) as db:
        db.execute("VACUUM INTO ?", (str(compact),))
    before = compact.read_bytes()
    backup_database(compact, target, instance_id="first")
    assert compact.read_bytes() == before
    with closing(sqlite3.connect(compact)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    assert validate_database(create_database_engine(target), "first").journal_mode == "wal"


@pytest.mark.parametrize(
    ("defect", "code"),
    [
        ("missing", ErrorCode.DATABASE_UNAVAILABLE),
        ("corrupt", ErrorCode.DATABASE_INVALID),
        ("foreign", ErrorCode.DATABASE_IDENTITY_MISMATCH),
        ("missing_business_table", ErrorCode.DATABASE_SCHEMA_MISMATCH),
        ("missing_parent", ErrorCode.DATABASE_SCHEMA_MISMATCH),
        ("missing_check", ErrorCode.DATABASE_SCHEMA_MISMATCH),
        ("invalid_text", ErrorCode.DATABASE_IDENTITY_MISMATCH),
    ],
)
def test_invalid_source_never_creates_target(database_path, tmp_path, defect, code):
    if defect == "missing":
        database_path.unlink()
    elif defect == "corrupt":
        database_path.write_bytes(b"not a database")
    elif defect != "foreign":
        with closing(sqlite3.connect(database_path)) as db:
            if defect == "missing_business_table":
                db.execute("DROP TABLE equipment_setup_members")
            elif defect == "missing_parent":
                db.execute("CREATE TABLE child(owner INTEGER REFERENCES absent(id))")
            elif defect == "missing_check":
                db.execute("DROP TABLE storage_identity")
                db.execute("CREATE TABLE storage_identity(id INTEGER NOT NULL PRIMARY KEY, instance_id VARCHAR NOT NULL)")
                db.execute("INSERT INTO storage_identity VALUES (1, 'first')")
            elif defect == "invalid_text":
                db.execute("UPDATE storage_identity SET instance_id=CAST(X'70726976617465FF' AS TEXT)")
            db.commit()
    before = database_path.read_bytes() if database_path.exists() else None
    target = tmp_path / "snapshot.db"
    with pytest.raises(AstroPhotoError) as caught:
        backup_database(database_path, target, instance_id="other" if defect == "foreign" else "first")
    assert caught.value.code is code
    assert "private" not in str(caught.value)
    assert not target.exists()
    assert (database_path.read_bytes() if database_path.exists() else None) == before


@pytest.mark.parametrize("suffix", ["", "-shm", "-wal", "-journal"])
def test_existing_target_or_sidecar_is_untouched(database_path, tmp_path, suffix):
    target = tmp_path / "snapshot.db"
    existing = Path(str(target) + suffix)
    existing.write_bytes(b"external")
    with pytest.raises(AstroPhotoError) as caught:
        backup_database(database_path, target, instance_id="first")
    assert caught.value.code is ErrorCode.DATABASE_TARGET_EXISTS
    assert existing.read_bytes() == b"external"
    assert target.exists() == (not suffix)


@pytest.mark.parametrize("suffix", ["", "-journal"])
def test_source_and_its_reserved_names_cannot_be_targets(database_path, suffix):
    with pytest.raises(AstroPhotoError) as caught:
        backup_database(database_path, Path(str(database_path) + suffix), instance_id="first")
    assert caught.value.code is ErrorCode.DATABASE_TARGET_EXISTS
    assert validate_database(create_database_engine(database_path), "first").foreign_keys


def test_locked_source_fails_before_copy(database_path, tmp_path):
    target = tmp_path / "snapshot.db"
    with closing(sqlite3.connect(database_path)) as lock:
        lock.execute("PRAGMA locking_mode=EXCLUSIVE")
        lock.execute("BEGIN EXCLUSIVE")
        lock.execute("SELECT * FROM storage_identity").fetchall()
        with pytest.raises(AstroPhotoError) as caught:
            backup_database(database_path, target, instance_id="first", settings=DatabaseSettings(busy_timeout_seconds=0))
    assert caught.value.code is ErrorCode.DATABASE_BUSY
    assert not target.exists()


def test_copy_limits_continuous_contention_not_elapsed_time(monkeypatch):
    clock = iter([0, 3, 10, 13, 14])
    monkeypatch.setattr(backup, "monotonic", lambda: next(clock))
    steps = []

    class Source(sqlite3.Connection):
        def backup(self, target, *, pages, progress):
            assert pages == 7
            for status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_OK, sqlite3.SQLITE_BUSY, sqlite3.SQLITE_BUSY):
                progress(status, 1, 2)
                steps.append(status)
            progress(sqlite3.SQLITE_LOCKED, 1, 2)

    with closing(Source(":memory:")) as source, closing(sqlite3.connect(":memory:")) as target, pytest.raises(AstroPhotoError) as caught:
        backup._copy_database(source, target, DatabaseSettings(backup_busy_timeout_seconds=4, backup_pages=7))
    assert caught.value.code is ErrorCode.DATABASE_BUSY
    assert len(steps) == 5


def test_disk_full_releases_handles_for_staging_cleanup(database_path, tmp_path, monkeypatch):
    def fail_copy(source, destination, settings):
        error = sqlite3.OperationalError("disk full")
        error.sqlite_errorcode = sqlite3.SQLITE_FULL
        raise error

    monkeypatch.setattr(backup, "_copy_database", fail_copy)
    with TemporaryDirectory(dir=tmp_path) as directory:
        with pytest.raises(AstroPhotoError) as caught:
            backup_database(database_path, Path(directory) / "copy.db", instance_id="first")
        assert caught.value.code is ErrorCode.INSUFFICIENT_DISK_SPACE
        assert caught.value.diagnostic.stage == "copy_database"
    assert not Path(directory).exists()
    database_path.rename(tmp_path / "released.db")


@pytest.mark.parametrize(
    ("parent_key", "code", "reason"),
    [
        ("id", ErrorCode.DATABASE_INVALID, "foreign_key_violation"),
        ("instance_id", ErrorCode.DATABASE_SCHEMA_MISMATCH, "invalid_foreign_key_definition"),
    ],
)
def test_complete_validation_rejects_invalid_foreign_keys_in_copy(database_path, tmp_path, parent_key, code, reason):
    with closing(sqlite3.connect(database_path)) as db:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute(f"CREATE TABLE invalid(owner INTEGER REFERENCES storage_identity({parent_key}))")
        db.execute("INSERT INTO invalid VALUES (2)")
        db.commit()
    target = tmp_path / "copy.db"
    with pytest.raises(AstroPhotoError) as caught:
        backup_database(database_path, target, instance_id="first")
    assert caught.value.code is code
    assert caught.value.diagnostic.reason_code == reason
    target.unlink()


def test_snapshot_rejects_sidecar_appearing_after_validation(database_path, tmp_path, monkeypatch):
    with TemporaryDirectory(dir=tmp_path) as directory:
        target = Path(directory) / "snapshot.db"
        sidecar = Path(str(target) + "-wal")

        def leave_sidecar(engine, instance_id):
            result = validate_database(engine, instance_id)
            sidecar.write_bytes(b"external")
            return result

        monkeypatch.setattr(backup, "validate_database", leave_sidecar)
        with pytest.raises(AstroPhotoError) as caught:
            backup_database(database_path, target, instance_id="first")
        assert caught.value.code is ErrorCode.DATABASE_BUSY
        assert caught.value.diagnostic.reason_code == "sidecar_present"
        assert sidecar.read_bytes() == b"external"
    assert not Path(directory).exists()
    assert validate_database(create_database_engine(database_path), "first").foreign_keys


def test_rejected_wal_setting_never_reports_snapshot_success(database_path, tmp_path, monkeypatch):
    original = backup._copy_database

    def deny_wal(source, destination, settings):
        original(source, destination, settings)

        def authorize(action, name, value, database, trigger):
            if action == sqlite3.SQLITE_PRAGMA and name == "journal_mode" and value == "WAL":
                return sqlite3.SQLITE_IGNORE
            return sqlite3.SQLITE_OK

        destination.set_authorizer(authorize)

    monkeypatch.setattr(backup, "_copy_database", deny_wal)
    target = tmp_path / "copy.db"
    with pytest.raises(AstroPhotoError) as caught:
        backup_database(database_path, target, instance_id="first")
    assert caught.value.code is ErrorCode.DATABASE_WAL_UNAVAILABLE
    assert caught.value.diagnostic.stage == "enable_backup_wal"
    target.unlink()


@pytest.mark.parametrize("status", [sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED])
def test_zero_backup_budget_refuses_first_contention(status):
    class Source(sqlite3.Connection):
        def backup(self, target, *, pages, progress):
            progress(status, 1, 2)
            pytest.fail("backup continued after the first busy result")

    with closing(Source(":memory:")) as source, closing(sqlite3.connect(":memory:")) as target, pytest.raises(AstroPhotoError) as caught:
        backup._copy_database(source, target, DatabaseSettings(backup_busy_timeout_seconds=0))
    assert caught.value.code is ErrorCode.DATABASE_BUSY
