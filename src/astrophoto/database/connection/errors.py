"""Translate known PostgreSQL failures without exposing statements or parameters."""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from sqlalchemy.exc import DBAPIError

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, OperationFailureEvidence

DATABASE_FAILURE_CODES_BY_SQLSTATE = {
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


def map_database_failure(database_driver_error: Exception, *, operation_stage_name: str) -> AstroPhotoError | None:
    """Map recognized driver failures without copying SQL into diagnostics.

    Args:
        database_driver_error: Raw driver exception or SQLAlchemy wrapper.
        operation_stage_name: Application stage that observed the failure.

    Returns:
        A sanitized failure or None when the domain owns the constraint.
    """
    original_driver_error = database_driver_error.orig if isinstance(database_driver_error, DBAPIError) else database_driver_error
    if not isinstance(original_driver_error, psycopg.Error):
        return None
    driver_sql_state = original_driver_error.sqlstate
    application_error_code = DATABASE_FAILURE_CODES_BY_SQLSTATE.get(driver_sql_state)
    if application_error_code is None and (
        isinstance(original_driver_error, psycopg.OperationalError) or (driver_sql_state or "")[:2] in {"08", "28", "53", "57", "3D"}
    ):
        application_error_code = ApplicationErrorCode.DATABASE_UNAVAILABLE
    if application_error_code is None:
        return None
    return AstroPhotoError(
        application_error_code,
        failure_diagnostic_evidence=OperationFailureEvidence(
            operation_stage_name, "postgres_error", {"sqlstate": driver_sql_state or "unknown"}
        ),
    )


@contextmanager
def translate_database_errors(operation_stage_name: str) -> Iterator[None]:
    """Translate recognized failures and propagate domain constraints unchanged.

    Args:
        operation_stage_name: Database operation used for diagnostics.

    Yields:
        Control to the code that owns the database operation.
    """
    try:
        yield
    except (psycopg.Error, DBAPIError) as database_driver_error:
        mapped_database_error = map_database_failure(database_driver_error, operation_stage_name=operation_stage_name)
        if mapped_database_error is None:
            raise
        raise mapped_database_error from database_driver_error
