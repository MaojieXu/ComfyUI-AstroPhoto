"""Shared isolated PostgreSQL fixtures for integration tests."""

from uuid import uuid4

import pytest
from psycopg import sql
from tests.support.temp_roots import open_isolated_appdata_root

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.database import DatabaseChangeScope, DatabaseTransactionManager
from astrophoto.database.connection.engine import PostgresConnectionSettings, create_database_engine
from astrophoto.database.connection.schema import initialize_database_schema
from astrophoto.database.postgres.credentials import PostgresCredentialStore
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.library.postgres import LibraryPostgresManager, validate_library_postgres_layout

_APPLICATION_TABLE_PRIVILEGES = frozenset({"SELECT", "INSERT", "UPDATE", "DELETE"})


@pytest.fixture(scope="session")
def isolated_postgres_server():
    """Share one isolated PostgreSQL server between integration tests."""
    with open_isolated_appdata_root() as isolated_work_directory:
        isolated_postgres_runtime = LibraryPostgresManager(
            LibraryStorageLayout(isolated_work_directory / "cluster"),
            PostgresCredentialStore(isolated_work_directory / "keys"),
        )
        try:
            isolated_postgres_runtime.open_library_database()
            isolated_postgres_credentials = isolated_postgres_runtime.postgres_credential_store.load_postgres_credentials(
                validate_library_postgres_layout(isolated_postgres_runtime.library_storage_layout),
                isolated_postgres_runtime.library_storage_layout.postgres_data_directory,
            )
            yield isolated_postgres_runtime.postgres_server_controller, isolated_postgres_credentials
        finally:
            isolated_postgres_runtime.close_library_database()


@pytest.fixture
def empty_database_endpoint(isolated_postgres_server):
    """Allocate an isolated database and drop only the one created here.

    Args:
        isolated_postgres_server: Shared server and its isolated credentials.
    """
    shared_postgres_server, isolated_postgres_credentials = isolated_postgres_server
    isolated_database_name = "test_" + uuid4().hex
    with shared_postgres_server.connect_postgres_database(
        isolated_postgres_credentials.database_administrator_password, is_administrator_login=True
    ) as isolated_admin_connection:
        isolated_admin_connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(isolated_database_name)))
        isolated_admin_connection.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(isolated_database_name)))
        isolated_admin_connection.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                sql.Identifier(isolated_database_name),
                sql.Identifier("astrophoto"),
            )
        )
        try:
            yield PostgresConnectionSettings(
                shared_postgres_server.postgres_process_handle.postgres_listener_port,
                isolated_postgres_credentials.database_administrator_password,
                "postgres",
                isolated_database_name,
            )
        finally:
            isolated_admin_connection.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(isolated_database_name)))


@pytest.fixture
def application_database_endpoint(empty_database_endpoint, isolated_postgres_server):
    """Install the production schema in an independent test database.

    Args:
        empty_database_endpoint: Administrative endpoint for the isolated database.
        isolated_postgres_server: Shared server and its isolated credentials.
    """
    initialize_database_schema(empty_database_endpoint, "first")
    return PostgresConnectionSettings(
        empty_database_endpoint.postgres_listener_port,
        isolated_postgres_server[1].database_application_password,
        target_database_name=empty_database_endpoint.target_database_name,
    )


@pytest.fixture
def committed_change_scopes() -> list[DatabaseChangeScope]:
    """Collect change scopes published by an isolated transaction manager."""
    return []


@pytest.fixture
def admin_database_engine(empty_database_endpoint):
    """Provide an administrative engine for isolated schema setup.

    Args:
        empty_database_endpoint: Administrative endpoint for the isolated database.
    """
    isolated_admin_engine = create_database_engine(empty_database_endpoint)
    try:
        yield isolated_admin_engine
    finally:
        isolated_admin_engine.dispose()


@pytest.fixture
def create_sample_table(admin_database_engine, application_database_endpoint):
    """Create test-only tables through the administrative role.

    Args:
        admin_database_engine: Administrative engine for isolated schema setup.
        application_database_endpoint: Application endpoint used to resolve the role name.
    """

    def create_privileged_sample_table(
        sample_table_name: str,
        sample_table_definition: str,
        granted_application_privileges: tuple[str, ...],
    ) -> None:
        """Create one public sample table and grant only explicit application privileges.

        Args:
            sample_table_name: Identifier for the test-only public table.
            sample_table_definition: Parenthesized SQL column definition for the table.
            granted_application_privileges: Minimal table privileges required by the test.
        """
        validated_privilege_names = tuple(requested_privilege_name.upper() for requested_privilege_name in granted_application_privileges)
        if not validated_privilege_names or not set(validated_privilege_names) <= _APPLICATION_TABLE_PRIVILEGES:
            raise ValueError("Grant only explicit table privileges")
        quoted_table_identifier = sql.Identifier(sample_table_name).as_string(None)
        application_role_identifier = sql.Identifier(application_database_endpoint.database_login_name).as_string(None)
        granted_privilege_list = ", ".join(validated_privilege_names)
        table_setup_statements = (
            f"CREATE TABLE {quoted_table_identifier} ({sample_table_definition})",
            f"GRANT {granted_privilege_list} ON TABLE {quoted_table_identifier} TO {application_role_identifier}",
        )
        with admin_database_engine.begin() as database_admin_connection:
            for table_setup_statement in table_setup_statements:
                database_admin_connection.exec_driver_sql(table_setup_statement)

    return create_privileged_sample_table


@pytest.fixture
def isolated_transaction_manager(application_database_endpoint, committed_change_scopes):
    """Provide one isolated business database and collect its committed changes.

    Args:
        application_database_endpoint: Application endpoint for the isolated schema.
        committed_change_scopes: List collecting scopes after each committed write.
    """
    with DatabaseTransactionManager(
        application_database_endpoint,
        library_instance_id="first",
        database_runtime_settings=RuntimeDatabaseSettings(lock_timeout_seconds=0.15),
        database_change_listener=committed_change_scopes.append,
    ) as transaction_database_manager:
        yield transaction_database_manager
