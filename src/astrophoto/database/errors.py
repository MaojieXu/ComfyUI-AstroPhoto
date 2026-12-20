"""Translate known SQLite failures without exposing statements or parameters."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.exc import DBAPIError

from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError, FailureEvidence

_FAILURES = {
    sqlite3.SQLITE_BUSY: ErrorCode.DATABASE_BUSY,
    sqlite3.SQLITE_LOCKED: ErrorCode.DATABASE_BUSY,
    sqlite3.SQLITE_FULL: ErrorCode.INSUFFICIENT_DISK_SPACE,
    sqlite3.SQLITE_READONLY: ErrorCode.DATABASE_READ_ONLY,
    sqlite3.SQLITE_CANTOPEN: ErrorCode.DATABASE_UNAVAILABLE,
    sqlite3.SQLITE_PERM: ErrorCode.DATABASE_UNAVAILABLE,
    sqlite3.SQLITE_IOERR: ErrorCode.DATABASE_IO_ERROR,
    sqlite3.SQLITE_CORRUPT: ErrorCode.DATABASE_INVALID,
    sqlite3.SQLITE_NOTADB: ErrorCode.DATABASE_INVALID,
}


def database_failure(exc: Exception, *, stage: str) -> AstroPhotoError | None:
    """Return a mapped failure to raise from exc. Leave constraints to the owning domain."""
    original = exc.orig if isinstance(exc, DBAPIError) else exc
    if not isinstance(original, sqlite3.Error):
        return None
    result = getattr(original, "sqlite_errorcode", None)
    if result is None:
        return None
    # The low byte identifies the primary failure. Keep the extended code for diagnosis.
    code = _FAILURES.get(result & 0xFF)
    if code is None:
        return None
    return AstroPhotoError(code, diagnostic=FailureEvidence(stage, "sqlite_error", {"sqlite_errorcode": result}))


@contextmanager
def translate_database_errors(stage: str) -> Iterator[None]:
    """Preserve the original exception for unmapped failures and domain constraints."""
    try:
        yield
    except (sqlite3.Error, DBAPIError) as exc:
        failure = database_failure(exc, stage=stage)
        if failure is None:
            raise
        raise failure from exc
