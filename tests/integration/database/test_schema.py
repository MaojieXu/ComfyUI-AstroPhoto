"""Verify catalog admission and database constraints in isolated PostgreSQL databases."""

from dataclasses import replace

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.connection.engine import create_database_engine
from astrophoto.database.connection.schema import validate_database_schema
from astrophoto.database.models import DatabaseMappingBase
from astrophoto.database.repositories.media_operations import MediaOperationInput, create_media_operation


def test_database_columns_match_mapped_attribute_names(empty_query_engine):
    """Check the public schema against Python names without column aliases."""
    database_catalog_inspector = inspect(empty_query_engine)
    for database_record_mapper in DatabaseMappingBase.registry.mappers:
        database_table_name = database_record_mapper.local_table.name
        postgres_column_names = {
            postgres_column_definition["name"]
            for postgres_column_definition in database_catalog_inspector.get_columns(database_table_name, schema="public")
        }
        assert postgres_column_names == set(database_record_mapper.column_attrs.keys()), database_table_name
        for mapped_column_attribute in database_record_mapper.column_attrs:
            assert mapped_column_attribute.key == mapped_column_attribute.columns[0].name


def test_preview_uniqueness_is_scoped_to_caller_and_non_null_identifiers(application_database_engine):
    """Only a repeated non-null preview for the same caller should conflict."""
    asset_operation_indexes = inspect(application_database_engine).get_indexes("asset_operations", schema="public")
    preview_index_definition = next(
        catalog_index_record
        for catalog_index_record in asset_operation_indexes
        if catalog_index_record["name"] == "ux_asset_operations_preview"
    )
    assert preview_index_definition["column_names"] == ["media_operation_caller_scope", "media_operation_preview_id"]
    assert preview_index_definition["dialect_options"]["postgresql_where"].strip("()") == "media_operation_preview_id IS NOT NULL"
    preview_operation_input = MediaOperationInput(
        media_operation_kind="import",
        media_operation_caller_scope="workbench",
        media_operation_idempotency_key="first",
        media_operation_request_digest="a" * 64,
        preview_resource_id="preview-1",
    )
    with Session(application_database_engine) as operation_write_session, operation_write_session.begin():
        create_media_operation(operation_write_session, preview_operation_input)
        create_media_operation(operation_write_session, replace(preview_operation_input, media_operation_caller_scope="agent"))
        for operation_idempotency_key in ("no-preview-1", "no-preview-2"):
            create_media_operation(
                operation_write_session,
                replace(preview_operation_input, media_operation_idempotency_key=operation_idempotency_key, preview_resource_id=None),
            )
        with pytest.raises(IntegrityError) as duplicate_preview_error, operation_write_session.begin_nested():
            create_media_operation(
                operation_write_session,
                replace(preview_operation_input, media_operation_idempotency_key="second"),
            )
        assert duplicate_preview_error.value.orig.sqlstate == "23505"
        assert duplicate_preview_error.value.orig.diag.constraint_name == "ux_asset_operations_preview"


@pytest.mark.parametrize(
    "schema_change_statement",
    [
        "DROP TABLE asset_sources",
        "ALTER TABLE assets DROP CONSTRAINT ck_assets_safe_id",
        "ALTER TABLE equipment DROP COLUMN equipment_profile_notes",
        "DROP INDEX ix_assets_filter",
        "ALTER INDEX ux_asset_operations_preview RENAME TO unexpected_preview_index",
        "UPDATE storage_identity SET library_identity_structure = jsonb_set(library_identity_structure, '{revision}', '2')",
        "ALTER TABLE assets ALTER COLUMN media_asset_gain TYPE real",
        "ALTER TABLE assets ALTER COLUMN media_asset_name DROP NOT NULL",
    ],
)
def test_schema_drift_is_not_repaired(
    application_database_endpoint,
    admin_database_engine,
    schema_change_statement,
):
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
        read_only_engine.dispose()


def test_identity_must_match(empty_query_engine):
    with pytest.raises(AstroPhotoError) as identity_validation_failure:
        validate_database_schema(empty_query_engine, "other")
    assert identity_validation_failure.value.application_error_code == ApplicationErrorCode.DATABASE_IDENTITY_MISMATCH
    validate_database_schema(empty_query_engine, "first")
