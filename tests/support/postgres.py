"""Local PostgreSQL access for trusted isolated tests and diagnostic tools."""

from contextlib import contextmanager
from pathlib import Path

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS
from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.postgres.cluster import PostgresServerController
from astrophoto.database.postgres.credentials import PostgresCredentialStore
from astrophoto.database.postgres.platform import POSTGRES_SERVER_TOOLS, resolve_postgres_tools
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.library.postgres import LibraryPostgresManager, validate_library_postgres_layout


def open_query_manager(application_database_endpoint, committed_change_scopes=None):
    """Build fresh transaction pools for one seed operation or test.

    Args:
        application_database_endpoint: Application credentials for the selected test database.
        committed_change_scopes: Optional per-test list collecting committed changes.

    Returns:
        A context manager that disposes both pools on exit.
    """
    return DatabaseTransactionManager(
        application_database_endpoint,
        library_instance_id="first",
        database_runtime_settings=RuntimeDatabaseSettings(lock_timeout_seconds=0.15),
        database_change_listener=committed_change_scopes.append if committed_change_scopes is not None else None,
    )


@contextmanager
def open_postgres_connection(
    library_storage_root: Path,
    *,
    is_administrator_login: bool = False,
    is_write_enabled: bool = False,
):
    """Use a verified host or open a closed test library for this inspection only.

    Args:
        library_storage_root: Local library root containing PostgreSQL metadata.
        is_administrator_login: Connect with the administrator role under the host lock.
        is_write_enabled: Permit writes; otherwise request a read-only session.

    Yields:
        An inspection connection to the verified isolated PostgreSQL database.
    """
    library_storage_layout = LibraryStorageLayout(library_storage_root.resolve())
    postgres_credential_store = PostgresCredentialStore()
    library_storage_layout.validate_library_storage_volume()
    library_instance_identifier = validate_library_postgres_layout(library_storage_layout)
    postgres_credential_record = postgres_credential_store.load_postgres_credentials(
        library_instance_identifier,
        library_storage_layout.postgres_data_directory,
    )
    postgres_server_controller = PostgresServerController(
        library_storage_layout.postgres_data_directory,
        library_storage_layout.postgres_logs_directory,
        RUNTIME_DEFAULT_POSTGRES_SETTINGS,
        postgres_tool_paths_by_name=resolve_postgres_tools(POSTGRES_SERVER_TOOLS),
    )
    postgres_server_controller.postgres_process_handle = postgres_server_controller.read_postgres_process_status()
    postgres_library_runtime: LibraryPostgresManager | None = None
    if not postgres_server_controller.postgres_process_handle:
        postgres_library_runtime = LibraryPostgresManager(library_storage_layout, postgres_credential_store)
        postgres_library_runtime.open_library_database()
        postgres_server_controller = postgres_library_runtime.postgres_server_controller
    try:
        postgres_login_password = (
            postgres_credential_record.database_administrator_password
            if is_administrator_login
            else postgres_credential_record.database_application_password
        )
        with postgres_server_controller.connect_postgres_database(
            postgres_login_password,
            is_administrator_login=is_administrator_login,
            target_database_name="astrophoto",
        ) as postgres_database_connection:
            if not is_write_enabled:
                postgres_database_connection.execute("SET default_transaction_read_only = on")
            yield postgres_database_connection
    finally:
        if postgres_library_runtime:
            postgres_library_runtime.close_library_database()
