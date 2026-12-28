"""Own the PostgreSQL instance and validate the application schema before publication."""

from contextlib import ExitStack
from pathlib import Path
from time import sleep
from uuid import UUID, uuid4

from filelock import FileLock
from sqlalchemy import Engine

from ...core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS, RuntimePostgresSettings
from ...core.filesystem import local_filesystem_driver
from ...core.filesystem.operations import (
    read_bounded_file,
    read_json_document,
    remove_directory_tree_without_links,
    rename_without_replacement,
    write_atomic_json,
)
from ...core.filesystem.paths import resolve_checked_path
from ...core.logging import write_fallback_message
from ...database.connection.engine import PostgresConnectionSettings, create_database_engine
from ...database.connection.schema import initialize_database_schema, validate_database_schema
from ...database.postgres.cluster import PostgresServerController
from ...database.postgres.credentials import PostgresCredentialStore, PostgresDirectoryBinding, read_directory_identity
from ...database.postgres.platform import POSTGRES_INITIALIZATION_TOOLS, POSTGRES_SERVER_TOOLS, resolve_postgres_tools
from ...database.postgres.recovery import VerifiedRestoreSource, restore_staging_catalog
from .layout import LibraryStorageLayout, acquire_library_lock, can_initialize_library

LIBRARY_IDENTITY_MAX_BYTES = 1024
_MAX_POSTGRES_VERSION_BYTES = 32
_PUBLICATION_RETRY_DELAYS_SECONDS = (0.1, 0.2, 0.4, 0.8, 1.6)
_WINDOWS_ACCESS_DENIED = 5
_ALLOWED_STAGING_NAMES = frozenset({"postgres", "logs", "launch", "identity.json", "restore.pending"})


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
        library_storage_layout: Database files on an already checked local volume.
        postgres_runtime_settings: Runtime settings providing the expected PostgreSQL major version.

    Returns:
        The validated library instance identifier.
    """
    library_instance_identifier = read_library_instance_id(library_storage_layout)
    postgres_version_path = resolve_checked_path(library_storage_layout.postgres_data_directory / "PG_VERSION")
    postgres_control_path = resolve_checked_path(library_storage_layout.postgres_data_directory / "global" / "pg_control")
    if not resolve_checked_path(library_storage_layout.postgres_logs_directory).is_dir() or not postgres_control_path.is_file():
        raise ValueError("Invalid PostgreSQL layout")
    if (
        read_bounded_file(postgres_version_path, _MAX_POSTGRES_VERSION_BYTES).strip()
        != str(postgres_runtime_settings.postgres_major_version).encode()
    ):
        raise ValueError("Unsupported PostgreSQL version")
    return library_instance_identifier


def _remove_empty_directory(created_directory_path: Path, created_directory_identity: tuple[int, int]) -> None:
    """Roll back an empty directory only while it still belongs to this attempt.

    Args:
        created_directory_path: Directory created before pending registration.
        created_directory_identity: Physical identity recorded at creation.
    """
    if read_directory_identity(created_directory_path) != created_directory_identity:
        raise ValueError("Staging directory changed")
    created_directory_path.rmdir()


def _remove_unpublished_library_stage(
    staging_library_layout: LibraryStorageLayout,
    discarded_stage_binding: PostgresDirectoryBinding,
    *,
    is_cleanup_resuming: bool,
) -> None:
    """Remove one stopped, identity-bound staging tree without links.

    Args:
        staging_library_layout: Staging layout whose database directory is unpublished.
        discarded_stage_binding: Original directory identities recorded before stopping PostgreSQL.
        is_cleanup_resuming: A prior attempt already confirmed shutdown and began removal.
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
    discarded_stage_binding.verify_directory_binding(
        staging_library_layout.postgres_data_directory, is_cleanup_resuming=is_cleanup_resuming
    )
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
        self.database_read_engine: Engine | None = None
        self._library_root_lock: FileLock | None = None

    @property
    def is_library_locked(self) -> bool:
        """Signal that the database still owns resources after an unsuccessful open."""
        return self._library_root_lock is not None

    def _create_postgres_controller(
        self, target_library_layout: LibraryStorageLayout, postgres_tool_paths_by_name: dict[str, Path]
    ) -> PostgresServerController:
        """Bind a new server controller to one stage or published database.

        Args:
            target_library_layout: Layout supplying both the data and log directories.
            postgres_tool_paths_by_name: Tools checked for this operation.
        """
        return PostgresServerController(
            target_library_layout.postgres_data_directory,
            target_library_layout.postgres_logs_directory,
            self.postgres_runtime_settings,
            postgres_tool_paths_by_name=postgres_tool_paths_by_name,
        )

    def _stop_owned_server(self) -> None:
        """Keep the controller and root lock available for retry if shutdown is unconfirmed."""
        if self.postgres_server_controller is not None:
            self.postgres_server_controller.stop_postgres_server()
            self.postgres_server_controller = None

    def _recover_interrupted_publication(self) -> str | None:
        """Retire a stopped stage or defer verification of a possible publication to the normal open."""
        library_root_path = self.library_storage_layout.library_root_path
        pending_library_publication = self.postgres_credential_store.read_pending_publication(library_root_path)
        if pending_library_publication is None:
            return None
        pending_instance_id = pending_library_publication.library_instance_id
        staging_library_layout = LibraryStorageLayout(library_root_path, UUID(pending_instance_id))
        discarded_stage_binding = pending_library_publication.discarded_stage_binding
        has_staging_directory = resolve_checked_path(staging_library_layout.database_directory_path).exists()
        if not has_staging_directory and discarded_stage_binding is None:
            # A missing stage alone never authorizes deleting credentials or creating an empty replacement.
            return pending_instance_id
        if resolve_checked_path(self.library_storage_layout.database_directory_path).exists():
            raise ValueError("Conflicting publication targets")
        if has_staging_directory:
            is_cleanup_resuming = discarded_stage_binding is not None
            if discarded_stage_binding is None:
                staging_postgres_credentials = self.postgres_credential_store.load_postgres_credentials(
                    pending_instance_id, staging_library_layout.postgres_data_directory
                )
                discarded_stage_binding = staging_postgres_credentials.postgres_directory_binding
                self.postgres_server_controller = self._create_postgres_controller(
                    staging_library_layout, resolve_postgres_tools(POSTGRES_SERVER_TOOLS)
                )
                self.postgres_server_controller.recover_postgres_process()
                self.postgres_server_controller = None
                discarded_stage_binding.verify_directory_binding(staging_library_layout.postgres_data_directory)
                self.postgres_credential_store.write_pending_record(
                    library_root_path, pending_instance_id, discarded_stage_binding=discarded_stage_binding
                )
            elif resolve_checked_path(staging_library_layout.postgres_data_directory / "postmaster.pid").exists():
                raise ValueError("Cannot resume cleanup with a PostgreSQL PID file")
            _remove_unpublished_library_stage(staging_library_layout, discarded_stage_binding, is_cleanup_resuming=is_cleanup_resuming)
        self.postgres_credential_store.remove_unpublished_credentials(pending_instance_id, discarded_stage_binding)
        self.postgres_credential_store.remove_pending_record(library_root_path)
        return None

    def _publish_new_database(
        self, postgres_tool_paths_by_name: dict[str, Path], verified_restore_source: VerifiedRestoreSource | None = None
    ) -> str:
        """Initialize a sibling, shut it down and publish without replacing any files.

        Args:
            postgres_tool_paths_by_name: Initialization and server tools checked before creating a stage.
            verified_restore_source: Optional trusted database dump for an empty new library.
        """
        library_root_path = self.library_storage_layout.library_root_path
        library_root_path.mkdir(exist_ok=True)
        staging_instance_uuid = uuid4()
        library_instance_identifier = str(staging_instance_uuid)
        staging_library_layout = LibraryStorageLayout(library_root_path, staging_instance_uuid)
        with ExitStack() as preparation_cleanup_stack:
            for staging_directory_path in (
                staging_library_layout.database_directory_path,
                staging_library_layout.postgres_data_directory,
                staging_library_layout.postgres_logs_directory,
            ):
                staging_directory_path.mkdir()
                preparation_cleanup_stack.callback(
                    _remove_empty_directory, staging_directory_path, read_directory_identity(staging_directory_path)
                )
            self.postgres_server_controller = self._create_postgres_controller(staging_library_layout, postgres_tool_paths_by_name)
            staging_postgres_credentials = self.postgres_credential_store.create_postgres_credentials(
                library_instance_identifier, staging_library_layout.postgres_data_directory
            )
            preparation_cleanup_stack.callback(
                self.postgres_credential_store.remove_unpublished_credentials,
                library_instance_identifier,
                staging_postgres_credentials.postgres_directory_binding,
            )
            self.postgres_credential_store.write_pending_record(library_root_path, library_instance_identifier)
            preparation_cleanup_stack.pop_all()
        self.postgres_server_controller.initialize_postgres_cluster(staging_postgres_credentials.database_administrator_password)
        staging_postgres_process = self.postgres_server_controller.start_postgres_server()
        self.postgres_server_controller.initialize_postgres_database(
            staging_postgres_credentials, is_recovery_target=verified_restore_source is not None
        )
        database_admin_settings = PostgresConnectionSettings(
            staging_postgres_process.postgres_listener_port,
            staging_postgres_credentials.database_administrator_password,
            database_login_name="postgres",
            target_database_name="astrophoto_recovery" if verified_restore_source else "astrophoto",
            postgres_runtime_settings=self.postgres_runtime_settings,
        )
        if verified_restore_source:
            restore_staging_catalog(verified_restore_source, database_admin_settings, library_instance_identifier)
            with self.postgres_server_controller.connect_postgres_database(
                staging_postgres_credentials.database_administrator_password, is_administrator_login=True
            ) as staging_admin_connection:
                staging_admin_connection.execute("ALTER DATABASE astrophoto_recovery RENAME TO astrophoto")
        else:
            initialize_database_schema(database_admin_settings, library_instance_identifier)
        self._stop_owned_server()
        write_atomic_json(
            staging_library_layout.identity_document_path,
            {"instance_id": library_instance_identifier},
            should_replace_destination=False,
        )
        if verified_restore_source:
            write_atomic_json(
                staging_library_layout.database_directory_path / "restore.pending",
                {"target": library_instance_identifier},
                should_replace_destination=False,
            )
        self._publish_stopped_database(staging_library_layout, staging_postgres_credentials.postgres_directory_binding)
        return library_instance_identifier

    def _publish_stopped_database(
        self, staging_library_layout: LibraryStorageLayout, original_directory_binding: PostgresDirectoryBinding
    ) -> None:
        """Publish a freshly stopped cluster under the caller's exclusive library lock.

        Args:
            staging_library_layout: Private stage identified before cluster creation.
            original_directory_binding: Physical identities recorded before starting PostgreSQL.
        """
        for publication_attempt_index, retry_delay_seconds in enumerate((0.0, *_PUBLICATION_RETRY_DELAYS_SECONDS)):
            if retry_delay_seconds:
                sleep(retry_delay_seconds)
            original_directory_binding.verify_directory_binding(staging_library_layout.postgres_data_directory)
            if validate_library_postgres_layout(staging_library_layout, self.postgres_runtime_settings) != str(
                staging_library_layout.staging_instance_identifier
            ):
                raise ValueError("Unexpected staging identity")
            if not can_initialize_library(self.library_storage_layout):
                raise ValueError("The target directory changed during initialization")
            staging_directory_path = resolve_checked_path(staging_library_layout.database_directory_path)
            destination_directory_path = resolve_checked_path(self.library_storage_layout.database_directory_path)
            try:
                rename_without_replacement(staging_directory_path, destination_directory_path)
                return
            except OSError as database_publication_error:
                windows_error_code = getattr(database_publication_error, "winerror", None)
                if publication_attempt_index == len(_PUBLICATION_RETRY_DELAYS_SECONDS) or not (
                    windows_error_code == _WINDOWS_ACCESS_DENIED
                    or local_filesystem_driver.is_transient_sharing_error(database_publication_error)
                ):
                    write_fallback_message(
                        f"stage=publish_new_database winerror={windows_error_code} attempts={publication_attempt_index + 1}"
                    )
                    raise

    def open_library_database(
        self, *, verified_restore_source: VerifiedRestoreSource | None = None, recovery_target_id: str | None = None
    ) -> tuple[str, PostgresConnectionSettings]:
        """Publish readiness only after application authentication succeeds.

        Args:
            verified_restore_source: Restore only when the chosen root is new and empty.
            recovery_target_id: Allow a final independent verification of this unpublished recovery target.

        Returns:
            The library instance identifier and connection settings for the running database.
        """
        if self._library_root_lock is not None:
            raise RuntimeError("Already open")
        self._library_root_lock = acquire_library_lock(self.library_storage_layout)
        try:
            if verified_restore_source and (
                any(self.library_storage_layout.library_root_path.iterdir())
                or self.postgres_credential_store.read_pending_publication(self.library_storage_layout.library_root_path)
            ):
                raise FileExistsError("Recovery requires an empty directory")
            pending_instance_id = self._recover_interrupted_publication()
            should_initialize_library = pending_instance_id is None and can_initialize_library(self.library_storage_layout)
            postgres_tool_paths_by_name = resolve_postgres_tools(
                POSTGRES_INITIALIZATION_TOOLS if should_initialize_library else POSTGRES_SERVER_TOOLS
            )
            if should_initialize_library:
                pending_instance_id = self._publish_new_database(postgres_tool_paths_by_name, verified_restore_source)
            library_instance_identifier = validate_library_postgres_layout(self.library_storage_layout, self.postgres_runtime_settings)
            restore_marker_path = resolve_checked_path(self.library_storage_layout.database_directory_path / "restore.pending")
            if restore_marker_path.exists() and not verified_restore_source and recovery_target_id != library_instance_identifier:
                raise ValueError("Restore has not been verified")
            if pending_instance_id is not None and pending_instance_id != library_instance_identifier:
                raise ValueError("Unexpected published identity")
            postgres_library_credentials = self.postgres_credential_store.load_postgres_credentials(
                library_instance_identifier, self.library_storage_layout.postgres_data_directory
            )
            self.postgres_server_controller = self._create_postgres_controller(self.library_storage_layout, postgres_tool_paths_by_name)
            postgres_process_handle = self.postgres_server_controller.start_postgres_server(should_recover_orphan=True)
            postgres_connection_settings = PostgresConnectionSettings(
                postgres_process_handle.postgres_listener_port,
                postgres_library_credentials.database_application_password,
                postgres_runtime_settings=self.postgres_runtime_settings,
            )
            self.database_read_engine = create_database_engine(postgres_connection_settings, is_read_only=True)
            validate_database_schema(self.database_read_engine, library_instance_identifier)
            if pending_instance_id is not None:
                self.postgres_credential_store.remove_pending_record(self.library_storage_layout.library_root_path)
            return library_instance_identifier, postgres_connection_settings
        except BaseException:
            self.close_library_database()
            raise

    def close_library_database(self) -> None:
        """Stop the owned PostgreSQL server and release the root lock after confirmed shutdown."""
        if self.database_read_engine is not None:
            self.database_read_engine.dispose()
            self.database_read_engine = None
        self._stop_owned_server()
        if self._library_root_lock:
            self._library_root_lock.release()
            self._library_root_lock = None
