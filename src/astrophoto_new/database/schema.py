"""Create a new staged database or inspect an existing one without repairing it."""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Connection, Engine, inspect, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.types import NullType

from ..core.config.database import DEFAULT_DATABASE, JOURNAL_MODE, DatabaseSettings
from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError, FailureEvidence
from .engine import create_database_engine, create_empty_database_file, enable_wal
from .errors import translate_database_errors
from .models import Base, StorageIdentity

SCHEMA_REVISION = 1


@dataclass(frozen=True, slots=True)
class DatabaseHealth:
    revision: int
    journal_mode: str
    foreign_keys: bool


def _check_structure(connection: Connection, stage: str) -> None:
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    # SQLite reflects storage types (e.g. CHAR for Uuid), not the ORM's Python types.
    dialect = connection.dialect
    for table in Base.metadata.sorted_tables:
        if table.name not in tables:
            raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=FailureEvidence(stage, "table_missing"))
        columns = {column["name"]: column for column in inspector.get_columns(table.name)}
        for expected in table.columns:
            actual = columns.get(expected.name)
            if (
                actual is None
                or actual["nullable"] != expected.nullable
                or isinstance(actual["type"], NullType)
                or actual["type"].compile(dialect=dialect) != expected.type.compile(dialect=dialect)
            ):
                raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=FailureEvidence(stage, "column_mismatch"))
        if inspector.get_pk_constraint(table.name)["constrained_columns"] != table.primary_key.columns.keys():
            raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=FailureEvidence(stage, "primary_key_mismatch"))

    checks = inspector.get_check_constraints(StorageIdentity.__tablename__)
    if not any("".join(check["sqltext"].lower().split()) == "id=1" for check in checks):
        raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=FailureEvidence(stage, "identity_constraint_missing"))

    # foreign_key_check cannot report an absent parent when no row references it.
    missing_parent = connection.exec_driver_sql(
        """
        SELECT 1
        FROM main.sqlite_schema AS child
        JOIN pragma_foreign_key_list(child.name, 'main') AS fk
        WHERE child.type = 'table' AND NOT EXISTS (
            SELECT 1 FROM main.sqlite_schema AS parent
            WHERE parent.type = 'table' AND parent.name = fk."table" COLLATE NOCASE
        )
        LIMIT 1
        """
    ).first()
    if missing_parent is not None:
        raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=FailureEvidence(stage, "foreign_key_parent_missing"))


def _check_identity_and_revision(connection: Connection, instance_id: str, *, stage: str, full: bool) -> int:
    revision = connection.exec_driver_sql("PRAGMA user_version").scalar_one()
    if revision != SCHEMA_REVISION:
        evidence = FailureEvidence(stage, "revision_mismatch", {"expected": SCHEMA_REVISION, "actual": revision})
        raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=evidence)
    if full:
        _check_structure(connection, stage)
    verify_identity(connection, instance_id, stage=stage)
    return revision


def verify_identity(connection: Connection, instance_id: str, *, stage: str) -> None:
    """Check the file backing this transaction, including after a NullPool reconnect."""
    try:
        # Compare in SQLite so a malformed TEXT value never enters a driver decoding error.
        match = connection.scalar(
            select(StorageIdentity.id).where(StorageIdentity.id == 1, StorageIdentity.instance_id.collate("BINARY") == instance_id)
        )
    except OperationalError as exc:
        # Diagnose a missing identity table/column only on failure of the cheap probe.
        if getattr(exc.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_ERROR:
            _check_structure(connection, stage)
        raise
    if match is None:
        raise AstroPhotoError(ErrorCode.DATABASE_IDENTITY_MISMATCH, diagnostic=FailureEvidence(stage, "identity_mismatch"))


def validate_backup_source(connection: Connection, instance_id: str) -> None:
    """Check ownership and structure in the read snapshot used for copying. Non-WAL sources are valid."""
    _check_identity_and_revision(connection, instance_id, stage="validate_backup_source", full=True)


def _inspect_database(connection: Connection, instance_id: str, *, stage: str, full: bool) -> DatabaseHealth:
    revision = _check_identity_and_revision(connection, instance_id, stage=stage, full=full)
    mode = connection.exec_driver_sql("PRAGMA journal_mode").scalar_one()
    if mode != JOURNAL_MODE.lower():
        raise AstroPhotoError(ErrorCode.DATABASE_WAL_UNAVAILABLE, diagnostic=FailureEvidence(stage, "wal_unavailable"))
    foreign_keys = bool(connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one())
    if not foreign_keys:
        raise AstroPhotoError(ErrorCode.DATABASE_UNAVAILABLE, diagnostic=FailureEvidence(stage, "foreign_keys_disabled"))
    if full:
        if connection.exec_driver_sql("PRAGMA quick_check").scalars().all() != ["ok"]:
            raise AstroPhotoError(ErrorCode.DATABASE_INVALID, diagnostic=FailureEvidence(stage, "quick_check_failed"))
        try:
            violation = connection.exec_driver_sql("PRAGMA foreign_key_check").first()
        except OperationalError as exc:
            # A malformed foreign key can abort the PRAGMA before it returns any rows.
            if getattr(exc.orig, "sqlite_errorcode", None) != sqlite3.SQLITE_ERROR:
                raise
            evidence = FailureEvidence(stage, "invalid_foreign_key_definition")
            raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=evidence) from exc
        if violation is not None:
            raise AstroPhotoError(ErrorCode.DATABASE_INVALID, diagnostic=FailureEvidence(stage, "foreign_key_violation"))
    return DatabaseHealth(revision, mode, foreign_keys)


def create_database(path: Path, instance_id: str, *, settings: DatabaseSettings = DEFAULT_DATABASE) -> None:
    """Create only in caller-owned staging. The caller owns cleanup and publication."""
    stage = "create_database"
    create_empty_database_file(path, stage=stage)

    engine = create_database_engine(path, settings=settings)
    try:
        with translate_database_errors(stage), engine.connect() as connection:
            enable_wal(connection, stage=stage)
            connection.execution_options(sqlite_immediate=True)
            with connection.begin():
                Base.metadata.create_all(connection)
                connection.execute(StorageIdentity.__table__.insert(), {"instance_id": instance_id})
                connection.exec_driver_sql(f"PRAGMA user_version={SCHEMA_REVISION}")
                _inspect_database(connection, instance_id, stage=stage, full=True)
    finally:
        engine.dispose()


def validate_database(engine: Engine, instance_id: str) -> DatabaseHealth:
    """Validate the active schema and data on startup, without changing journal mode."""
    with translate_database_errors("validate_database"), engine.begin() as connection:
        return _inspect_database(connection, instance_id, stage="validate_database", full=True)


def check_health(engine: Engine, instance_id: str) -> DatabaseHealth:
    """Probe runtime readiness without scanning all tables."""
    with translate_database_errors("check_health"), engine.begin() as connection:
        return _inspect_database(connection, instance_id, stage="check_health", full=False)
