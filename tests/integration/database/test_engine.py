"""Real application-role permission, pool, and transaction isolation checks."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.connection.engine import create_database_engine


def test_read_only_connection_rejects_writes(application_database_endpoint):
    read_only_engine = create_database_engine(application_database_endpoint, is_read_only=True)
    try:
        with read_only_engine.connect() as read_only_connection:
            assert read_only_connection.exec_driver_sql("SHOW transaction_isolation").scalar() == "repeatable read"
            with pytest.raises(DBAPIError) as read_only_database_error:
                read_only_connection.exec_driver_sql("DELETE FROM assets")
        assert read_only_database_error.value.orig.sqlstate == "25006"
    finally:
        read_only_engine.dispose()


def test_write_connection_uses_read_committed_isolation(empty_query_engine):
    with empty_query_engine.connect() as application_role_connection:
        assert application_role_connection.exec_driver_sql("SHOW transaction_isolation").scalar() == "read committed"


def test_application_role_has_minimal_database_privileges(empty_query_engine, schema_template_name):
    with empty_query_engine.connect() as application_role_connection:
        role_attribute_flags = application_role_connection.execute(
            text("SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = current_user")
        ).one()
        assert role_attribute_flags == (False, False, False)
        is_template_connection_allowed = application_role_connection.scalar(
            text("SELECT has_database_privilege(current_user, :template_name, 'CONNECT')"),
            {"template_name": schema_template_name},
        )
        assert is_template_connection_allowed is False
        application_role_privileges = application_role_connection.execute(
            text(
                "SELECT "
                "has_database_privilege(current_user, current_database(), 'CONNECT'), "
                "has_database_privilege(current_user, current_database(), 'CREATE'), "
                "has_database_privilege(current_user, current_database(), 'TEMP'), "
                "has_schema_privilege(current_user, 'public', 'USAGE'), "
                "has_schema_privilege(current_user, 'public', 'CREATE'), "
                "has_table_privilege(current_user, 'public.assets', 'SELECT'), "
                "has_table_privilege(current_user, 'public.assets', 'INSERT'), "
                "has_table_privilege(current_user, 'public.assets', 'UPDATE'), "
                "has_table_privilege(current_user, 'public.assets', 'DELETE'), "
                "has_table_privilege(current_user, 'public.storage_identity', 'SELECT'), "
                "has_table_privilege(current_user, 'public.storage_identity', 'INSERT'), "
                "has_table_privilege(current_user, 'public.storage_identity', 'UPDATE'), "
                "has_table_privilege(current_user, 'public.storage_identity', 'DELETE')"
            )
        ).one()
        assert application_role_privileges == (
            True,
            False,
            False,
            True,
            False,
            True,
            True,
            True,
            True,
            True,
            False,
            False,
            False,
        )


def test_application_role_cannot_create_public_table(application_database_engine):
    with (
        pytest.raises(DBAPIError) as schema_permission_failure,
        application_database_engine.connect() as application_role_connection,
    ):
        application_role_connection.exec_driver_sql("CREATE TABLE public.forbidden_sample(value INTEGER)")
    assert schema_permission_failure.value.orig.sqlstate == "42501"
    with application_database_engine.connect() as catalog_verification_connection:
        assert catalog_verification_connection.scalar(text("SELECT to_regclass('public.forbidden_sample')")) is None


def test_application_role_cannot_change_existing_schema(application_database_engine):
    for forbidden_schema_statement in (
        "ALTER TABLE public.assets ADD COLUMN forbidden_column INTEGER",
        "DROP TABLE public.assets",
    ):
        with (
            pytest.raises(DBAPIError) as schema_permission_failure,
            application_database_engine.connect() as application_role_connection,
        ):
            application_role_connection.exec_driver_sql(forbidden_schema_statement)
        assert schema_permission_failure.value.orig.sqlstate == "42501", forbidden_schema_statement


def test_application_role_cannot_mutate_storage_identity(application_database_engine):
    for forbidden_identity_statement in (
        "INSERT INTO storage_identity (library_identity_id, library_instance_id, library_identity_structure) "
        "VALUES (1, 'other', '{}'::jsonb)",
        "UPDATE storage_identity SET library_instance_id = 'other'",
        "DELETE FROM storage_identity",
    ):
        with (
            pytest.raises(DBAPIError) as identity_permission_failure,
            application_database_engine.connect() as application_role_connection,
        ):
            application_role_connection.exec_driver_sql(forbidden_identity_statement)
        assert identity_permission_failure.value.orig.sqlstate == "42501", forbidden_identity_statement


def test_timeout_reaches_both_connection_modes(empty_query_endpoint):
    with DatabaseTransactionManager(
        empty_query_endpoint,
        library_instance_id="first",
        database_runtime_settings=RuntimeDatabaseSettings(lock_timeout_seconds=0.125),
    ) as transaction_database_manager:
        with transaction_database_manager.open_read_session() as read_database_session:
            assert read_database_session.connection().exec_driver_sql("SHOW lock_timeout").scalar_one() == "125ms"
        with transaction_database_manager.open_write_transaction() as database_write_transaction:
            assert (
                database_write_transaction.database_write_session.connection().exec_driver_sql("SHOW lock_timeout").scalar_one() == "125ms"
            )
