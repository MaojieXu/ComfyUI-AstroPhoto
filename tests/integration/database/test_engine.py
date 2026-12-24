"""Real application role, pool and isolation checks."""

import pytest
from sqlalchemy.exc import DBAPIError

from astrophoto.database.engine import create_database_engine


def test_read_only_connection_rejects_writes(database_path):
    reader = create_database_engine(database_path, read_only=True)
    try:
        with reader.connect() as conn, pytest.raises(DBAPIError) as error:
            assert conn.exec_driver_sql("SHOW transaction_isolation").scalar() == "repeatable read"
            conn.exec_driver_sql("DELETE FROM assets")
        assert error.value.orig.sqlstate == "25006"
    finally:
        reader.dispose()


def test_application_cannot_change_identity(engine):
    with engine.connect() as conn, pytest.raises(DBAPIError) as error:
        assert conn.exec_driver_sql("SHOW transaction_isolation").scalar() == "read committed"
        conn.exec_driver_sql("DELETE FROM storage_identity")
    assert error.value.orig.sqlstate == "42501"
