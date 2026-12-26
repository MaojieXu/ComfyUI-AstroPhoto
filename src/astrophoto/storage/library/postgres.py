"""Own the PostgreSQL instance and validate the application schema before publication."""

from uuid import UUID, uuid4

from filelock import FileLock

from ...core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS, RuntimePostgresSettings
from ...core.filesystem.operations import (
    read_json_document,
    remove_directory_tree_without_links,
    rename_without_replacement,
    write_atomic_json,
)
from ...core.filesystem.paths import resolve_checked_path
from ...database.connection.engine import PostgresConnectionSettings, create_database_engine
from ...database.connection.schema import initialize_database_schema, validate_database_schema
from ...database.postgres.cluster import PostgresServerController
from ...database.postgres.credentials import PostgresCredentialStore
from .layout import LibraryStorageLayout, acquire_library_lock, can_initialize_library

LIBRARY_IDENTITY_MAX_BYTES = 1024
_ALLOWED_STAGING_NAMES = frozenset({"postgres", "logs", "launch", "identity.json"})


def read_library_instance_id(library_storage_layout: LibraryStorageLayout) -> str:
    """Read a staged or published instance identifier without opening PostgreSQL.

    Args:
        library_storage_layout: Layout containing the identity document path.

    Returns:
        The canonical library instance identifier.
    """
    identity_document_path = resolve_checked_path(library_storage_layout.identity_document_path)
    if identity_document_path.stat().st_nlink != 1:
        raise ValueError("Shared identity file")
    identity_document_payload = read_json_document(identity_document_path, maximum_document_bytes=LIBRARY_IDENTITY_MAX_BYTES)
    library_instance_identifier = identity_document_payload.get("instance_id")
    if (
        set(identity_document_payload) != {"instance_id"}
        or not isinstance(library_instance_identifier, str)
        or str(UUID(library_instance_identifier)) != library_instance_identifier
    ):
        raise ValueError("Invalid storage identity")
    return library_instance_identifier


def validate_library_postgres_layout(
    library_storage_layout: LibraryStorageLayout,
    postgres_runtime_settings: RuntimePostgresSettings = RUNTIME_DEFAULT_POSTGRES_SETTINGS,
) -> str:
    """Validate the library identity and PostgreSQL version without starting the server.

    Args:
        library_storage_layout: Layout containing the published database files.
        postgres_runtime_settings: Runtime settings providing the expected PostgreSQL major version.

    Returns:
        The validated library instance identifier.
    """
    library_storage_layout.validate_library_storage_volume()
    library_instance_identifier = read_library_instance_id(library_storage_layout)
    postgres_version_path = resolve_checked_path(library_storage_layout.postgres_data_directory / "PG_VERSION")
    postgres_control_path = resolve_checked_path(library_storage_layout.postgres_data_directory / "global" / "pg_control")
    if not resolve_checked_path(library_storage_layout.postgres_logs_directory).is_dir() or not postgres_control_path.is_file():
        raise ValueError("Invalid PostgreSQL layout")
    if postgres_version_path.read_bytes().strip() != str(postgres_runtime_settings.postgres_major_version).encode():
        raise ValueError("Unsupported PostgreSQL version")
    return library_instance_identifier


def _remove_unpublished_library_stage(staging_library_layout: LibraryStorageLayout) -> None:
    """Remove one stopped, identity-bound staging tree without links.

    Args:
        staging_library_layout: Staging layout whose database directory is unpublished.
    """
    staging_directory_path = resolve_checked_path(staging_library_layout.database_directory_path)
    if staging_library_layout.staging_instance_identifier is None or any(
        staging_entry_path.name not in _ALLOWED_STAGING_NAMES for staging_entry_path in staging_directory_path.iterdir()
    ):
        raise ValueError("Unexpected staging contents")
    if staging_library_layout.identity_document_path.exists() and read_library_instance_id(staging_library_layout) != str(
        staging_library_layout.staging_instance_identifier
    ):
        raise ValueError("Unexpected staging identity")
    remove_directory_tree_without_links(staging_directory_path)


class LibraryPostgresManager:
    """Manage one isolated library database from acquisition to confirmed shutdown."""

    def __init__(
        self,
        library_storage_layout: LibraryStorageLayout,
        postgres_credential_store: PostgresCredentialStore,
        postgres_runtime_settings: RuntimePostgresSettings = RUNTIME_DEFAULT_POSTGRES_SETTINGS,
    ) -> None:
        """Configure one exclusive root with user-scoped PostgreSQL credentials.

        Args:
            library_storage_layout: Layout defining library, database and log locations.
            postgres_credential_store: Store that owns user-scoped PostgreSQL credentials.
            postgres_runtime_settings: Runtime settings used for the owned PostgreSQL process.
        """
        self.library_storage_layout = library_storage_layout
        self.postgres_credential_store = postgres_credential_store
        self.postgres_runtime_settings = postgres_runtime_settings
        self.postgres_server_controller: PostgresServerController | None = None
        self._library_root_lock: FileLock | None = None

    def _create_postgres_controller(self, target_library_layout: LibraryStorageLayout) -> PostgresServerController:
        """Bind a new server controller to one stage or published database.

        Args:
            target_library_layout: Layout supplying both the data and log directories.
        """
        return PostgresServerController(
            target_library_layout.postgres_data_directory,
            target_library_layout.postgres_logs_directory,
            self.postgres_runtime_settings,
        )

    def _stop_owned_server(self) -> None:
        """Keep the controller and root lock available for retry if shutdown is unconfirmed."""
        if self.postgres_server_controller is not None:
            self.postgres_server_controller.stop_postgres_server()
            self.postgres_server_controller = None

    def _recover_interrupted_publication(self) -> None:
        """Confirm a published database or retire only the recorded, unpublished stage."""
        library_root_path = self.library_storage_layout.library_root_path
        pending_instance_id = self.postgres_credential_store.read_interrupted_instance(library_root_path)
        if pending_instance_id is None:
            return
        staging_library_layout = LibraryStorageLayout(library_root_path, UUID(pending_instance_id))
        if not resolve_checked_path(staging_library_layout.database_directory_path).exists():
            published_instance_id = validate_library_postgres_layout(self.library_storage_layout, self.postgres_runtime_settings)
            if published_instance_id != pending_instance_id:
                raise ValueError("Missing staging directory")
            self.postgres_credential_store.load_postgres_credentials(
                pending_instance_id, self.library_storage_layout.postgres_data_directory
            )
            self.postgres_credential_store.remove_pending_record(library_root_path)
            return
        self.postgres_credential_store.load_postgres_credentials(pending_instance_id, staging_library_layout.postgres_data_directory)
        self.postgres_server_controller = self._create_postgres_controller(staging_library_layout)
        self.postgres_server_controller.recover_postgres_process()
        self.postgres_server_controller = None
        _remove_unpublished_library_stage(staging_library_layout)
        self.postgres_credential_store.remove_unpublished_credentials(library_root_path, pending_instance_id)

    def _publish_new_database(self) -> None:
        """Initialize a sibling, shut it down and publish without replacing any files."""
        library_root_path = self.library_storage_layout.library_root_path
        library_root_path.mkdir(exist_ok=True)
        staging_instance_uuid = uuid4()
        library_instance_identifier = str(staging_instance_uuid)
        staging_library_layout = LibraryStorageLayout(library_root_path, staging_instance_uuid)
        staging_library_layout.database_directory_path.mkdir()
        staging_library_layout.postgres_data_directory.mkdir()
        staging_library_layout.postgres_logs_directory.mkdir()
        staging_postgres_credentials = self.postgres_credential_store.create_postgres_credentials(
            library_instance_identifier, staging_library_layout.postgres_data_directory
        )
        self.postgres_server_controller = self._create_postgres_controller(staging_library_layout)
        self.postgres_credential_store.write_pending_record(library_root_path, library_instance_identifier)
        self.postgres_server_controller.initialize_postgres_cluster(staging_postgres_credentials.database_administrator_password)
        staging_postgres_process = self.postgres_server_controller.start_postgres_server()
        self.postgres_server_controller.initialize_postgres_database(staging_postgres_credentials)
        initialize_database_schema(
            PostgresConnectionSettings(
                staging_postgres_process.postgres_listener_port,
                staging_postgres_credentials.database_administrator_password,
                database_login_name="postgres",
                postgres_runtime_settings=self.postgres_runtime_settings,
            ),
            library_instance_identifier,
        )
        self._stop_owned_server()
        write_atomic_json(
            staging_library_layout.identity_document_path,
            {"instance_id": library_instance_identifier},
            should_replace_destination=False,
        )
        validate_library_postgres_layout(staging_library_layout, self.postgres_runtime_settings)
        if not can_initialize_library(self.library_storage_layout):
            raise ValueError("The target directory changed during initialization")
        rename_without_replacement(
            resolve_checked_path(staging_library_layout.database_directory_path),
            resolve_checked_path(self.library_storage_layout.database_directory_path),
        )
        self.postgres_credential_store.remove_pending_record(library_root_path)

    def open_library_database(self) -> tuple[str, PostgresConnectionSettings]:
        """Publish readiness only after application authentication succeeds.

        Returns:
            The library instance identifier and connection settings for the running database.
        """
        if self._library_root_lock is not None:
            raise RuntimeError("Already open")
        self._library_root_lock = acquire_library_lock(self.library_storage_layout)
        try:
            self._recover_interrupted_publication()
            if can_initialize_library(self.library_storage_layout):
                self._publish_new_database()
            library_instance_identifier = validate_library_postgres_layout(self.library_storage_layout, self.postgres_runtime_settings)
            postgres_library_credentials = self.postgres_credential_store.load_postgres_credentials(
                library_instance_identifier, self.library_storage_layout.postgres_data_directory
            )
            self.postgres_server_controller = self._create_postgres_controller(self.library_storage_layout)
            self.postgres_server_controller.recover_postgres_process()
            postgres_process_handle = self.postgres_server_controller.start_postgres_server()
            postgres_connection_settings = PostgresConnectionSettings(
                postgres_process_handle.postgres_listener_port,
                postgres_library_credentials.database_application_password,
                postgres_runtime_settings=self.postgres_runtime_settings,
            )
            validation_database_engine = create_database_engine(postgres_connection_settings, is_read_only=True)
            try:
                validate_database_schema(validation_database_engine, library_instance_identifier)
            finally:
                validation_database_engine.dispose()
            return library_instance_identifier, postgres_connection_settings
        except BaseException:
            self.close_library_database()
            raise

    def close_library_database(self) -> None:
        """Stop the owned PostgreSQL server and release the root lock after confirmed shutdown."""
        self._stop_owned_server()
        if self._library_root_lock:
            self._library_root_lock.release()
            self._library_root_lock = None
