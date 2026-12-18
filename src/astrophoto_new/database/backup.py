"""Consistent SQLite snapshots in caller-owned staging directories."""

import sqlite3
from pathlib import Path
from time import monotonic

from ..core.config.database import DEFAULT_DATABASE, DatabaseSettings
from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError, FailureEvidence
from .engine import create_database_engine, create_empty_database_file, database_sidecars, enable_wal
from .errors import translate_database_errors
from .schema import validate_backup_source, validate_database


def _copy_database(source: sqlite3.Connection, destination: sqlite3.Connection, settings: DatabaseSettings) -> None:
    busy_since: float | None = None

    def progress(status: int, remaining: int, total: int) -> None:
        nonlocal busy_since
        if (status & 0xFF) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            busy_since = None
            return
        now = monotonic()
        if busy_since is None:
            busy_since = now
        if now - busy_since >= settings.backup_busy_timeout_seconds:
            raise AstroPhotoError(ErrorCode.DATABASE_BUSY, diagnostic=FailureEvidence("copy_database", "backup_busy"))

    source.backup(destination, pages=settings.backup_pages, progress=progress)


def backup_database(source: Path, destination: Path, *, instance_id: str, settings: DatabaseSettings = DEFAULT_DATABASE) -> None:
    """Build a validated snapshot. The caller owns cleanup on failure and publication on success."""
    if destination == source or (source.name and destination in database_sidecars(source)):
        raise AstroPhotoError(ErrorCode.DATABASE_TARGET_EXISTS, diagnostic=FailureEvidence("create_backup_target", "source_overlap"))
    reader = create_database_engine(source, read_only=True, settings=settings)
    writer = create_database_engine(destination, settings=settings)
    try:
        # Pin one SQLite read snapshot from the identity check through the last copied page.
        with translate_database_errors("validate_backup_source"), reader.begin() as origin:
            validate_backup_source(origin, instance_id)
            create_empty_database_file(destination, stage="create_backup_target")
            with writer.connect() as target:
                with translate_database_errors("copy_database"):
                    _copy_database(origin.connection.driver_connection, target.connection.driver_connection, settings)
                with translate_database_errors("enable_backup_wal"):
                    enable_wal(target, stage="enable_backup_wal")

        # NullPool opens the staged file afresh, independently of both copy handles.
        validate_database(writer, instance_id)
    finally:
        reader.dispose()
        writer.dispose()

    for sidecar in database_sidecars(destination):
        try:
            sidecar.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise AstroPhotoError(
                ErrorCode.DATABASE_UNAVAILABLE, diagnostic=FailureEvidence("validate_backup_snapshot", "file_inaccessible")
            ) from exc
        raise AstroPhotoError(ErrorCode.DATABASE_BUSY, diagnostic=FailureEvidence("validate_backup_snapshot", "sidecar_present"))
