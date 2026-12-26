"""Exercise library storage lifecycle, locking, recovery and request draining."""

import asyncio
import ctypes
import json
import os
from contextlib import ExitStack
from pathlib import Path
from threading import Event
from unittest.mock import patch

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
    observed_staging_modes = []

    def create_rejected_staging_directory(
        requested_directory_path: Path,
        requested_directory_mode=0o777,
        **keyword_creation_options,
    ):
        """Simulate a denied create without changing any real directory permissions.

        Args:
            requested_directory_path: Directory path requested by storage initialization.
            requested_directory_mode: Permission mode forwarded to the original creator.
            keyword_creation_options: Optional parent and existing-directory flags from the caller.
        """
        if requested_directory_path.parent == tmp_path and requested_directory_path.name.startswith(".ap-init-"):
            observed_staging_modes.append(requested_directory_mode)
            raise PermissionError
        original_mkdir_method(requested_directory_path, requested_directory_mode, **keyword_creation_options)

    with monkeypatch.context() as directory_patch_context:
        directory_patch_context.setattr(Path, "mkdir", create_rejected_staging_directory)
        failed_storage_application = build_test_application(library_root_path)
        failed_storage_application.library_storage_manager.open_library_storage()
        assert failed_storage_application.library_storage_manager.library_unavailable_reason == "PermissionError"
        assert observed_staging_modes == [0o777] and not list(library_root_path.iterdir())
        with FileLock(LibraryStorageLayout(library_root_path).library_lock_path, timeout=0):
            assert failed_storage_application.library_storage_manager.library_lifecycle_status == "unavailable"


@pytest.mark.parametrize("is_root_precreated", [True, False])
def test_exclusive_open_and_reopen(tmp_path, is_root_precreated):
    library_root_path = tmp_path / ".astrophoto"
    if is_root_precreated:
        library_root_path.mkdir()
    library_storage_layout = LibraryStorageLayout(library_root_path)
    library_storage_layout.library_lock_path.touch()

    async def verify_library_reopen():
        """Check exclusive ownership followed by a clean reopen."""
        async with run_test_application(build_test_application(library_root_path)) as initial_storage_application:
            library_instance_identifier = initial_storage_application.library_storage_manager.library_instance_identifier
            initial_runtime_id = initial_storage_application.application_runtime_context.application_runtime_identifier
            original_identity_bytes = library_storage_layout.identity_document_path.read_bytes()
            assert library_instance_identifier and json.loads(original_identity_bytes) == {"instance_id": library_instance_identifier}
            assert not (library_root_path / "config").exists()
            with (
                initial_storage_application.library_storage_manager.acquire_library_service_binding() as active_service_binding,
                active_service_binding.active_library_services.open_read_session() as active_database_session,
            ):
                assert active_database_session.get(LibraryIdentityRecord, 1).library_instance_id == library_instance_identifier
            async with run_test_application(build_test_application(library_root_path)) as contending_storage_application:
                assert contending_storage_application.library_storage_manager.library_unavailable_reason == "storage_in_use"
            assert original_identity_bytes == library_storage_layout.identity_document_path.read_bytes()
        async with run_test_application(build_test_application(library_root_path)) as reopened_storage_application:
            assert reopened_storage_application.library_storage_manager.library_instance_identifier == library_instance_identifier
            assert reopened_storage_application.application_runtime_context.application_runtime_identifier != initial_runtime_id

    asyncio.run(verify_library_reopen())


def test_database_from_another_root_is_not_adopted(tmp_path):
    async def verify_foreign_database_rejected():
        """Reject a library identity belonging to another root."""
        left_storage_application = build_test_application(tmp_path / "left")
        right_storage_application = build_test_application(tmp_path / "right")
        for started_storage_application in (left_storage_application, right_storage_application):
            async with run_test_application(started_storage_application):
                assert started_storage_application.library_storage_manager.library_lifecycle_status == "ready"
        library_storage_layout = left_storage_application.library_storage_manager.library_storage_layout
        foreign_library_layout = right_storage_application.library_storage_manager.library_storage_layout
        foreign_identity_bytes = foreign_library_layout.identity_document_path.read_bytes()
        library_storage_layout.identity_document_path.write_bytes(foreign_identity_bytes)
        failed_storage_application = build_test_application(library_storage_layout.library_root_path)
        async with run_test_application(failed_storage_application):
            assert failed_storage_application.library_storage_manager.library_lifecycle_status == "unavailable"
            assert not failed_storage_application.library_storage_manager.library_instance_identifier
            assert foreign_identity_bytes == library_storage_layout.identity_document_path.read_bytes()

    asyncio.run(verify_foreign_database_rejected())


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

    monkeypatch.setattr(postgres, "rename_without_replacement", create_competing_publication)

    async def verify_failed_publication_preserves_target():
        """Keep a competing database intact and expose no partial publication."""
        async with run_test_application(build_test_application(library_root_path)) as failed_storage_application:
            assert failed_storage_application.library_storage_manager.library_lifecycle_status == "unavailable"
            assert not (library_root_path / "logs").exists()
            if publication_failure_mode == "competing":
                assert (library_root_path / "database/original").read_bytes() == b"keep"
            else:
                assert not (library_root_path / "database").exists()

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
            assert not (await asyncio.wait({storage_close_task}, timeout=0.05))[0]
        finally:
            lease_release_event.set()
        await lease_worker_task
        with pytest.raises(asyncio.CancelledError):
            await storage_close_task
        await active_storage_application.close_application_lifecycle()
        async with run_test_application(build_test_application(tmp_path)) as reopened_storage_application:
            assert reopened_storage_application.library_storage_manager.library_lifecycle_status == "ready"

    asyncio.run(verify_cancelled_close_waits_for_lease_drain())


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
