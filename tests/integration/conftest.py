"""Shared isolated PostgreSQL fixtures for integration tests."""

from contextlib import contextmanager
from uuid import uuid4

import pytest
from psycopg import sql
from tests.support.postgres import open_query_manager
from tests.support.temp_roots import open_isolated_appdata_root

from astrophoto.database import DatabaseChangeScope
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


@contextmanager
def _open_isolated_database(
    isolated_postgres_server, template_database_name: str = "template1", *, should_grant_application_access: bool = True
):
    """Create a private database and drop it even if its grants or setup fail.

    Args:
        isolated_postgres_server: Shared server and its isolated credentials.
        template_database_name: Source database with no active connections.
        should_grant_application_access: Grant the application role access only to test targets.

    Yields:
        Administrative endpoint for the new database only.
    """
    shared_postgres_server, isolated_postgres_credentials = isolated_postgres_server
    isolated_database_name = "test_" + uuid4().hex
    with shared_postgres_server.connect_postgres_database(
        isolated_postgres_credentials.database_administrator_password, is_administrator_login=True
    ) as isolated_admin_connection:
        test_database_identifier = sql.Identifier(isolated_database_name)
        isolated_admin_connection.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(test_database_identifier, sql.Identifier(template_database_name))
        )
        try:
            # PostgreSQL copies table grants, but not database-level privileges.
            isolated_admin_connection.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(test_database_identifier))
            if should_grant_application_access:
                isolated_admin_connection.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO astrophoto").format(test_database_identifier))
            yield PostgresConnectionSettings(
                shared_postgres_server.postgres_process_handle.postgres_listener_port,
                isolated_postgres_credentials.database_administrator_password,
                "postgres",
                isolated_database_name,
            )
        finally:
            isolated_admin_connection.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(test_database_identifier))


@pytest.fixture
def empty_database_endpoint(isolated_postgres_server):
    """Keep backup restoration targets free of application tables.

    Args:
        isolated_postgres_server: Server that owns the restore target.

    Yields:
        Administrator connection settings for an empty database.
    """
    with _open_isolated_database(isolated_postgres_server) as empty_admin_endpoint:
        yield empty_admin_endpoint


@pytest.fixture(scope="session")
def schema_template_name(isolated_postgres_server):
    """Build the production schema once per isolated server, before any test writes.

    Args:
        isolated_postgres_server: Server shared by this pytest worker.

    Yields:
        Name of the disconnected source database used to create independent test copies.
    """
    with _open_isolated_database(isolated_postgres_server, should_grant_application_access=False) as template_admin_endpoint:
        # Initialization disposes its engine before the first clone is requested.
        initialize_database_schema(template_admin_endpoint, "first")
        yield template_admin_endpoint.target_database_name


@pytest.fixture
def isolated_admin_endpoint(isolated_postgres_server, schema_template_name):
    """Give each test its own initialized database, including independent sequences.

    Args:
        isolated_postgres_server: Server that owns both the template and the copy.
        schema_template_name: Source initialized before the first test requested a copy.

    Yields:
        Administrator connection settings for this test's private copy.
    """
    with _open_isolated_database(isolated_postgres_server, schema_template_name) as database_admin_endpoint:
        yield database_admin_endpoint


@pytest.fixture
def application_database_endpoint(isolated_admin_endpoint, isolated_postgres_server):
    """Connect as the application role to this test's initialized database.

    Args:
        isolated_admin_endpoint: Administrative endpoint for the same database.
        isolated_postgres_server: Shared server and its isolated credentials.
    """
    return _build_application_endpoint(isolated_admin_endpoint, isolated_postgres_server)


def _build_application_endpoint(isolated_admin_endpoint, isolated_postgres_server):
    """Select the application role for a cloned database.

    Args:
        isolated_admin_endpoint: Identifies the database and port of this clone.
        isolated_postgres_server: Supplies the isolated application password.
    """
    return PostgresConnectionSettings(
        isolated_admin_endpoint.postgres_listener_port,
        isolated_postgres_server[1].database_application_password,
        target_database_name=isolated_admin_endpoint.target_database_name,
    )


@pytest.fixture(scope="session")
def open_query_database(isolated_postgres_server, schema_template_name):
    """Provide a clone factory for fixtures owning fixed query datasets.

    Args:
        isolated_postgres_server: Worker-local PostgreSQL server.
        schema_template_name: Disconnected schema template used only for cloning.
    """
    @contextmanager
    def open_dataset_clone():
        """Keep a dataset alive until its owning fixture releases it."""
        with _open_isolated_database(isolated_postgres_server, schema_template_name) as database_admin_endpoint:
            yield _build_application_endpoint(database_admin_endpoint, isolated_postgres_server)

    return open_dataset_clone


@pytest.fixture(scope="session")
def empty_query_endpoint(open_query_database):
    """Share the production schema without business rows across read-only scenarios.

    Args:
        open_query_database: Factory that owns the clone until session teardown.
    """
    with open_query_database() as application_query_endpoint:
        yield application_query_endpoint


@pytest.fixture
def empty_query_manager(empty_query_endpoint, committed_change_scopes):
    """Keep transactions, observers and connection pools local to one test.

    Args:
        empty_query_endpoint: Shared database containing only the initial schema.
        committed_change_scopes: This test's committed change collector.
    """
    with open_query_manager(empty_query_endpoint, committed_change_scopes) as database_query_manager:
        yield database_query_manager


@pytest.fixture
def committed_change_scopes() -> list[DatabaseChangeScope]:
    """Collect change scopes published by an isolated transaction manager."""
    return []


@pytest.fixture
def admin_database_engine(isolated_admin_endpoint):
    """Provide an administrative engine for isolated schema setup.

    Args:
        isolated_admin_endpoint: Administrative endpoint for the initialized database.
    """
    isolated_admin_engine = create_database_engine(isolated_admin_endpoint)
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
            sample_table_definition: SQL column definitions without the surrounding parentheses.
            granted_application_privileges: Minimal table privileges required by the test.
        """
        validated_privilege_names = tuple(requested_privilege_name.upper() for requested_privilege_name in granted_application_privileges)
        if not validated_privilege_names or not set(validated_privilege_names) <= _APPLICATION_TABLE_PRIVILEGES:
            raise ValueError("Grant only explicit table privileges")
        quoted_table_identifier = sql.Identifier(sample_table_name).as_string(None)
        application_role_identifier = sql.Identifier(application_database_endpoint.database_login_name).as_string(None)
        grant_privileges_sql = ", ".join(validated_privilege_names)
        table_setup_statements = (
            f"CREATE TABLE {quoted_table_identifier} ({sample_table_definition})",
            f"GRANT {grant_privileges_sql} ON TABLE {quoted_table_identifier} TO {application_role_identifier}",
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
    with open_query_manager(application_database_endpoint, committed_change_scopes) as transaction_database_manager:
        yield transaction_database_manager
