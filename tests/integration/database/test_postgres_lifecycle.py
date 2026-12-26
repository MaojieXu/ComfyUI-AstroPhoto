"""Exercise real packaged PostgreSQL under ordinary inherited Windows permissions."""

import asyncio
import subprocess
from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import psutil
import psycopg
import pytest
from filelock import FileLock, Timeout

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS
from astrophoto.database.postgres import cluster as postgres_cluster_module
from astrophoto.database.postgres.cluster import PostgresServerController
from astrophoto.database.postgres.credentials import PostgresCredentialStore
from astrophoto.database.postgres.platform import resolve_postgres_tools
from astrophoto.services.environment.service import validate_library_replacement_root
from astrophoto.storage.library.postgres import LibraryPostgresManager, LibraryStorageLayout


def create_isolated_runtime(isolated_home_root, runtime_directory_name="isolated storage"):
    """Build an isolated root with a separate credential directory.

    Args:
        isolated_home_root: Inherited test directory that owns the library and credentials.
        runtime_directory_name: Directory name under the test root for library storage.

    Returns:
        A PostgreSQL library runtime with user-scoped credentials isolated in the test root.
    """
    return LibraryPostgresManager(
        LibraryStorageLayout(isolated_home_root / runtime_directory_name),
        PostgresCredentialStore(isolated_home_root / "credentials"),
    )


def assert_private_credentials(postgres_database_runtime, postgres_credential_record):
    """Neither stored records, repr nor PostgreSQL logs should expose a password.

    Args:
        postgres_database_runtime: Library runtime owning the credentials and log.
        postgres_credential_record: Credential values expected to remain private.
    """
    protected_credential_bytes = next(
        postgres_database_runtime.postgres_credential_store.credential_storage_directory.glob("*.dpapi")
    ).read_bytes()
    postgres_log_bytes = (postgres_database_runtime.library_storage_layout.postgres_logs_directory / "postgres.log").read_bytes()
    for database_password_text in (
        postgres_credential_record.database_administrator_password,
        postgres_credential_record.database_application_password,
    ):
        assert database_password_text not in repr(postgres_credential_record)
        assert database_password_text.encode() not in protected_credential_bytes
        assert database_password_text.encode() not in postgres_log_bytes


def test_auth_and_reopen(tmp_path):
    """Authenticate both real roles and verify a clean reopen."""
    postgres_database_runtime = create_isolated_runtime(tmp_path)
    library_instance_identity, _ = postgres_database_runtime.open_library_database()
    try:
        postgres_credential_record = postgres_database_runtime.postgres_credential_store.load_postgres_credentials(
            library_instance_identity,
            postgres_database_runtime.library_storage_layout.postgres_data_directory,
        )
        postgres_server_controller = postgres_database_runtime.postgres_server_controller
        assert postgres_server_controller.postgres_process_handle == postgres_server_controller.read_postgres_process_status()
        assert postgres_credential_record.database_administrator_password != postgres_credential_record.database_application_password
        assert_private_credentials(postgres_database_runtime, postgres_credential_record)
        with postgres_server_controller.connect_postgres_database(
            postgres_credential_record.database_administrator_password,
            is_administrator_login=True,
        ) as administrator_database_connection:
            assert administrator_database_connection.execute("SHOW listen_addresses").fetchone() == ("127.0.0.1",)
            assert administrator_database_connection.execute(
                "SELECT bool_and(auth_method='scram-sha-256') FROM pg_hba_file_rules"
            ).fetchone() == (True,)
            assert administrator_database_connection.execute("SHOW fsync").fetchone() == ("on",)
            assert administrator_database_connection.execute("SHOW synchronous_commit").fetchone() == ("on",)
        with postgres_server_controller.connect_postgres_database(
            postgres_credential_record.database_application_password
        ) as postgres_database_connection:
            assert postgres_database_connection.execute("SELECT current_user").fetchone() == ("astrophoto",)
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                postgres_database_connection.execute("CREATE DATABASE forbidden")
        for invalid_login_password in ("", "wrong"):
            with pytest.raises(psycopg.OperationalError):
                postgres_server_controller.connect_postgres_database(invalid_login_password)
        with pytest.raises(Timeout):
            create_isolated_runtime(tmp_path).open_library_database()
        with pytest.raises(RuntimeError):
            postgres_database_runtime.open_library_database()
    finally:
        postgres_database_runtime.close_library_database()
    assert postgres_server_controller.read_postgres_process_status() is None
    reopened_instance_id, _ = postgres_database_runtime.open_library_database()
    try:
        assert reopened_instance_id == library_instance_identity
    finally:
        postgres_database_runtime.close_library_database()


def test_host_lifecycle_and_offline_checks(tmp_path):
    """Exercise repeated host activation, offline selection and user-scoped credential failure."""
    library_storage_layout = LibraryStorageLayout(tmp_path / "library")
    host_runtime_application = AstroPhotoApplication(
        RuntimeAppSettings(library_root_path=library_storage_layout.library_root_path),
        is_trusted_local_host=True,
        library_services_factory=lambda database_service_instance, library_storage_layout: database_service_instance,
    )

    async def run_application_lifecycle():
        """Exercise normal application shutdown with business storage active."""
        await host_runtime_application.start_application_lifecycle()
        try:
            library_instance_identifier = host_runtime_application.library_storage_manager.library_instance_identifier
            assert library_instance_identifier
            launch_marker_path = library_storage_layout.postgres_data_directory.parent / "launch"
            initial_launch_token = launch_marker_path.read_bytes()
            await host_runtime_application.start_application_lifecycle()
            assert launch_marker_path.read_bytes() == initial_launch_token
            assert host_runtime_application.library_storage_manager.library_instance_identifier == library_instance_identifier
            assert host_runtime_application.library_storage_manager.library_lifecycle_status == "ready"
        finally:
            await host_runtime_application.close_application_lifecycle()
        return library_instance_identifier

    library_instance_identifier = asyncio.run(run_application_lifecycle())
    validate_library_replacement_root(tmp_path / "current", library_storage_layout.library_root_path)
    assert not (library_storage_layout.postgres_data_directory / "postmaster.pid").exists()
    postgres_credential_store = PostgresCredentialStore()
    postgres_database_runtime = LibraryPostgresManager(library_storage_layout, postgres_credential_store)
    credential_record_path = postgres_credential_store.credential_storage_directory / f"{library_instance_identifier}.dpapi"
    credential_record_path.write_bytes(b"corrupt")
    with pytest.raises(OSError):
        postgres_database_runtime.open_library_database()
    credential_record_path.unlink()
    with pytest.raises(FileNotFoundError):
        postgres_database_runtime.open_library_database()
    assert not (postgres_database_runtime.library_storage_layout.postgres_data_directory / "postmaster.pid").exists()


def test_port_collision_and_isolation(tmp_path, monkeypatch):
    """Force a port collision, then verify both servers remain isolated."""
    first_database_runtime = create_isolated_runtime(tmp_path, "first")
    second_database_runtime = create_isolated_runtime(tmp_path, "second")
    first_instance_id, _ = first_database_runtime.open_library_database()
    try:
        original_port_selector = postgres_cluster_module._select_postgres_listener_port
        occupied_listener_ports = [first_database_runtime.postgres_server_controller.postgres_process_handle.postgres_listener_port]

        def select_candidate_port(postgres_listener_host):
            """Force one real bind conflict before asking Windows again.

            Args:
                postgres_listener_host: Loopback host requested by the cluster.
            """
            return occupied_listener_ports.pop() if occupied_listener_ports else original_port_selector(postgres_listener_host)

        monkeypatch.setattr(
            postgres_cluster_module,
            "_select_postgres_listener_port",
            select_candidate_port,
        )
        second_instance_id, _ = second_database_runtime.open_library_database()
        try:
            assert not occupied_listener_ports
            assert (
                second_database_runtime.postgres_server_controller.postgres_process_handle.postgres_listener_port
                != first_database_runtime.postgres_server_controller.postgres_process_handle.postgres_listener_port
            )
            assert (
                second_database_runtime.postgres_server_controller.postgres_process_handle.postgres_process_identifier
                != first_database_runtime.postgres_server_controller.postgres_process_handle.postgres_process_identifier
            )
            assert first_instance_id != second_instance_id
        finally:
            second_database_runtime.close_library_database()
        assert (
            first_database_runtime.postgres_server_controller.read_postgres_process_status()
            == first_database_runtime.postgres_server_controller.postgres_process_handle
        )
    finally:
        first_database_runtime.close_library_database()


def test_orphan_recovery_and_foreign_identity(tmp_path):
    """Recover only a proven orphan and reject mismatched process identity."""
    postgres_database_runtime = create_isolated_runtime(tmp_path)
    postgres_database_runtime.open_library_database()
    orphan_server_controller = postgres_database_runtime.postgres_server_controller
    started_process_handle = orphan_server_controller.postgres_process_handle
    try:
        orphan_server_controller.postgres_process_handle = replace(
            started_process_handle,
            process_creation_time_seconds=started_process_handle.process_creation_time_seconds + 1,
        )
        with pytest.raises(RuntimeError, match="ownership"):
            postgres_database_runtime.close_library_database()
        with pytest.raises(Timeout):
            create_isolated_runtime(tmp_path).open_library_database()
        orphan_server_controller.postgres_process_handle = started_process_handle
        launch_marker_path = postgres_database_runtime.library_storage_layout.postgres_data_directory.parent / "launch"
        launch_marker_path.write_text(uuid4().hex, encoding="ascii")
        try:
            with pytest.raises(ValueError, match="Unrecognized"):
                orphan_server_controller.stop_postgres_server()
        finally:
            launch_marker_path.write_text(started_process_handle.postgres_launch_token, encoding="ascii")
        assert orphan_server_controller.read_postgres_process_status() == started_process_handle
        # Simulate loss of the host lock without stopping its actual postmaster.
        postgres_database_runtime._library_root_lock.release()
        recovered_database_runtime = create_isolated_runtime(tmp_path)
        recovered_database_runtime.open_library_database()
        try:
            assert (
                recovered_database_runtime.postgres_server_controller.postgres_process_handle.postgres_launch_token
                != started_process_handle.postgres_launch_token
            )
            assert (
                recovered_database_runtime.postgres_server_controller.read_postgres_process_status()
                == recovered_database_runtime.postgres_server_controller.postgres_process_handle
            )
        finally:
            recovered_database_runtime.close_library_database()
    finally:
        if orphan_server_controller.read_postgres_process_status() == started_process_handle:
            orphan_server_controller.postgres_process_handle = started_process_handle
            orphan_server_controller.stop_postgres_server()
        postgres_database_runtime._library_root_lock.release()


def test_failure_does_not_publish_or_replace(tmp_path, monkeypatch):
    """Verify failed initialization cleans staging without touching existing data."""
    postgres_database_runtime = create_isolated_runtime(tmp_path)

    def run_failing_bootstrap(postgres_server_controller, postgres_credential_record):
        """Force a failure after the first actual start.

        Args:
            postgres_server_controller: Running controller whose bootstrap fails.
            postgres_credential_record: Credentials generated for the staging cluster.
        """
        assert postgres_server_controller.read_postgres_process_status() == postgres_server_controller.postgres_process_handle
        raise RuntimeError("bootstrap failed")

    monkeypatch.setattr(
        PostgresServerController,
        "initialize_postgres_database",
        run_failing_bootstrap,
    )
    with pytest.raises(RuntimeError, match="bootstrap failed"):
        postgres_database_runtime.open_library_database()
    assert not postgres_database_runtime.library_storage_layout.database_directory_path.exists()
    assert not list(tmp_path.rglob("postmaster.pid"))
    existing_sentinel_path = postgres_database_runtime.library_storage_layout.library_root_path / "keep"
    existing_sentinel_path.write_bytes(b"existing")
    with pytest.raises(FileNotFoundError):
        postgres_database_runtime.open_library_database()
    assert existing_sentinel_path.read_bytes() == b"existing"
    assert not list(tmp_path.glob(".ap-init-*"))
    assert not list(postgres_database_runtime.postgres_credential_store.credential_storage_directory.glob("*.dpapi"))


@pytest.mark.parametrize("is_command_timed_out", [False, True])
def test_late_stop_completion(tmp_path, monkeypatch, is_command_timed_out):
    """Keep the lock until a late stop is confirmed, including a timed-out command."""
    postgres_database_runtime = create_isolated_runtime(tmp_path)
    postgres_database_runtime.open_library_database()
    postgres_server_controller = postgres_database_runtime.postgres_server_controller
    real_command_runner = postgres_cluster_module.run_postgres_command
    recorded_stop_commands = []

    def run_delayed_stop(stop_command_parts, command_timeout_seconds):
        """Model pg_ctl returning before server shutdown has finished.

        Args:
            stop_command_parts: Packaged pg_ctl command requested by the controller.
            command_timeout_seconds: Shutdown timeout requested by runtime settings.
        """
        assert stop_command_parts[-1] == "stop"
        if recorded_stop_commands:
            assert real_command_runner(stop_command_parts, command_timeout_seconds) == 0
        recorded_stop_commands.append(stop_command_parts)
        if is_command_timed_out:
            raise TimeoutError("PostgreSQL command timed out")
        return 1

    try:
        with monkeypatch.context() as temporary_patch_context:
            temporary_patch_context.setattr(
                postgres_cluster_module,
                "run_postgres_command",
                run_delayed_stop,
            )
            with pytest.raises(TimeoutError if is_command_timed_out else RuntimeError):
                postgres_database_runtime.close_library_database()
            with pytest.raises(Timeout):
                create_isolated_runtime(tmp_path).open_library_database()
            if is_command_timed_out:
                postgres_database_runtime.close_library_database()
            else:
                assert real_command_runner(recorded_stop_commands[0], RUNTIME_DEFAULT_POSTGRES_SETTINGS.shutdown_timeout_seconds) == 0
                postgres_database_runtime.close_library_database()
        assert postgres_server_controller.read_postgres_process_status() is None
        with FileLock(postgres_database_runtime.library_storage_layout.library_lock_path, timeout=0):
            assert postgres_database_runtime.postgres_server_controller is None
    finally:
        if postgres_database_runtime.is_library_locked:
            postgres_database_runtime.close_library_database()


def test_interrupted_stage_recovery(tmp_path, monkeypatch):
    """Recover a running staging server and retire only its recorded files."""
    postgres_database_runtime = create_isolated_runtime(tmp_path)
    launched_server_controllers = []
    original_initialize_database = PostgresServerController.initialize_postgres_database

    def run_interrupted_bootstrap(postgres_server_controller, postgres_credential_record):
        """Leave a running stage and persisted recovery record like a lost host.

        Args:
            postgres_server_controller: Controller that completed cluster bootstrap.
            postgres_credential_record: Credentials generated for the staging cluster.
        """
        original_initialize_database(postgres_server_controller, postgres_credential_record)
        launched_server_controllers.append(postgres_server_controller)
        raise InterruptedError

    with monkeypatch.context() as temporary_patch_context:
        temporary_patch_context.setattr(
            PostgresServerController,
            "initialize_postgres_database",
            run_interrupted_bootstrap,
        )
        temporary_patch_context.setattr(postgres_database_runtime, "close_library_database", lambda: None)
        with pytest.raises(InterruptedError):
            postgres_database_runtime.open_library_database()
    postgres_database_runtime._library_root_lock.release()
    orphan_server_controller = launched_server_controllers[0]
    replacement_database_runtime = create_isolated_runtime(tmp_path)
    try:
        assert orphan_server_controller.read_postgres_process_status() == orphan_server_controller.postgres_process_handle
        pending_publication_record = postgres_database_runtime.postgres_credential_store.read_pending_publication(
            postgres_database_runtime.library_storage_layout.library_root_path
        )
        assert pending_publication_record
        pending_instance_identifier = pending_publication_record.library_instance_id
        replacement_library_identity, _ = replacement_database_runtime.open_library_database()
        assert (
            replacement_library_identity != pending_instance_identifier
            and not orphan_server_controller.postgres_data_directory.parent.exists()
        )
        assert not (
            postgres_database_runtime.postgres_credential_store.credential_storage_directory / f"{pending_instance_identifier}.dpapi"
        ).exists()
        assert orphan_server_controller.read_postgres_process_status() is None
        assert (
            replacement_database_runtime.postgres_server_controller.read_postgres_process_status()
            == replacement_database_runtime.postgres_server_controller.postgres_process_handle
        )
        assert (
            postgres_database_runtime.postgres_credential_store.read_pending_publication(
                postgres_database_runtime.library_storage_layout.library_root_path
            )
            is None
        )
    finally:
        replacement_database_runtime.close_library_database()
        orphan_server_controller.stop_postgres_server()


@pytest.mark.parametrize("damage_scenario_kind", ["parent", "junction", "foreign_file", "replaced_after_stop"])
def test_staging_recovery_preserves_unowned_data(tmp_path, monkeypatch, damage_scenario_kind):
    """Refuse cleanup even when the original PostgreSQL subdirectory still exists."""
    import _winapi

    postgres_database_runtime = create_isolated_runtime(tmp_path)
    staging_instance_key = uuid4()
    staging_storage_layout = LibraryStorageLayout(
        postgres_database_runtime.library_storage_layout.library_root_path,
        staging_instance_key,
    )
    staging_storage_layout.postgres_data_directory.mkdir(parents=True)
    staging_storage_layout.postgres_logs_directory.mkdir()
    postgres_database_runtime.postgres_credential_store.create_postgres_credentials(
        str(staging_instance_key),
        staging_storage_layout.postgres_data_directory,
    )
    postgres_database_runtime.postgres_credential_store.write_pending_record(
        postgres_database_runtime.library_storage_layout.library_root_path,
        str(staging_instance_key),
    )
    outside_storage_root = tmp_path / "outside"
    outside_storage_root.mkdir()
    junction_link_path = staging_storage_layout.postgres_data_directory / "redirect"
    outside_sentinel_path = outside_storage_root / "keep"
    if damage_scenario_kind == "parent":
        saved_database_directory = staging_storage_layout.database_directory_path.rename(tmp_path / "original")
        staging_storage_layout.database_directory_path.mkdir()
        (saved_database_directory / "postgres").rename(staging_storage_layout.postgres_data_directory)
        staging_storage_layout.postgres_logs_directory.mkdir()
    elif damage_scenario_kind == "junction":
        _winapi.CreateJunction(str(outside_storage_root), str(junction_link_path))
    elif damage_scenario_kind == "foreign_file":
        outside_sentinel_path = staging_storage_layout.database_directory_path / "foreign"
    else:
        original_process_recovery = PostgresServerController.recover_postgres_process
        outside_sentinel_path = staging_storage_layout.postgres_data_directory / "keep"

        def replace_stopped_directory(postgres_server_controller):
            """Swap the cluster between the process check and cleanup.

            Args:
                postgres_server_controller: Controller bound to the original cluster.
            """
            original_process_recovery(postgres_server_controller)
            staging_storage_layout.postgres_data_directory.rename(tmp_path / "saved")
            staging_storage_layout.postgres_data_directory.mkdir()
            outside_sentinel_path.write_bytes(b"keep")

        monkeypatch.setattr(PostgresServerController, "recover_postgres_process", replace_stopped_directory)
    if damage_scenario_kind != "replaced_after_stop":
        outside_sentinel_path.write_bytes(b"keep")
    try:
        with pytest.raises(ValueError, match="binding mismatch|Links and reparse points|Unexpected staging contents"):
            postgres_database_runtime.open_library_database()
        assert staging_storage_layout.postgres_data_directory.is_dir() and outside_sentinel_path.read_bytes() == b"keep"
        pending_publication_record = postgres_database_runtime.postgres_credential_store.read_pending_publication(
            postgres_database_runtime.library_storage_layout.library_root_path
        )
        assert pending_publication_record and pending_publication_record.library_instance_id == str(staging_instance_key)
        assert not postgres_database_runtime.library_storage_layout.database_directory_path.exists()
    finally:
        if junction_link_path.is_junction():
            junction_link_path.rmdir()


def test_bootstrap_uses_private_pipe(tmp_path, monkeypatch):
    """Verify initialization passes the administrator password only through stdin."""
    postgres_server_controller = PostgresServerController(
        tmp_path,
        tmp_path,
        RUNTIME_DEFAULT_POSTGRES_SETTINGS,
        postgres_tool_paths_by_name=resolve_postgres_tools(("initdb",)),
    )
    administrator_password_value = uuid4().hex

    def capture_initialization_command(postgres_command_parts, **child_process_options):
        """Inspect the actual subprocess channels used for the password.

        Args:
            postgres_command_parts: Arguments visible in the process list.
            child_process_options: Child environment and standard input.
        """
        assert administrator_password_value not in str(postgres_command_parts)
        assert administrator_password_value not in str(child_process_options["env"])
        assert administrator_password_value.encode() in child_process_options["input"].splitlines()
        assert not list(tmp_path.iterdir())
        return subprocess.CompletedProcess(postgres_command_parts, 0)

    monkeypatch.setattr(subprocess, "run", capture_initialization_command)
    postgres_server_controller.initialize_postgres_cluster(administrator_password_value)


def test_unconfirmed_launch_holds_root_until_process_can_be_identified(tmp_path, monkeypatch):
    """An inaccessible live postmaster blocks another owner until shutdown can be verified."""
    postgres_database_runtime = create_isolated_runtime(tmp_path)
    try:
        with monkeypatch.context() as inspection_failure_patch:
            inspection_failure_patch.setattr(psutil.Process, "cmdline", Mock(side_effect=psutil.AccessDenied()))
            with pytest.raises(PermissionError):
                postgres_database_runtime.open_library_database()
            assert list(tmp_path.rglob("postmaster.pid"))
            with pytest.raises(Timeout):
                create_isolated_runtime(tmp_path).open_library_database()
    finally:
        postgres_database_runtime.close_library_database()
    assert not list(tmp_path.rglob("postmaster.pid"))
