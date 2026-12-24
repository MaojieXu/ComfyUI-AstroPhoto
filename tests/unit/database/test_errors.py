"""Database failure classification with actual psycopg exception types."""

import psycopg
import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.errors import translate_database_errors


@pytest.mark.parametrize(
    ("kind", "code"),
    [
        (psycopg.errors.LockNotAvailable, ApplicationErrorCode.DATABASE_BUSY),
        (psycopg.errors.DeadlockDetected, ApplicationErrorCode.DATABASE_BUSY),
        (psycopg.errors.DiskFull, ApplicationErrorCode.INSUFFICIENT_DISK_SPACE),
        (psycopg.errors.ReadOnlySqlTransaction, ApplicationErrorCode.DATABASE_READ_ONLY),
        (psycopg.OperationalError, ApplicationErrorCode.DATABASE_UNAVAILABLE),
    ],
)
def test_sqlstate(kind, code):
    with pytest.raises(AstroPhotoError) as error, translate_database_errors("read_database"):
        raise kind("private")
    assert error.value.code == code
    assert "private" not in repr(error.value.diagnostic)


def test_domain_constraint_propagates():
    with pytest.raises(psycopg.errors.UniqueViolation), translate_database_errors("execute_write"):
        raise psycopg.errors.UniqueViolation()
