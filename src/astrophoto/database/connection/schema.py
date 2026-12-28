"""Create a fresh application schema and verify the live PostgreSQL catalog."""

from sqlalchemy import Connection, Engine, inspect, select

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from ..models import DatabaseMappingBase, LibraryIdentityRecord, StorageLocationPolicyRecord, StorageLocationRecord
from .engine import PostgresConnectionSettings, create_database_engine
from .errors import translate_database_errors

DATABASE_CATALOG_REVISION = 2
DATABASE_CATALOG_SNAPSHOT_QUERY = """
SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull::text,
       pg_get_expr(d.adbin,d.adrelid)
FROM pg_class c JOIN pg_attribute a ON c.oid=a.attrelid
LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
WHERE c.relnamespace='public'::regnamespace AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped
UNION ALL
SELECT c.relname, k.conname, 'constraint', k.convalidated::text, pg_get_constraintdef(k.oid)
FROM pg_constraint k JOIN pg_class c ON k.conrelid=c.oid
WHERE c.relnamespace='public'::regnamespace
UNION ALL
SELECT c.relname, i.relname, 'index', x.indisvalid::text, pg_get_indexdef(i.oid)
FROM pg_index x JOIN pg_class c ON x.indrelid=c.oid JOIN pg_class i ON i.oid=x.indexrelid
WHERE c.relnamespace='public'::regnamespace
ORDER BY 1,2,3
"""


def _read_catalog_snapshot(database_schema_connection: Connection) -> dict:
    """Capture column, constraint and index definitions in stable server order.

    Args:
        database_schema_connection: Connection to the catalog being inspected.

    Returns:
        The versioned snapshot stored with the library identity.
    """
    return {
        "revision": DATABASE_CATALOG_REVISION,
        "definitions": [
            list(catalog_definition_row)
            for catalog_definition_row in database_schema_connection.exec_driver_sql(DATABASE_CATALOG_SNAPSHOT_QUERY)
        ],
    }


def verify_database_identity(database_schema_connection: Connection, library_instance_id: str, *, operation_stage_name: str) -> None:
    """Verify library ownership on the connection executing the operation.

    Args:
        database_schema_connection: Current transaction connection.
        library_instance_id: Expected identity from the locked storage root.
        operation_stage_name: Failure stage used for diagnostics.

    Raises:
        AstroPhotoError: The transaction reached a different library.
    """
    database_identity_query = select(LibraryIdentityRecord.library_instance_id).where(LibraryIdentityRecord.library_identity_id == 1)
    _check_library_identity(database_schema_connection.scalar(database_identity_query), library_instance_id, operation_stage_name)


def _check_library_identity(stored_instance_id: str | None, library_instance_id: str, operation_stage_name: str) -> None:
    """Reject an absent or mismatched identity before using a connection.

    Args:
        stored_instance_id: Identity read within the active transaction.
        library_instance_id: Identity of the locked library.
        operation_stage_name: Diagnostic stage for the owning operation.
    """
    if stored_instance_id != library_instance_id:
        raise AstroPhotoError(
            ApplicationErrorCode.DATABASE_IDENTITY_MISMATCH,
            failure_diagnostic_evidence=OperationFailureEvidence(operation_stage_name, "identity_mismatch"),
        )


def validate_database_schema(database_schema_engine: Engine, library_instance_id: str) -> None:
    """Reject incomplete libraries and catalog drift without repairing data.

    Args:
        database_schema_engine: Engine connected to the candidate library.
        library_instance_id: Identity required before opening the library.

    Raises:
        AstroPhotoError: The identity, mapped table set or snapshot differs.
    """
    with translate_database_errors("validate_database"), database_schema_engine.connect() as database_schema_connection:
        stored_instance_id, stored_catalog_snapshot = database_schema_connection.execute(
            select(LibraryIdentityRecord.library_instance_id, LibraryIdentityRecord.library_identity_structure).where(
                LibraryIdentityRecord.library_identity_id == 1
            )
        ).one_or_none() or (None, None)
        _check_library_identity(stored_instance_id, library_instance_id, "validate_database")
        if set(inspect(database_schema_connection).get_table_names(schema="public")) != set(
            DatabaseMappingBase.metadata.tables
        ) or stored_catalog_snapshot != _read_catalog_snapshot(database_schema_connection):
            raise AstroPhotoError(
                ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH,
                failure_diagnostic_evidence=OperationFailureEvidence("validate_database", "structure"),
            )


def apply_application_permissions(database_schema_connection: Connection) -> None:
    """Grant business DML while keeping the identity table read-only.

    Args:
        database_schema_connection: Administrative transaction for creation or restore.
    """
    database_schema_connection.exec_driver_sql("GRANT USAGE ON SCHEMA public TO astrophoto")
    database_schema_connection.exec_driver_sql("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO astrophoto")
    database_schema_connection.exec_driver_sql("REVOKE INSERT, UPDATE, DELETE ON storage_identity FROM astrophoto")
    database_schema_connection.exec_driver_sql("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO astrophoto")


def initialize_database_schema(schema_admin_settings: PostgresConnectionSettings, library_instance_id: str) -> None:
    """Create mapped tables, identity and privileges in one transaction.

    Args:
        schema_admin_settings: Bootstrap role for an empty database.
        library_instance_id: Storage identity to persist with the catalog.
    """
    database_schema_engine = create_database_engine(schema_admin_settings)
    try:
        with database_schema_engine.begin() as database_schema_connection:
            DatabaseMappingBase.metadata.create_all(database_schema_connection, checkfirst=False)
            database_schema_connection.execute(
                LibraryIdentityRecord.__table__.insert().values(
                    library_identity_id=1,
                    library_instance_id=library_instance_id,
                    library_identity_structure=_read_catalog_snapshot(database_schema_connection),
                )
            )
            # Bind the first location to the published root only after database creation.
            database_schema_connection.execute(
                StorageLocationRecord.__table__.insert().values(
                    storage_location_name="AstroPhoto",
                    location_directory_path="",
                    location_directory_key="",
                    location_directory_identity={},
                    location_binding_state="pending",
                    asset_priority_order=0,
                    cache_priority_order=0,
                )
            )
            database_schema_connection.execute(
                StorageLocationPolicyRecord.__table__.insert(),
                [{"storage_location_purpose": "assets"}, {"storage_location_purpose": "cache"}],
            )
            apply_application_permissions(database_schema_connection)
    finally:
        database_schema_engine.dispose()
