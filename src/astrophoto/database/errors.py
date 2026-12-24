"""Translate known PostgreSQL failures without exposing statements or parameters."""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from sqlalchemy.exc import DBAPIError

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.exceptions import AstroPhotoError, OperationFailureEvidence

_FAILURES = {
    "55P03": ApplicationErrorCode.DATABASE_BUSY,
    "40P01": ApplicationErrorCode.DATABASE_BUSY,
    "40001": ApplicationErrorCode.DATABASE_BUSY,
    "53100": ApplicationErrorCode.INSUFFICIENT_DISK_SPACE,
    "25006": ApplicationErrorCode.DATABASE_READ_ONLY,
    "58030": ApplicationErrorCode.DATABASE_IO_ERROR,
    "XX001": ApplicationErrorCode.DATABASE_INVALID,
    "XX002": ApplicationErrorCode.DATABASE_INVALID,
    "42P01": ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH,
    "42703": ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH,
}


def database_failure(exc: Exception, *, stage: str) -> AstroPhotoError | None:
    """Return a mapped failure to raise from exc. Leave constraints to the owning domain."""
    original = exc.orig if isinstance(exc, DBAPIError) else exc
    if not isinstance(original, psycopg.Error):
        return None
    state = original.sqlstate
    code = _FAILURES.get(state)
    if code is None and (isinstance(original, psycopg.OperationalError) or (state or "")[:2] in {"08", "28", "53", "57", "3D"}):
        code = ApplicationErrorCode.DATABASE_UNAVAILABLE
    if code is None:
        return None
    return AstroPhotoError(code, diagnostic=OperationFailureEvidence(stage, "postgres_error", {"sqlstate": state or "unknown"}))


@contextmanager
def translate_database_errors(stage: str) -> Iterator[None]:
    """Preserve the original exception for unmapped failures and domain constraints."""
    try:
        yield
    except (psycopg.Error, DBAPIError) as exc:
        failure = database_failure(exc, stage=stage)
        if failure is None:
            raise
        raise failure from exc
