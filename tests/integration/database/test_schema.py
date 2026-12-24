"""Read-only structural checks on a real, isolated PostgreSQL database."""

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.engine import create_database_engine
from astrophoto.database.schema import validate_database


@pytest.mark.parametrize(
    "statement",
    [
        "DROP TABLE asset_sources",
        "ALTER TABLE assets DROP CONSTRAINT ck_assets_safe_id",
        "ALTER TABLE equipment DROP COLUMN notes",
        "DROP INDEX ix_assets_filter",
        "ALTER TABLE assets ALTER COLUMN gain TYPE real",
        "ALTER TABLE assets ALTER COLUMN name DROP NOT NULL",
    ],
)
def test_schema_drift_is_not_repaired(database_path, empty_database, statement):
    admin = create_database_engine(empty_database)
    reader = create_database_engine(database_path, read_only=True)
    try:
        validate_database(reader, "first")
        with admin.begin() as conn:
            conn.exec_driver_sql(statement)
        for _ in range(2):
            with pytest.raises(AstroPhotoError) as caught:
                validate_database(reader, "first")
            assert caught.value.code == ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH
    finally:
        admin.dispose()
        reader.dispose()


def test_identity_must_match(engine):
    with pytest.raises(AstroPhotoError) as caught:
        validate_database(engine, "other")
    assert caught.value.code == ApplicationErrorCode.DATABASE_IDENTITY_MISMATCH
    validate_database(engine, "first")
