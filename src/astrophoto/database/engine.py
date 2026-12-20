"""Windows SQLite connections and exclusive file creation for staging."""

import errno
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

from sqlalchemy import Connection, Engine, create_engine, event
from sqlalchemy.pool import NullPool

from ..core.config.database import DEFAULT_DATABASE, FOREIGN_KEYS, JOURNAL_MODE, SYNCHRONOUS, DatabaseSettings
from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError, FailureEvidence
from ..core.paths import ensure_no_links, validate_path
from .errors import translate_database_errors

_SIDECARS = ("-wal", "-shm", "-journal")


def database_sidecars(path: Path) -> tuple[Path, ...]:
    return tuple(path.with_name(path.name + suffix) for suffix in _SIDECARS)


def _check_files(path: Path, *, creating: bool, stage: str) -> None:
    try:
        path = validate_path(path)
        ensure_no_links(path.parent)
        for candidate in (path, *database_sidecars(path)):
            try:
                info = candidate.lstat()
            except FileNotFoundError:
                # SQLite can remove sidecars when the last connection closes.
                if creating or candidate != path:
                    continue
                raise
            # Use the same leaf metadata for link safety and target eligibility.
            reparse = info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
            if candidate == path and (stat.S_ISLNK(info.st_mode) or reparse):
                raise AstroPhotoError(ErrorCode.DATABASE_UNAVAILABLE, diagnostic=FailureEvidence(stage, "unsafe_path"))
            if creating:
                raise AstroPhotoError(ErrorCode.DATABASE_TARGET_EXISTS, diagnostic=FailureEvidence(stage, "target_exists"))
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or reparse:
                reason = "unsafe_sidecar" if candidate != path else "unsafe_database"
                raise AstroPhotoError(ErrorCode.DATABASE_UNAVAILABLE, diagnostic=FailureEvidence(stage, reason))
    except ValueError as exc:
        raise AstroPhotoError(ErrorCode.DATABASE_UNAVAILABLE, diagnostic=FailureEvidence(stage, "unsafe_path")) from exc
    except OSError as exc:
        reason = "file_missing" if isinstance(exc, FileNotFoundError) else "file_inaccessible"
        raise AstroPhotoError(ErrorCode.DATABASE_UNAVAILABLE, diagnostic=FailureEvidence(stage, reason)) from exc


def create_empty_database_file(path: Path, *, stage: str) -> None:
    """Reserve an unused target without taking over an existing file or orphan journal."""
    _check_files(path, creating=True, stage=stage)
    try:
        with path.open("xb"):
            pass
    except FileExistsError as exc:
        raise AstroPhotoError(ErrorCode.DATABASE_TARGET_EXISTS, diagnostic=FailureEvidence(stage, "target_exists")) from exc
    except OSError as exc:
        code = ErrorCode.INSUFFICIENT_DISK_SPACE if exc.errno == errno.ENOSPC else ErrorCode.DATABASE_UNAVAILABLE
        raise AstroPhotoError(code, diagnostic=FailureEvidence(stage, "create_file_failed")) from exc


def enable_wal(connection: Connection, *, stage: str) -> None:
    """Change journal mode before SQLAlchemy's first BEGIN on a staged file."""
    with closing(connection.connection.driver_connection.cursor()) as cursor:
        if cursor.execute(f"PRAGMA journal_mode={JOURNAL_MODE}").fetchone() != (JOURNAL_MODE.lower(),):
            raise AstroPhotoError(ErrorCode.DATABASE_WAL_UNAVAILABLE, diagnostic=FailureEvidence(stage, "wal_unavailable"))


def _connect(path: Path, *, read_only: bool, settings: DatabaseSettings) -> sqlite3.Connection:
    _check_files(path, creating=False, stage="open_database")
    mode = "ro" if read_only else "rw"
    with translate_database_errors("open_database"):
        connection = sqlite3.connect(
            f"{path.as_uri()}?mode={mode}",
            uri=True,
            timeout=settings.busy_timeout_seconds,
            autocommit=sqlite3.LEGACY_TRANSACTION_CONTROL,
            isolation_level=None,
        )
        try:
            # UDFs belong to each physical connection, including NullPool readers.
            connection.create_function("astrophoto_casefold", 1, str.casefold, deterministic=True)
            connection.execute(f"PRAGMA foreign_keys={FOREIGN_KEYS}")
            if not read_only:
                connection.execute(f"PRAGMA synchronous={SYNCHRONOUS}")
        except BaseException:
            connection.close()
            raise
        return connection


def _begin(connection: Connection) -> None:
    # SQLAlchemy owns BEGIN, including for SELECT and transactional DDL.
    immediate = connection.get_execution_options().get("sqlite_immediate", False)
    connection.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")


def create_database_engine(path: Path, *, read_only: bool = False, settings: DatabaseSettings = DEFAULT_DATABASE) -> Engine:
    """Create a lazy engine. Recheck file safety on each physical connection."""
    engine = create_engine(
        "sqlite://", creator=lambda: _connect(path, read_only=read_only, settings=settings), poolclass=NullPool, hide_parameters=True
    )
    event.listen(engine, "begin", _begin)
    return engine
