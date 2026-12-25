"""Database failure classification with actual psycopg exception types."""

import psycopg
import pytest
from sqlalchemy.exc import DBAPIError

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.connection.errors import translate_database_errors


@pytest.mark.parametrize(
    ("postgres_error_type", "expected_application_code", "expected_sqlstate_code"),
    [
        (psycopg.errors.LockNotAvailable, ApplicationErrorCode.DATABASE_BUSY, "55P03"),
        (psycopg.errors.DeadlockDetected, ApplicationErrorCode.DATABASE_BUSY, "40P01"),
        (psycopg.errors.SerializationFailure, ApplicationErrorCode.DATABASE_BUSY, "40001"),
        (psycopg.errors.DiskFull, ApplicationErrorCode.INSUFFICIENT_DISK_SPACE, "53100"),
        (psycopg.errors.ReadOnlySqlTransaction, ApplicationErrorCode.DATABASE_READ_ONLY, "25006"),
        (psycopg.errors.IoError, ApplicationErrorCode.DATABASE_IO_ERROR, "58030"),
        (psycopg.errors.DataCorrupted, ApplicationErrorCode.DATABASE_INVALID, "XX001"),
        (psycopg.errors.IndexCorrupted, ApplicationErrorCode.DATABASE_INVALID, "XX002"),
        (psycopg.errors.UndefinedTable, ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH, "42P01"),
        (psycopg.errors.UndefinedColumn, ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH, "42703"),
        (psycopg.errors.ConnectionFailure, ApplicationErrorCode.DATABASE_UNAVAILABLE, "08006"),
        (psycopg.errors.InvalidPassword, ApplicationErrorCode.DATABASE_UNAVAILABLE, "28P01"),
        (psycopg.errors.TooManyConnections, ApplicationErrorCode.DATABASE_UNAVAILABLE, "53300"),
        (psycopg.errors.AdminShutdown, ApplicationErrorCode.DATABASE_UNAVAILABLE, "57P01"),
        (psycopg.errors.InvalidCatalogName, ApplicationErrorCode.DATABASE_UNAVAILABLE, "3D000"),
        (psycopg.OperationalError, ApplicationErrorCode.DATABASE_UNAVAILABLE, "unknown"),
    ],
)
def test_recognized_postgres_failures_map_to_application_error_codes(
    postgres_error_type,
    expected_application_code,
    expected_sqlstate_code,
):
    with pytest.raises(AstroPhotoError) as mapped_database_failure, translate_database_errors("read_database"):
        raise postgres_error_type("private")
    assert mapped_database_failure.value.application_error_code == expected_application_code
    mapped_failure_evidence = mapped_database_failure.value.failure_diagnostic_evidence
    assert mapped_failure_evidence.failure_observation_stage == "read_database"
    assert mapped_failure_evidence.failure_reason_code == "postgres_error"
    assert mapped_failure_evidence.observed_failure_facts == {"sqlstate": expected_sqlstate_code}
    assert "private" not in repr(mapped_failure_evidence)


@pytest.mark.parametrize(
    ("postgres_error_type", "expected_application_code"),
    [
        (psycopg.errors.LockNotAvailable, ApplicationErrorCode.DATABASE_BUSY),
        (psycopg.errors.UndefinedTable, ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH),
    ],
)
def test_sqlalchemy_wrapped_postgres_errors_keep_sqlstate_mapping(
    postgres_error_type,
    expected_application_code,
):
    originating_database_error = postgres_error_type("private")
    wrapped_database_error = DBAPIError(
        "SELECT private",
        None,
        originating_database_error,
        hide_parameters=True,
    )
    with pytest.raises(AstroPhotoError) as mapped_database_failure, translate_database_errors("read_database"):
        raise wrapped_database_error
    assert mapped_database_failure.value.application_error_code == expected_application_code
    mapped_failure_evidence = mapped_database_failure.value.failure_diagnostic_evidence
    assert mapped_failure_evidence.failure_observation_stage == "read_database"
    assert mapped_failure_evidence.failure_reason_code == "postgres_error"
    assert "private" not in repr(mapped_database_failure.value)
    assert "private" not in repr(mapped_failure_evidence)


@pytest.mark.parametrize(
    "unmapped_error_type",
    [
        psycopg.errors.UniqueViolation,
        psycopg.errors.InsufficientPrivilege,
        psycopg.errors.SyntaxError,
    ],
)
def test_unmapped_postgres_errors_propagate_to_callers(unmapped_error_type):
    with pytest.raises(unmapped_error_type), translate_database_errors("execute_write"):
        raise unmapped_error_type("private")


def test_dbapi_error_without_postgres_origin_propagates():
    original_database_error = DBAPIError(
        "SELECT private",
        None,
        RuntimeError("driver failure"),
        hide_parameters=True,
    )
    with pytest.raises(DBAPIError) as propagated_database_error, translate_database_errors("read_database"):
        raise original_database_error
    assert propagated_database_error.value is original_database_error


def test_unrelated_exception_propagates_without_translation():
    with pytest.raises(ValueError, match="private"), translate_database_errors("read_database"):
        raise ValueError("private")
