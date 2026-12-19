import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import Column, Enum, Integer, String, Table, Uuid, event, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session

from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.database import schema
from astrophoto_new.database.engine import create_database_engine
from astrophoto_new.database.errors import database_failure
from astrophoto_new.database.models import StorageIdentity
from astrophoto_new.database.schema import DatabaseHealth, check_health, create_database, validate_database


def test_equipment_requires_non_reusable_row_ids(engine):
    with engine.begin() as conn:
        ddl = conn.exec_driver_sql("SELECT sql FROM sqlite_schema WHERE name='equipment'").scalar_one()
        conn.exec_driver_sql("DROP TABLE equipment")
        conn.exec_driver_sql(ddl.replace("AUTOINCREMENT", ""))
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.diagnostic.reason_code == "autoincrement_missing"


def test_created_database_reopens_with_current_schema(engine, database_path):
    expected = DatabaseHealth("wal", True)
    assert {"storage_identity", "equipment", "equipment_setups", "equipment_setup_members"} <= set(inspect(engine).get_table_names())
    assert validate_database(engine, "first") == expected
    assert check_health(create_database_engine(database_path, read_only=True), "first") == expected
    with pytest.raises(AstroPhotoError) as caught:
        create_database(database_path, "other")
    assert caught.value.code is ErrorCode.DATABASE_TARGET_EXISTS
    assert validate_database(engine, "first") == expected


def test_missing_business_table_is_rejected_without_repair(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE equipment_setup_members")
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.code is ErrorCode.DATABASE_SCHEMA_MISMATCH
    assert caught.value.diagnostic.reason_code == "table_missing"
    assert not inspect(engine).has_table("equipment_setup_members")


def test_missing_asset_index_is_rejected_without_repair(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP INDEX ix_assets_name")
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.code is ErrorCode.DATABASE_SCHEMA_MISMATCH
    assert caught.value.diagnostic.reason_code == "index_missing"
    assert not inspect(engine).has_index("assets", "ix_assets_name")


def test_missing_asset_check_constraint_is_rejected_without_repair(engine):
    with engine.begin() as connection:
        ddl = connection.exec_driver_sql("SELECT sql FROM sqlite_schema WHERE type='table' AND name='assets'").scalar_one()
        weakened = re.sub(
            r",\s*CONSTRAINT ck_assets_safe_id CHECK \(id BETWEEN 1 AND 9007199254740991\)",
            "",
            ddl,
            count=1,
            flags=re.IGNORECASE,
        )
        assert weakened != ddl
        connection.exec_driver_sql("DROP TABLE assets")
        connection.exec_driver_sql(weakened)
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.code is ErrorCode.DATABASE_SCHEMA_MISMATCH
    assert caught.value.diagnostic.reason_code == "check_constraint_missing"


@pytest.mark.parametrize(
    ("unique", "device_fk", "setup_action", "reason"),
    [
        ("", "REFERENCES equipment(id) ON DELETE RESTRICT", "CASCADE", "unique_constraint_missing"),
        (", UNIQUE (setup_id, role, position)", "", "CASCADE", "foreign_key_mismatch"),
        (", UNIQUE (setup_id, role, position)", "REFERENCES equipment(id) ON DELETE CASCADE", "CASCADE", "foreign_key_mismatch"),
        (", UNIQUE (setup_id, role, position)", "REFERENCES equipment(id) ON DELETE RESTRICT", "RESTRICT", "foreign_key_mismatch"),
    ],
)
def test_empty_membership_requires_unique_positions_and_both_delete_actions(engine, unique, device_fk, setup_action, reason):
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE equipment_setup_members")
        connection.exec_driver_sql(f"""
            CREATE TABLE equipment_setup_members (
                setup_id INTEGER NOT NULL REFERENCES equipment_setups(id) ON DELETE {setup_action},
                equipment_id INTEGER NOT NULL {device_fk},
                role TEXT NOT NULL,
                position INTEGER NOT NULL,
                PRIMARY KEY (setup_id, equipment_id){unique}
            )
        """)
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.code is ErrorCode.DATABASE_SCHEMA_MISMATCH
    assert caught.value.diagnostic.reason_code == reason


def test_database_accepts_only_one_identity_and_preserves_it_after_conflict(engine):
    with pytest.raises(IntegrityError) as caught, Session(engine) as session, session.begin():
        session.add(StorageIdentity(id=2, instance_id="other"))
    assert database_failure(caught.value, stage="insert_identity") is None
    with Session(engine) as session:
        assert session.get(StorageIdentity, 1).instance_id == "first"


@pytest.mark.parametrize("suffix", ["", "-wal", "-journal", "-shm"])
def test_create_preserves_existing_empty_file_or_orphan_sidecar(tmp_path, suffix):
    path = tmp_path / "existing.db"
    original = Path(str(path) + suffix)
    content = b"external" if suffix else b""
    original.write_bytes(content)
    with pytest.raises(AstroPhotoError) as caught:
        create_database(path, "first")
    assert caught.value.code is ErrorCode.DATABASE_TARGET_EXISTS
    assert original.read_bytes() == content
    assert path.exists() == (not suffix)


@pytest.mark.parametrize("probe", [check_health, validate_database])
def test_foreign_instance_is_rejected(engine, probe):
    with pytest.raises(AstroPhotoError) as caught:
        probe(engine, "other")
    assert caught.value.code is ErrorCode.DATABASE_IDENTITY_MISMATCH
    assert probe(engine, "first").foreign_keys


@pytest.mark.parametrize(
    "statement",
    ["DROP TABLE storage_identity", "ALTER TABLE storage_identity RENAME COLUMN instance_id TO missing"],
)
def test_schema_mismatch_is_not_repaired(engine, statement):
    with engine.begin() as connection:
        connection.exec_driver_sql(statement)
    for probe in (check_health, validate_database):
        with pytest.raises(AstroPhotoError) as caught:
            probe(engine, "first")
        assert caught.value.code is ErrorCode.DATABASE_SCHEMA_MISMATCH


@pytest.mark.parametrize(
    "definition",
    [
        "id INTEGER NOT NULL PRIMARY KEY, instance_id VARCHAR NOT NULL",
        "id INTEGER NOT NULL PRIMARY KEY CHECK (id = 1), instance_id BLOB NOT NULL",
        "id INTEGER NOT NULL PRIMARY KEY CHECK (id = 1), instance_id NOT NULL",
        "id INTEGER NOT NULL CHECK (id = 1), instance_id VARCHAR NOT NULL",
    ],
)
def test_structure_rejects_weakened_identity_constraints_or_wrong_type(engine, definition):
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE storage_identity")
        connection.exec_driver_sql(f"CREATE TABLE storage_identity ({definition})")
        connection.exec_driver_sql("INSERT INTO storage_identity VALUES (1, 'first')")
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.code is ErrorCode.DATABASE_SCHEMA_MISMATCH


def test_invalid_file_is_not_replaced(tmp_path):
    path = tmp_path / "invalid.db"
    path.write_bytes(b"not a sqlite database")
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(create_database_engine(path), "first")
    assert caught.value.code is ErrorCode.DATABASE_INVALID
    assert path.read_bytes() == b"not a sqlite database"


def test_wal_cannot_be_enabled(tmp_path, monkeypatch):
    path = tmp_path / "denied.db"
    engine = create_database_engine(path)

    @event.listens_for(engine, "connect")
    def refuse_wal(connection, record):
        def authorize(action, name, value, database, trigger):
            if action == sqlite3.SQLITE_PRAGMA and name == "journal_mode" and value == "WAL":
                return sqlite3.SQLITE_IGNORE
            return sqlite3.SQLITE_OK

        connection.set_authorizer(authorize)

    monkeypatch.setattr(schema, "create_database_engine", lambda path, *, settings: engine)
    with pytest.raises(AstroPhotoError) as caught:
        create_database(path, "first")
    assert caught.value.code is ErrorCode.DATABASE_WAL_UNAVAILABLE
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT name FROM sqlite_schema").fetchall() == []


def test_open_never_switches_an_existing_database_to_wal(database_path, engine):
    with closing(sqlite3.connect(database_path)) as connection:
        connection.execute("PRAGMA journal_mode=DELETE").fetchone()
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.code is ErrorCode.DATABASE_WAL_UNAVAILABLE
    with closing(sqlite3.connect(database_path)) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)


def test_failed_final_check_rolls_back_tables_and_identity(tmp_path, monkeypatch):
    path = tmp_path / "interrupted.db"

    def interrupt(connection, stage):
        assert connection.exec_driver_sql("SELECT instance_id FROM storage_identity").scalar_one() == "first"
        raise RuntimeError("interrupted")

    monkeypatch.setattr(schema, "_check_structure", interrupt)
    with pytest.raises(RuntimeError, match="interrupted"):
        create_database(path, "first")
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT name FROM sqlite_schema").fetchall() == []


def test_validation_reads_committed_wal(database_path):
    with closing(sqlite3.connect(database_path)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("UPDATE storage_identity SET instance_id='second'")
        writer.commit()
        assert Path(str(database_path) + "-wal").stat().st_size > 0
        reader = create_database_engine(database_path, read_only=True)
        assert validate_database(reader, "second").foreign_keys


def test_concurrent_creation_has_one_owner(tmp_path):
    path = tmp_path / "race.db"
    barrier = Barrier(2)

    def attempt(owner):
        barrier.wait(timeout=5)
        try:
            create_database(path, owner)
        except AstroPhotoError as exc:
            assert exc.code is ErrorCode.DATABASE_TARGET_EXISTS
            return None
        return owner

    with ThreadPoolExecutor(2) as pool:
        owners = list(pool.map(attempt, ["first", "second"]))
    assert owners.count(None) == 1
    winner = next(owner for owner in owners if owner is not None)
    assert validate_database(create_database_engine(path), winner).foreign_keys


@pytest.mark.parametrize("rows", [[], [(None,)], [(1,)]], ids=["empty", "null", "non_null"])
def test_missing_parent_is_a_schema_error_regardless_of_child_rows(database_path, engine, rows):
    with closing(sqlite3.connect(database_path)) as db:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute("CREATE TABLE child(owner INTEGER REFERENCES absent(id))")
        db.executemany("INSERT INTO child VALUES (?)", rows)
        db.commit()
    assert check_health(engine, "first").foreign_keys
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.code is ErrorCode.DATABASE_SCHEMA_MISMATCH
    assert caught.value.diagnostic.reason_code == "foreign_key_parent_missing"


def test_valid_additional_tables_allow_case_insensitive_parent_names(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql('CREATE TABLE "Parent Table"(id INTEGER PRIMARY KEY)')
        connection.exec_driver_sql('CREATE TABLE child(owner INTEGER REFERENCES "PARENT TABLE"(id))')
    assert validate_database(engine, "first").foreign_keys


@pytest.mark.parametrize("probe", [check_health, validate_database])
def test_invalid_utf8_identity_is_rejected_without_decoding_it(engine, probe):
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE storage_identity SET instance_id=CAST(X'70726976617465FF' AS TEXT)")
    with pytest.raises(AstroPhotoError) as caught:
        probe(engine, "first")
    assert caught.value.code is ErrorCode.DATABASE_IDENTITY_MISMATCH
    assert "private" not in str(caught.value)


def test_identity_comparison_stays_exact_even_with_nocase_column(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE storage_identity")
        connection.exec_driver_sql(
            "CREATE TABLE storage_identity(id INTEGER NOT NULL PRIMARY KEY CHECK (id = 1), instance_id VARCHAR NOT NULL COLLATE NOCASE)"
        )
        connection.exec_driver_sql("INSERT INTO storage_identity VALUES (1, 'first')")
    assert validate_database(engine, "first").foreign_keys
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "FIRST")
    assert caught.value.code is ErrorCode.DATABASE_IDENTITY_MISMATCH


def test_invalid_foreign_key_definition_reports_schema_failure(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE bad_reference(owner TEXT REFERENCES storage_identity(instance_id))")
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.code is ErrorCode.DATABASE_SCHEMA_MISMATCH
    assert caught.value.diagnostic.stage == "validate_database"
    assert caught.value.__cause__.orig.sqlite_errorcode == sqlite3.SQLITE_ERROR


def test_full_validation_detects_violated_identity_check(engine, database_path):
    with closing(sqlite3.connect(database_path)) as db:
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute("INSERT INTO storage_identity VALUES (2, 'other')")
        db.commit()
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.code is ErrorCode.DATABASE_INVALID
    assert caught.value.diagnostic.reason_code == "quick_check_failed"


def test_only_full_validation_checks_existing_foreign_key_violations(engine, database_path):
    with closing(sqlite3.connect(database_path)) as connection:
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute("CREATE TABLE dangling(owner INTEGER REFERENCES storage_identity(id))")
        connection.execute("INSERT INTO dangling VALUES (2)")
        connection.commit()
    assert check_health(engine, "first").foreign_keys
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "first")
    assert caught.value.diagnostic.reason_code == "foreign_key_violation"


@pytest.fixture
def isolated_metadata(monkeypatch):
    # Exercise the real creation path without adding test tables to application metadata.
    class IsolatedBase(DeclarativeBase):
        pass

    StorageIdentity.__table__.to_metadata(IsolatedBase.metadata)
    monkeypatch.setattr(schema, "Base", IsolatedBase)
    return IsolatedBase.metadata


def test_dialect_types_round_trip_and_late_registration_is_detected(tmp_path, isolated_metadata):
    path = tmp_path / "typed.db"
    records = Table(
        "typed_records",
        isolated_metadata,
        Column("id", Uuid(), primary_key=True),
        Column("state", Enum("pending", "done", native_enum=False), nullable=False),
    )
    create_database(path, "first")
    key = uuid4()
    engine = create_database_engine(path)
    try:
        with engine.begin() as conn:
            conn.execute(records.insert().values(id=key, state="done"))
        validate_database(engine, "first")
        with engine.connect() as conn:
            assert conn.execute(select(records)).one() == (key, "done")
        Table("late", isolated_metadata, Column("id", Integer, primary_key=True))
        with pytest.raises(AstroPhotoError) as caught:
            validate_database(engine, "first")
        assert caught.value.diagnostic.reason_code == "table_missing"
    finally:
        engine.dispose()


@pytest.mark.parametrize("actual", ["VARCHAR(21)", "TEXT", "INTEGER"])
def test_mismatched_storage_type_is_rejected(tmp_path, isolated_metadata, actual):
    path = tmp_path / "changed.db"
    create_database(path, "first")
    Table("expected", isolated_metadata, Column("id", Integer, primary_key=True), Column("value", String(17)))
    engine = create_database_engine(path)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(f"CREATE TABLE expected (id INTEGER NOT NULL PRIMARY KEY, value {actual})")
        with pytest.raises(AstroPhotoError) as caught:
            validate_database(engine, "first")
        assert caught.value.code is ErrorCode.DATABASE_SCHEMA_MISMATCH
        assert caught.value.diagnostic.reason_code == "column_mismatch"
    finally:
        engine.dispose()
