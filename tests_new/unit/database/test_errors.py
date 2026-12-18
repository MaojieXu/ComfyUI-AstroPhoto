import sqlite3

import pytest
from sqlalchemy.exc import OperationalError

from astrophoto_new.core.error_catalog import ErrorCategory, ErrorCode
from astrophoto_new.database.errors import database_failure


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (sqlite3.SQLITE_BUSY, ErrorCode.DATABASE_BUSY),
        (sqlite3.SQLITE_LOCKED, ErrorCode.DATABASE_BUSY),
        (sqlite3.SQLITE_FULL, ErrorCode.INSUFFICIENT_DISK_SPACE),
        (sqlite3.SQLITE_READONLY, ErrorCode.DATABASE_READ_ONLY),
        (sqlite3.SQLITE_CANTOPEN, ErrorCode.DATABASE_UNAVAILABLE),
        (sqlite3.SQLITE_PERM, ErrorCode.DATABASE_UNAVAILABLE),
        (sqlite3.SQLITE_IOERR, ErrorCode.DATABASE_IO_ERROR),
        (sqlite3.SQLITE_CORRUPT, ErrorCode.DATABASE_INVALID),
        (sqlite3.SQLITE_NOTADB, ErrorCode.DATABASE_INVALID),
    ],
)
def test_sqlite_failure_classification(result, expected):
    exc = sqlite3.DatabaseError()
    exc.sqlite_errorcode = result
    failure = database_failure(exc, stage="open_database")
    assert failure.code is expected
    assert failure.code.category is (ErrorCategory.INTERNAL if expected is ErrorCode.DATABASE_INVALID else ErrorCategory.UNAVAILABLE)


def test_wrapped_error_preserves_extended_result_without_sql_or_parameters():
    original = sqlite3.OperationalError("private path")
    original.sqlite_errorcode = sqlite3.SQLITE_IOERR_WRITE
    exc = OperationalError("UPDATE private_table", {"secret": "value"}, original)
    failure = database_failure(exc, stage="flush")
    assert failure.code is ErrorCode.DATABASE_IO_ERROR
    assert failure.diagnostic.stage == "flush"
    assert failure.diagnostic.observed == {"sqlite_errorcode": sqlite3.SQLITE_IOERR_WRITE}
    assert failure.details is None
    assert str(failure) == "DATABASE_IO_ERROR"


@pytest.mark.parametrize("exc", [ValueError(), sqlite3.OperationalError("database is locked")])
def test_unrelated_or_uncoded_errors_are_not_inferred_from_text(exc):
    assert database_failure(exc, stage="query") is None
