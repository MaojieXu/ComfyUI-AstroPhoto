"""Create a new staged database or inspect an existing one without repairing it."""

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import CheckConstraint, Connection, Engine, Inspector, Table, UniqueConstraint, inspect, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.types import NullType

from ..core.config.database import DEFAULT_DATABASE, JOURNAL_MODE, DatabaseSettings
from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError, FailureEvidence
from .engine import create_database_engine, create_empty_database_file, enable_wal
from .errors import translate_database_errors
from .models import Base, StorageIdentity


@dataclass(frozen=True, slots=True)
class DatabaseHealth:
    journal_mode: str
    foreign_keys: bool


def _normalized_sql(value: str) -> str:
    normalized = re.sub(r"\s+", "", value).replace('"', "").replace("`", "").lower()
    while normalized.startswith("(") and normalized.endswith(")"):
        depth = 0
        wraps_expression = True
        for index, character in enumerate(normalized):
            if character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth == 0 and index != len(normalized) - 1:
                    wraps_expression = False
                    break
        if not wraps_expression:
            break
        normalized = normalized[1:-1]
    return normalized


def _check_constraints(inspector: Inspector, table: Table, stage: str, dialect) -> None:
    unique = {tuple(c.columns.keys()) for c in table.constraints if isinstance(c, UniqueConstraint)}
    if unique and not unique.issubset(tuple(c["column_names"]) for c in inspector.get_unique_constraints(table.name)):
        raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=FailureEvidence(stage, "unique_constraint_missing"))

    # Empty member tables pass foreign_key_check even if a delete action is wrong.
    expected = {
        (tuple(fk.column_keys), fk.referred_table.name, tuple(e.column.name for e in fk.elements), fk.ondelete or "NO ACTION")
        for fk in table.foreign_key_constraints
    }
    actual = {
        (tuple(fk["constrained_columns"]), fk["referred_table"], tuple(fk["referred_columns"]), fk["options"].get("ondelete", "NO ACTION"))
        for fk in inspector.get_foreign_keys(table.name)
    }
    if actual != expected:
        raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=FailureEvidence(stage, "foreign_key_mismatch"))

    expected_checks = {
        _normalized_sql(str(check.sqltext.compile(dialect=dialect, compile_kwargs={"literal_binds": True})))
        for check in table.constraints
        if isinstance(check, CheckConstraint)
    }
    actual_checks = {_normalized_sql(check["sqltext"]) for check in inspector.get_check_constraints(table.name)}
    if not expected_checks.issubset(actual_checks):
        raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=FailureEvidence(stage, "check_constraint_missing"))

    # A partial unique index enforces one root per project, not one folder per project.
    expected_indexes = {
        (tuple(index.columns.keys()), bool(index.unique), _normalized_sql(str(index.dialect_options["sqlite"]["where"])))
        for index in table.indexes
    }
    actual_indexes = {
        (tuple(index["column_names"]), bool(index["unique"]), _normalized_sql(str(index.get("dialect_options", {}).get("sqlite_where"))))
        for index in inspector.get_indexes(table.name)
    }
    if not expected_indexes.issubset(actual_indexes):
        raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=FailureEvidence(stage, "index_missing"))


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
        if table.dialect_options["sqlite"]["autoincrement"]:
            ddl = connection.exec_driver_sql("SELECT sql FROM main.sqlite_schema WHERE type='table' AND name=?", (table.name,)).scalar_one()
            if not re.search(r"\bAUTOINCREMENT\b", ddl, re.IGNORECASE):
                raise AstroPhotoError(ErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=FailureEvidence(stage, "autoincrement_missing"))
        _check_constraints(inspector, table, stage, connection.dialect)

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
    _check_structure(connection, "validate_backup_source")
    verify_identity(connection, instance_id, stage="validate_backup_source")


def _inspect_database(connection: Connection, instance_id: str, *, stage: str, full: bool) -> DatabaseHealth:
    if full:
        _check_structure(connection, stage)
    verify_identity(connection, instance_id, stage=stage)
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
    return DatabaseHealth(mode, foreign_keys)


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
