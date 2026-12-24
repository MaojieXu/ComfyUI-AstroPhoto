"""Create a fresh application schema and verify the live PostgreSQL catalog."""

from sqlalchemy import Connection, Engine, inspect, select

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from .engine import Endpoint, create_database_engine
from .errors import translate_database_errors
from .models import Base, StorageIdentity

_CATALOG = """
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


def _structure(conn: Connection) -> dict:
    """Record normalized server definitions, including partial indexes and check expressions."""
    return {"revision": 1, "definitions": [list(row) for row in conn.exec_driver_sql(_CATALOG)]}


def verify_identity(connection: Connection, instance_id: str, *, stage: str) -> None:
    """Verify ownership inside the actual transaction."""
    query = select(StorageIdentity.instance_id).where(StorageIdentity.id == 1)
    if connection.scalar(query) != instance_id:
        raise AstroPhotoError(
            ApplicationErrorCode.DATABASE_IDENTITY_MISMATCH, diagnostic=OperationFailureEvidence(stage, "identity_mismatch")
        )


def validate_database(engine: Engine, instance_id: str) -> None:
    """Reject incomplete libraries and schema drift without repairing existing data."""
    with translate_database_errors("validate_database"), engine.connect() as conn:
        verify_identity(conn, instance_id, stage="validate_database")
        expected = conn.scalar(select(StorageIdentity.structure))
        if set(inspect(conn).get_table_names(schema="public")) != set(Base.metadata.tables) or expected != _structure(conn):
            raise AstroPhotoError(
                ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH, diagnostic=OperationFailureEvidence("validate_database", "structure")
            )


def grant_application(conn: Connection) -> None:
    """Do not grant the application ownership, DDL or mutations on the identity table."""
    conn.exec_driver_sql("GRANT USAGE ON SCHEMA public TO astrophoto")
    conn.exec_driver_sql("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO astrophoto")
    conn.exec_driver_sql("REVOKE INSERT, UPDATE, DELETE ON storage_identity FROM astrophoto")
    conn.exec_driver_sql("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO astrophoto")


def create_database(admin: Endpoint, instance_id: str) -> None:
    """Initialize an empty database under the bootstrap account."""
    engine = create_database_engine(admin)
    try:
        with engine.begin() as conn:
            Base.metadata.create_all(conn, checkfirst=False)
            conn.execute(StorageIdentity.__table__.insert().values(id=1, instance_id=instance_id, structure=_structure(conn)))
            grant_application(conn)
    finally:
        engine.dispose()
