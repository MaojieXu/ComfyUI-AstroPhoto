"""Exercise library storage lifecycle, locking, recovery and request draining."""

import asyncio
import ctypes
import json
import os
import subprocess
from contextlib import ExitStack
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from filelock import FileLock
from tests.support.application import LOCAL_AUTHENTICATION_HEADERS, run_test_application
from tests.support.http import create_route_test_client, send_http_test_request

from astrophoto.api.registry import build_http_routes
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.logging import get_module_logger
from astrophoto.database.connection.transactions import DatabaseTransactionManager
from astrophoto.database.models.identity import LibraryIdentityRecord
from astrophoto.database.postgres import platform as postgres_platform_module
from astrophoto.database.postgres.credentials import PostgresCredentialStore
from astrophoto.services.environment.service import validate_library_replacement_root
from astrophoto.storage.library import postgres
from astrophoto.storage.library.layout import LibraryStorageLayout, can_initialize_library


def build_test_application(library_root_path: Path) -> AstroPhotoApplication[DatabaseTransactionManager]:
    """Expose the transaction manager as this test host's active library service.

    Args:
        library_root_path: Temporary library root used by this integration test.
    """
    return AstroPhotoApplication(
        RuntimeAppSettings(library_root_path=library_root_path),
        is_trusted_local_host=True,
        library_services_factory=lambda database_transaction_manager, library_storage_layout: database_transaction_manager,
    )


def test_home_selection_ignores_write_predictions(tmp_path, monkeypatch):
    target_home_path = tmp_path / "other"

    def is_access_probe_available(*discarded_positional_arguments, **discarded_keyword_arguments) -> bool:
        """Report every filesystem access probe as unavailable without writing."""
        return False

    monkeypatch.setattr(os, "access", is_access_probe_available)
    validate_library_replacement_root(tmp_path / "current", target_home_path)
    assert not target_home_path.exists()
    target_home_path.mkdir()
    validate_library_replacement_root(tmp_path / "current", target_home_path)
    assert not list(target_home_path.iterdir())


def test_initialization_requires_private_settings_files(tmp_path):
    """Reject a settings directory, shared file or extra data before creating a database."""
    library_root_path = tmp_path / "library"
    library_storage_layout = LibraryStorageLayout(library_root_path)
    library_root_path.mkdir()
    assert can_initialize_library(library_storage_layout)
    preferences_file_path = library_root_path / "preferences.toml"
    preferences_file_path.touch()
    system_settings_path = library_root_path / "system.toml"
    system_settings_path.mkdir()
    assert not can_initialize_library(library_storage_layout)
    system_settings_path.rmdir()
    system_settings_path.write_bytes(b"# Local settings")
    assert can_initialize_library(library_storage_layout)
    shared_settings_path = tmp_path / "shared.toml"
    shared_settings_path.hardlink_to(system_settings_path)
    assert not can_initialize_library(library_storage_layout)
    shared_settings_path.unlink()
    assert can_initialize_library(library_storage_layout)
    (library_root_path / "unowned.fits").touch()
    assert not can_initialize_library(library_storage_layout)
    assert system_settings_path.read_bytes() == b"# Local settings"


def test_denied_stage_creation_releases_lock(tmp_path, monkeypatch):
    library_root_path = tmp_path / "library"
    original_mkdir_method = Path.mkdir

    def create_rejected_staging_directory(
        requested_directory_path: Path,
        *positional_creation_options,
        **keyword_creation_options,
    ):
        """Simulate a denied create without changing any real directory permissions.

        Args:
            requested_directory_path: Directory path requested by storage initialization.
            positional_creation_options: Additional directory creation arguments.
            keyword_creation_options: Optional parent and existing-directory flags from the caller.
        """
        if requested_directory_path.parent == tmp_path and requested_directory_path.name.startswith(".ap-init-"):
            raise PermissionError
        original_mkdir_method(requested_directory_path, *positional_creation_options, **keyword_creation_options)

    with monkeypatch.context() as directory_patch_context:
        directory_patch_context.setattr(Path, "mkdir", create_rejected_staging_directory)
        failed_storage_application = build_test_application(library_root_path)
        failed_storage_application.library_storage_manager.open_library_storage()
        assert failed_storage_application.library_storage_manager.library_unavailable_reason == "PermissionError"
        assert not list(library_root_path.iterdir())
        assert not list(tmp_path.glob(".ap-init-*"))
        with FileLock(LibraryStorageLayout(library_root_path).library_lock_path, timeout=0):
            assert failed_storage_application.library_storage_manager.library_lifecycle_status == "unavailable"


def resolve_server_tool(requested_tool_path):
    """Model a deployment with server executables but no initialization or archive tools.

    Args:
        requested_tool_path: Packaged executable requested by this operation.
    """
    if requested_tool_path.name in {"initdb.exe", "pg_dump.exe", "pg_restore.exe"}:
        raise FileNotFoundError(requested_tool_path.name)
    return requested_tool_path


@pytest.mark.parametrize("failure_source_name", ["package", "initdb", "pending", "timeout"])
def test_bootstrap_failure_keeps_host_available(tmp_path, monkeypatch, failure_source_name):
    """A missing dependency, failed registration or initdb timeout releases the root for retry."""
    library_root_path = tmp_path / "library"
    if failure_source_name == "package":
        monkeypatch.setattr(postgres_platform_module, "distribution", Mock(side_effect=PackageNotFoundError()))
    elif failure_source_name == "initdb":
        monkeypatch.setattr(postgres_platform_module, "resolve_checked_path", resolve_server_tool)
    elif failure_source_name == "pending":
        monkeypatch.setattr(PostgresCredentialStore, "write_pending_record", Mock(side_effect=PermissionError))
    else:
        monkeypatch.setattr(subprocess, "run", Mock(side_effect=subprocess.TimeoutExpired("initdb", 1)))

    async def verify_degraded_host():
        """Keep application operations available without admitting the failed library."""
        async with run_test_application(build_test_application(library_root_path)) as degraded_storage_application:
            with degraded_storage_application.request_application_operation() as is_operation_admitted:
                assert is_operation_admitted
            assert degraded_storage_application.library_storage_manager.library_lifecycle_status == "unavailable"
            with FileLock(LibraryStorageLayout(library_root_path).library_lock_path, timeout=0):
                assert not (library_root_path / "database").exists()

    asyncio.run(verify_degraded_host())
    postgres_credential_store = PostgresCredentialStore()
    if failure_source_name == "timeout":
        assert postgres_credential_store.read_pending_publication(library_root_path)
    else:
        assert not list(tmp_path.glob(".ap-init-*"))
        assert not list(postgres_credential_store.credential_storage_directory.glob("*.dpapi"))
        assert not postgres_credential_store.read_pending_publication(library_root_path)


def test_exclusive_open_and_reopen(tmp_path, monkeypatch):
    library_root_path = tmp_path / ".astrophoto"
    library_storage_layout = LibraryStorageLayout(library_root_path)
    library_storage_layout.library_lock_path.touch()

    async def verify_library_reopen():
        """Check exclusive ownership followed by a clean reopen."""
        async with run_test_application(build_test_application(library_root_path)) as initial_storage_application:
            library_instance_identifier = initial_storage_application.library_storage_manager.library_instance_identifier
            initial_runtime_id = initial_storage_application.application_runtime_context.application_runtime_identifier
            original_identity_bytes = library_storage_layout.identity_document_path.read_bytes()
            assert library_instance_identifier and json.loads(original_identity_bytes) == {"instance_id": library_instance_identifier}
            with (
                initial_storage_application.library_storage_manager.acquire_library_service_binding() as active_service_binding,
                active_service_binding.active_library_services.open_read_session() as active_database_session,
            ):
                assert active_database_session.get(LibraryIdentityRecord, 1).library_instance_id == library_instance_identifier
            async with run_test_application(build_test_application(library_root_path)) as contending_storage_application:
                assert contending_storage_application.library_storage_manager.library_unavailable_reason == "storage_in_use"
            assert original_identity_bytes == library_storage_layout.identity_document_path.read_bytes()
        monkeypatch.setattr(postgres_platform_module, "resolve_checked_path", resolve_server_tool)
        async with run_test_application(build_test_application(library_root_path)) as reopened_storage_application:
            assert reopened_storage_application.library_storage_manager.library_instance_identifier == library_instance_identifier
            assert reopened_storage_application.application_runtime_context.application_runtime_identifier != initial_runtime_id

    asyncio.run(verify_library_reopen())


def test_database_from_another_root_is_not_adopted(tmp_path):
    async def verify_foreign_database_rejected():
        """Reject a library identity belonging to another root."""
        left_storage_application = build_test_application(tmp_path / "left")
        async with run_test_application(left_storage_application):
            assert left_storage_application.library_storage_manager.library_lifecycle_status == "ready"
        library_storage_layout = left_storage_application.library_storage_manager.library_storage_layout
        foreign_library_layout = LibraryStorageLayout(tmp_path / "right")
        foreign_library_layout.postgres_data_directory.mkdir(parents=True)
        foreign_instance_id = str(uuid4())
        PostgresCredentialStore().create_postgres_credentials(foreign_instance_id, foreign_library_layout.postgres_data_directory)
        foreign_identity_bytes = json.dumps({"instance_id": foreign_instance_id}).encode()
        library_storage_layout.identity_document_path.write_bytes(foreign_identity_bytes)
        failed_storage_application = build_test_application(library_storage_layout.library_root_path)
        async with run_test_application(failed_storage_application):
            assert failed_storage_application.library_storage_manager.library_lifecycle_status == "unavailable"
            assert not failed_storage_application.library_storage_manager.library_instance_identifier
            assert foreign_identity_bytes == library_storage_layout.identity_document_path.read_bytes()

    asyncio.run(verify_foreign_database_rejected())


def test_new_database_transient_denial_publishes_same_cluster(tmp_path, monkeypatch):
    """Open the original cluster after one denied rename without running initialization again."""
    library_root_path = tmp_path / "data"
    library_storage_layout = LibraryStorageLayout(library_root_path)
    library_postgres_manager = postgres.LibraryPostgresManager(library_storage_layout, PostgresCredentialStore(tmp_path / "credentials"))
    publish_without_replacement = postgres.rename_without_replacement
    attempted_stage_paths = []

    def publish_after_denial(staging_directory_path, destination_directory_path):
        """Reject only the first rename while observing ownership of the stopped stage.

        Args:
            staging_directory_path: Initialized database awaiting publication.
            destination_directory_path: Final database location under the library root.
        """
        assert library_postgres_manager.is_library_locked
        assert not (staging_directory_path / "postgres" / "postmaster.pid").exists()
        attempted_stage_paths.append(staging_directory_path)
        if len(attempted_stage_paths) == 1:
            raise PermissionError(13, "Access denied", None, 5)
        publish_without_replacement(staging_directory_path, destination_directory_path)

    monkeypatch.setattr(postgres, "rename_without_replacement", publish_after_denial)
    try:
        opened_instance_id, _ = library_postgres_manager.open_library_database()
        assert 2 <= len(attempted_stage_paths) <= 6
        assert set(attempted_stage_paths) == {tmp_path / f".ap-init-{opened_instance_id}"}
        assert postgres.read_library_instance_id(library_storage_layout) == opened_instance_id
    finally:
        library_postgres_manager.close_library_database()


@pytest.mark.parametrize("database_publication_scenario", ["persistent", "competing", "replaced", "unrelated"])
def test_database_publication_failure_preserves_stage_and_target(tmp_path, monkeypatch, database_publication_scenario):
    """Bound retry delays and refuse to publish over changes made while waiting."""
    library_root_path = tmp_path / "data"
    library_root_path.mkdir()
    library_storage_layout = LibraryStorageLayout(library_root_path)
    library_postgres_manager = postgres.LibraryPostgresManager(library_storage_layout, PostgresCredentialStore(tmp_path / "credentials"))
    staging_library_layout = LibraryStorageLayout(library_root_path, uuid4())
    staged_cluster_path = staging_library_layout.postgres_data_directory
    (staged_cluster_path / "global").mkdir(parents=True)
    (staged_cluster_path / "global" / "pg_control").touch()
    (staged_cluster_path / "PG_VERSION").write_text(str(library_postgres_manager.postgres_runtime_settings.postgres_major_version))
    staging_library_layout.postgres_logs_directory.mkdir()
    staging_library_layout.identity_document_path.write_text(
        json.dumps({"instance_id": str(staging_library_layout.staging_instance_identifier)})
    )
    original_directory_binding = postgres.PostgresDirectoryBinding.capture_directory_binding(staged_cluster_path)
    publication_failure_error = OSError(13, "Publication failed", None, 112 if database_publication_scenario == "unrelated" else 5)
    publication_attempt_mock = Mock(side_effect=publication_failure_error)
    diagnostic_message_mock = Mock()
    observed_retry_delays = []

    def record_publication_wait(retry_delay_seconds):
        """Introduce a conflict during the simulated wait.

        Args:
            retry_delay_seconds: Delay requested by the database publisher.
        """
        observed_retry_delays.append(retry_delay_seconds)
        if database_publication_scenario == "competing":
            library_storage_layout.database_directory_path.mkdir()
        elif database_publication_scenario == "replaced":
            staged_cluster_path.rename(tmp_path / "original")
            staged_cluster_path.mkdir()

    monkeypatch.setattr(postgres, "sleep", record_publication_wait)
    monkeypatch.setattr(postgres, "rename_without_replacement", publication_attempt_mock)
    monkeypatch.setattr(postgres, "write_fallback_message", diagnostic_message_mock)
    if database_publication_scenario in ("competing", "replaced"):
        with pytest.raises(ValueError, match="target directory changed|Credential binding mismatch"):
            library_postgres_manager._publish_stopped_database(staging_library_layout, original_directory_binding)
        assert observed_retry_delays == [0.1]
    else:
        with pytest.raises(OSError) as raised_publication_error:
            library_postgres_manager._publish_stopped_database(staging_library_layout, original_directory_binding)
        assert raised_publication_error.value is publication_failure_error
        assert observed_retry_delays == ([0.1, 0.2, 0.4, 0.8, 1.6] if database_publication_scenario == "persistent" else [])
        diagnostic_message_mock.assert_called_once_with(
            f"stage=publish_new_database winerror={publication_failure_error.winerror} attempts={len(observed_retry_delays) + 1}"
        )
    assert publication_attempt_mock.call_count == (6 if database_publication_scenario == "persistent" else 1)
    assert staging_library_layout.identity_document_path.is_file()
    assert library_storage_layout.database_directory_path.exists() == (database_publication_scenario == "competing")


@pytest.mark.parametrize("publication_failure_mode", ["competing", "denied"])
def test_failed_publication_never_overwrites(tmp_path, monkeypatch, publication_failure_mode):
    library_root_path = tmp_path / "data"
    publish_without_replacement = postgres.rename_without_replacement

    def create_competing_publication(staging_directory_path: Path, destination_directory_path: Path):
        """Inject a competing destination or permission failure before publication.

        Args:
            staging_directory_path: Published staging directory produced by the library.
            destination_directory_path: Final database directory requested by publication.
        """
        if publication_failure_mode == "denied":
            raise PermissionError
        destination_directory_path.mkdir()
        (destination_directory_path / "original").write_bytes(b"keep")
        publish_without_replacement(staging_directory_path, destination_directory_path)

    async def verify_failed_publication_preserves_target():
        """Keep a competing database intact and expose no partial publication."""
        with monkeypatch.context() as publication_failure_patch:
            publication_failure_patch.setattr(postgres, "rename_without_replacement", create_competing_publication)
            async with run_test_application(build_test_application(library_root_path)) as failed_storage_application:
                assert failed_storage_application.library_storage_manager.library_lifecycle_status == "unavailable"
                assert not (library_root_path / "logs").exists()
                assert PostgresCredentialStore().read_pending_publication(library_root_path)
                assert list(tmp_path.glob(".ap-init-*"))
        async with run_test_application(build_test_application(library_root_path)) as retried_storage_application:
            if publication_failure_mode == "competing":
                assert retried_storage_application.library_storage_manager.library_lifecycle_status == "unavailable"
                assert (library_root_path / "database/original").read_bytes() == b"keep"
            else:
                assert retried_storage_application.library_storage_manager.library_lifecycle_status == "ready"
                assert not PostgresCredentialStore().read_pending_publication(library_root_path)

    asyncio.run(verify_failed_publication_preserves_target())


def test_mapping_rejected_before_root_creation(tmp_path, monkeypatch):
    remote_drive_type = 4
    monkeypatch.setattr(ctypes.windll.kernel32, "GetDriveTypeW", lambda _: remote_drive_type)
    mapped_storage_layout = LibraryStorageLayout(tmp_path / "root")
    with patch.object(Path, "lstat", side_effect=AssertionError("Probed mapped drive")), pytest.raises(ValueError, match="local volume"):
        mapped_storage_layout.validate_library_storage_volume()
    assert not list(tmp_path.iterdir())


def test_lease_drains_before_release_even_when_close_cancelled(tmp_path):
    async def verify_cancelled_close_waits_for_lease_drain():
        """Keep shutdown pending until an admitted lease exits and surfaces cancellation."""
        active_storage_application = build_test_application(tmp_path)
        await active_storage_application.start_application_lifecycle()
        lease_entered_event, lease_release_event = Event(), Event()

        def acquire_and_hold_library_lease():
            """Hold one admitted lease until the test releases it."""
            with active_storage_application.library_storage_manager.acquire_library_service_binding() as active_service_binding:
                lease_entered_event.set()
                assert lease_release_event.wait(5)
                with active_service_binding.active_library_services.open_read_session() as active_database_session:
                    assert active_database_session.get(LibraryIdentityRecord, 1)

        lease_worker_task = asyncio.create_task(asyncio.to_thread(acquire_and_hold_library_lease))
        assert await asyncio.to_thread(lease_entered_event.wait, 3)
        storage_close_task = asyncio.create_task(active_storage_application.close_application_lifecycle())
        try:
            await asyncio.sleep(0)
            with pytest.raises(AstroPhotoError):
                with active_storage_application.library_storage_manager.acquire_library_service_binding():
                    pytest.fail("Acquired during shutdown")
            async with run_test_application(build_test_application(tmp_path)) as contending_storage_application:
                assert contending_storage_application.library_storage_manager.library_unavailable_reason == "storage_in_use"
            storage_close_task.cancel()
            await asyncio.sleep(0)
            assert not storage_close_task.done()
        finally:
            lease_release_event.set()
        await lease_worker_task
        with pytest.raises(asyncio.CancelledError):
            await storage_close_task
        assert active_storage_application.library_storage_manager.library_lifecycle_status == "closed"
        async with run_test_application(build_test_application(tmp_path)) as reopened_storage_application:
            assert reopened_storage_application.library_storage_manager.library_lifecycle_status == "ready"

    asyncio.run(verify_cancelled_close_waits_for_lease_drain())


@pytest.mark.usefixtures("runtime_without_database")
def test_two_library_leases_wait_for_both_releases_before_close(tmp_path):
    async def verify_two_lease_drain():
        """Keep storage close pending until both admitted library leases exit."""
        active_storage_application = build_test_application(tmp_path)
        await active_storage_application.start_application_lifecycle()
        active_library_storage = active_storage_application.library_storage_manager
        lease_drain_task = None
        try:
            with ExitStack() as first_lease_stack:
                first_lease_stack.enter_context(active_library_storage.acquire_library_service_binding())
                with active_library_storage.acquire_library_service_binding():
                    active_library_storage.stop_accepting_library_requests()
                    assert active_library_storage.read_library_storage_snapshot() == ("closing", None, None)
                    with active_library_storage.request_library_service_binding() as withdrawn_service_binding:
                        assert withdrawn_service_binding is None
                    cancelled_waiter_task = asyncio.create_task(active_library_storage.wait_for_active_library_leases())
                    await asyncio.sleep(0)
                    cancelled_waiter_task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await cancelled_waiter_task
                    active_library_storage.stop_accepting_library_requests()
                    lease_drain_task = asyncio.create_task(active_library_storage.wait_for_active_library_leases())
                    await asyncio.sleep(0)
                    assert not lease_drain_task.done()
                    first_lease_stack.close()
                    await asyncio.sleep(0)
                    assert not lease_drain_task.done()
            await asyncio.wait_for(lease_drain_task, timeout=5)
            assert lease_drain_task.done()
        finally:
            if lease_drain_task is not None and not lease_drain_task.done():
                lease_drain_task.cancel()
                await asyncio.gather(lease_drain_task, return_exceptions=True)
            await active_storage_application.close_application_lifecycle()

    asyncio.run(verify_two_lease_drain())


def test_log_failure_preserves_valid_database(tmp_path, capsys):
    async def verify_log_failure_preserves_database():
        """Degrade file logging without losing database readiness or leaking private errors."""
        async with run_test_application(build_test_application(tmp_path)) as first_storage_application:
            library_instance_identifier = first_storage_application.library_storage_manager.library_instance_identifier
            assert library_instance_identifier
        runtime_log_directory_path = tmp_path / "logs"
        runtime_log_directory_path.rename(tmp_path / "saved")
        runtime_log_directory_path.touch()
        async with run_test_application(build_test_application(tmp_path)) as degraded_storage_application:
            assert degraded_storage_application.library_storage_manager.library_instance_identifier == library_instance_identifier
            with degraded_storage_application.request_application_operation() as is_operation_admitted:
                assert is_operation_admitted
            degraded_storage_logger = get_module_logger("test.degraded")
            degraded_storage_logger.error("test.disk_unavailable", error=OSError("private-message"))
            fallback_log_output = capsys.readouterr().err
            assert "test.disk_unavailable" in fallback_log_output
            assert degraded_storage_application.application_runtime_context.application_runtime_identifier in fallback_log_output
            assert "private-message" not in fallback_log_output
        degraded_storage_logger.error("test.after_close")
        assert "test.after_close" not in capsys.readouterr().err
        assert runtime_log_directory_path.read_bytes() == b""

    asyncio.run(verify_log_failure_preserves_database())


async def _verify_blocked_library_open(library_storage_layout: LibraryStorageLayout) -> None:
    """Check that an unsafe root or sibling lock prevents binding any library services.

    Args:
        library_storage_layout: Test library containing the unsafe entry.
    """
    async with run_test_application(build_test_application(library_storage_layout.library_root_path)) as blocked_storage_application:
        assert blocked_storage_application.library_storage_manager.library_lifecycle_status == "unavailable"
        assert blocked_storage_application.library_storage_manager.library_instance_identifier is None


def test_foreign_lock_file_is_preserved(tmp_path):
    library_storage_layout = LibraryStorageLayout(tmp_path / "data")
    library_storage_layout.library_lock_path.write_bytes(b"foreign")
    asyncio.run(_verify_blocked_library_open(library_storage_layout))
    assert library_storage_layout.library_lock_path.read_bytes() == b"foreign"
    assert not library_storage_layout.library_root_path.exists()


@pytest.mark.parametrize("layout_path_attribute", ["library_root_path", "library_lock_path"])
def test_junction_cannot_redirect_open(tmp_path, layout_path_attribute):
    import _winapi

    library_storage_layout = LibraryStorageLayout(tmp_path / "managed")
    outside_directory_path = tmp_path / "outside"
    outside_directory_path.mkdir()
    junction_link_path = getattr(library_storage_layout, layout_path_attribute)
    _winapi.CreateJunction(str(outside_directory_path), str(junction_link_path))
    try:
        asyncio.run(_verify_blocked_library_open(library_storage_layout))
        assert not list(outside_directory_path.iterdir())
    finally:
        junction_link_path.rmdir()


@pytest.mark.usefixtures("runtime_without_database")
def test_cancelled_shutdown_waits_for_admitted_operation(tmp_path):
    async def verify_cancelled_shutdown_drain():
        """Keep cancellation pending until an admitted application operation exits."""
        active_storage_application = build_test_application(tmp_path)
        await active_storage_application.start_application_lifecycle()
        with active_storage_application.request_application_operation() as is_operation_admitted:
            assert is_operation_admitted
            storage_close_task = asyncio.create_task(active_storage_application.close_application_lifecycle())
            await asyncio.sleep(0)
            storage_close_task.cancel()
            await asyncio.sleep(0)
            assert not storage_close_task.done()
        with pytest.raises(asyncio.CancelledError):
            await storage_close_task
        assert active_storage_application.library_storage_manager.library_lifecycle_status == "closed"

    asyncio.run(verify_cancelled_shutdown_drain())


def test_invalid_version_degrades_storage_without_repair(tmp_path):
    async def verify_invalid_version_degradation():
        """Reject an unsupported library version without modifying it."""
        async with run_test_application(build_test_application(tmp_path)) as initial_storage_application:
            library_storage_layout = initial_storage_application.library_storage_manager.library_storage_layout
            postgres_version_path = library_storage_layout.postgres_data_directory / "PG_VERSION"
        postgres_version_path.write_bytes(b"invalid")
        async with run_test_application(build_test_application(tmp_path)) as degraded_storage_application:
            async with create_route_test_client(
                *build_http_routes(degraded_storage_application),
                application_runtime_context=degraded_storage_application.application_runtime_context,
            ) as storage_http_client:
                status_response_payload = await send_http_test_request(storage_http_client, LOCAL_AUTHENTICATION_HEADERS, "GET", "/status")
                assert status_response_payload["status"] == "degraded" and status_response_payload["storage"]["status"] == "unavailable"
            with FileLock(library_storage_layout.library_lock_path, timeout=0):
                assert postgres_version_path.read_bytes() == b"invalid"

    asyncio.run(verify_invalid_version_degradation())
