"""Read-only structural checks on a real, isolated PostgreSQL database."""

import pytest
from sqlalchemy import inspect

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.connection.engine import create_database_engine
from astrophoto.database.connection.schema import validate_database_schema
from astrophoto.database.models import DatabaseMappingBase


def test_database_columns_match_mapped_attribute_names(application_database_engine):
    """Check the public schema against Python names without column aliases."""
    database_catalog_inspector = inspect(application_database_engine)
    for database_record_mapper in DatabaseMappingBase.registry.mappers:
        database_table_name = database_record_mapper.local_table.name
        postgres_column_names = {
            postgres_column_definition["name"]
            for postgres_column_definition in database_catalog_inspector.get_columns(database_table_name, schema="public")
        }
        assert postgres_column_names == set(database_record_mapper.column_attrs.keys()), database_table_name
        for mapped_column_attribute in database_record_mapper.column_attrs:
            assert mapped_column_attribute.key == mapped_column_attribute.columns[0].name


@pytest.mark.parametrize(
    "schema_change_statement",
    [
        "DROP TABLE asset_sources",
        "ALTER TABLE assets DROP CONSTRAINT ck_assets_safe_id",
        "ALTER TABLE equipment DROP COLUMN equipment_profile_notes",
        "DROP INDEX ix_assets_filter",
        "ALTER TABLE assets ALTER COLUMN media_asset_gain TYPE real",
        "ALTER TABLE assets ALTER COLUMN media_asset_name DROP NOT NULL",
    ],
)
def test_schema_drift_is_not_repaired(
    application_database_endpoint,
    empty_database_endpoint,
    schema_change_statement,
):
    admin_database_engine = create_database_engine(empty_database_endpoint)
    read_only_engine = create_database_engine(application_database_endpoint, is_read_only=True)
    try:
        validate_database_schema(read_only_engine, "first")
        with admin_database_engine.begin() as admin_database_connection:
            admin_database_connection.exec_driver_sql(schema_change_statement)
        for _ in range(2):
            with pytest.raises(AstroPhotoError) as schema_validation_failure:
                validate_database_schema(read_only_engine, "first")
            assert schema_validation_failure.value.application_error_code == ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH
    finally:
        admin_database_engine.dispose()
        read_only_engine.dispose()


def test_identity_must_match(application_database_engine):
    with pytest.raises(AstroPhotoError) as identity_validation_failure:
        validate_database_schema(application_database_engine, "other")
    assert identity_validation_failure.value.application_error_code == ApplicationErrorCode.DATABASE_IDENTITY_MISMATCH
    validate_database_schema(application_database_engine, "first")
