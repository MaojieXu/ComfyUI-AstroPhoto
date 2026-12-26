"""Exercise bound services, operation draining, upload cleanup, and shutdown retry."""

import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import uuid4

import pytest
from filelock import FileLock, Timeout
from tests.support.http import create_route_test_client
from tests.support.logging import read_session_snapshot
from tests.support.media import create_asset_file
from tests.support.probe import IsolatedProbeService, ProbeRecordOutput

from astrophoto.api.middleware.security import (
    INSTANCE_IDENTIFIER_HEADER,
    RequestAccessPolicy,
)
from astrophoto.api.router import HTTP_API_BASE_PATH, JsonHttpRouteDefinition
from astrophoto.core.concurrency import run_blocking_work
from astrophoto.database.models.assets import MediaAssetRecord
from astrophoto.services.assets.rename import AssetRenameTransaction
from astrophoto.storage.media import uploads as media_upload_module


def test_http_uses_bound_service_and_rejects_wrong_target(host_application_factory):
    async def run_bound_service_scenario():
        """Verify HTTP routes use the bound library service and target identity."""
        host_application_instance = host_application_factory(library_services_factory=IsolatedProbeService)
        await host_application_instance.start_application_lifecycle()
        observed_service_bindings = []

        def process_bound_probe_update(request_handling_context, request_call_record):
            """Update the probe through the request-bound library services.

            Args:
                request_handling_context: Request context carrying the storage scope.
                request_call_record: Parsed request call record supplied by the router.

            Returns:
                Updated probe record from the bound library service.
            """
            observed_service_bindings.append(request_handling_context.active_storage_binding.active_library_services)
            return request_handling_context.active_storage_binding.active_library_services.update_probe_record(
                "after",
                1,
            )

        bound_check_route = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/check",
            request_access_policy=RequestAccessPolicy.LOCAL,
            route_action_callback=process_bound_probe_update,
            response_output_model=ProbeRecordOutput,
        )
        request_header_values = {
            "X-AstroPhoto-Local": "1",
            INSTANCE_IDENTIFIER_HEADER: "wrong",
        }
        try:
            async with create_route_test_client(
                bound_check_route,
                application_runtime_context=host_application_instance.application_runtime_context,
            ) as test_http_client:
                assert (
                    await test_http_client.post(
                        HTTP_API_BASE_PATH + "/check",
                        headers=request_header_values,
                    )
                ).status == 409
                assert not observed_service_bindings
                request_header_values[INSTANCE_IDENTIFIER_HEADER] = host_application_instance.library_storage_manager.library_instance_identifier
                refresh_http_response = await test_http_client.post(
                    HTTP_API_BASE_PATH + "/check",
                    headers=request_header_values,
                )
                assert refresh_http_response.status == 200
                with host_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                    assert observed_service_bindings == [library_service_binding.active_library_services]
                    response_json_payload = await refresh_http_response.json()
                    assert response_json_payload.pop("request_id") == refresh_http_response.headers["X-Request-ID"]
                    assert (
                        library_service_binding.active_library_services.read_probe_record().model_dump(by_alias=True)
                        == response_json_payload
                        == {"value": "after", "row_version": 2}
                    )
        finally:
            await host_application_instance.close_application_lifecycle()

    asyncio.run(run_bound_service_scenario())


def test_drain_does_not_block_last_executor_thread(host_application_factory):
    async def run_executor_drain_scenario():
        """Verify draining operations does not deadlock a single executor thread."""
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=1))
        host_application_instance = host_application_factory(library_services_factory=IsolatedProbeService)
        await host_application_instance.start_application_lifecycle()
        with host_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
            library_instance_identifier = library_service_binding.library_instance_identifier
            application_closing_task = asyncio.create_task(host_application_instance.close_application_lifecycle())
            await asyncio.sleep(0)
            assert (
                host_application_instance.library_storage_manager.library_instance_identifier is None
                and library_service_binding.library_instance_identifier == library_instance_identifier
            )
            probe_read_result = await asyncio.wait_for(
                asyncio.to_thread(library_service_binding.active_library_services.read_probe_record),
                2,
            )
            assert probe_read_result.current_probe_text == "before"
        await application_closing_task

    asyncio.run(run_executor_drain_scenario())


def test_cancellation_waits_for_committed_operation(host_application_factory):
    async def run_cancellation_scenario():
        """Verify cancellation waits for a committed write operation to finish."""
        host_application_instance = host_application_factory(library_services_factory=IsolatedProbeService)
        await host_application_instance.start_application_lifecycle()
        write_entered_event = Event()
        write_release_event = Event()

        def wait_before_commit():
            """Pause the probe write until the test releases the commit."""
            write_entered_event.set()
            assert write_release_event.wait(5)

        def commit_probe_update():
            """Commit one probe update through a fresh storage binding."""
            with host_application_instance.library_storage_manager.acquire_library_service_binding() as current_library_binding:
                current_library_binding.active_library_services.update_probe_record(
                    "after",
                    1,
                    before_commit_callback=wait_before_commit,
                )

        blocking_write_task = asyncio.create_task(run_blocking_work(commit_probe_update))
        try:
            assert await asyncio.to_thread(write_entered_event.wait, 3)
            blocking_write_task.cancel()
            application_closing_task = asyncio.create_task(host_application_instance.close_application_lifecycle())
            await asyncio.sleep(0)
            assert not application_closing_task.done()
        finally:
            write_release_event.set()
        with pytest.raises(asyncio.CancelledError):
            await blocking_write_task
        await application_closing_task
        reopened_application_instance = host_application_factory(library_services_factory=IsolatedProbeService)
        await reopened_application_instance.start_application_lifecycle()
        with reopened_application_instance.library_storage_manager.acquire_library_service_binding() as reopened_service_binding:
            assert reopened_service_binding.active_library_services.read_probe_record() == ProbeRecordOutput(
                value="after",
                row_version=2,
            )
        await reopened_application_instance.close_application_lifecycle()

    asyncio.run(run_cancellation_scenario())


def test_failed_service_construction_releases_root(host_application_factory):
    async def run_failed_service_scenario():
        """Verify that failed assembly leaves the root available to a later owner."""

        def raise_service_construction_error(_database_transaction_manager, _library_storage_layout):
            """Fail after the application has acquired its database and root lock."""
            raise ValueError("invalid service")

        host_application_instance = host_application_factory(library_services_factory=raise_service_construction_error)
        await host_application_instance.start_application_lifecycle()
        try:
            assert host_application_instance.library_storage_manager.read_library_storage_snapshot() == (
                "unavailable",
                None,
                "ValueError",
            )
            with FileLock(
                host_application_instance.library_storage_manager.library_storage_layout.library_lock_path,
                timeout=0,
            ):
                assert not (
                    host_application_instance.library_storage_manager.library_storage_layout.postgres_data_directory / "postmaster.pid"
                ).exists()
        finally:
            await host_application_instance.close_application_lifecycle()
        assert host_application_instance.library_storage_manager.library_lifecycle_status == "closed"

    asyncio.run(run_failed_service_scenario())


def test_startup_expires_only_unchanged_idle_uploads(host_application_factory, monkeypatch):
    """Skip inaccessible or replaced files and keep uploads younger than the configured TTL."""

    async def run_upload_cleanup_scenario():
        """Reopen a library with a mix of expired, busy, changed and fresh browser uploads."""
        initial_host_application = host_application_factory()
        await initial_host_application.start_application_lifecycle()
        try:
            with initial_host_application.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                media_runtime_service = library_service_binding.active_library_services.library_media_runtime
                changed_upload_path, busy_upload_path, expired_upload_path, fresh_upload_path = (
                    media_upload_module.prepare_upload_path(media_runtime_service.managed_media_paths, str(uuid4())) for _ in range(4)
                )
                fresh_upload_path.write_bytes(b"recent")
                for candidate_upload_path in (changed_upload_path, busy_upload_path, expired_upload_path):
                    candidate_upload_path.write_bytes(b"expired")
                    os.utime(candidate_upload_path, (1, 1))
        finally:
            await initial_host_application.close_application_lifecycle()

        delete_owned_file = media_upload_module.delete_owned_file

        def delete_with_concurrent_changes(candidate_upload_path, original_upload_identity):
            """Inject changes between scan and actual removal.

            Args:
                candidate_upload_path: Candidate selected by the expiry policy.
                original_upload_identity: Identity from the initial scan.
            """
            if candidate_upload_path == changed_upload_path:
                candidate_upload_path.write_bytes(b"replacement")
            if candidate_upload_path == busy_upload_path:
                raise PermissionError("busy")
            delete_owned_file(candidate_upload_path, original_upload_identity)

        monkeypatch.setattr(media_upload_module, "delete_owned_file", delete_with_concurrent_changes)
        reopened_host_application = host_application_factory()
        await reopened_host_application.start_application_lifecycle()
        try:
            assert reopened_host_application.library_storage_manager.library_lifecycle_status == "ready"
            assert changed_upload_path.read_bytes() == b"replacement"
            assert busy_upload_path.read_bytes() == b"expired"
            assert fresh_upload_path.read_bytes() == b"recent"
            assert not expired_upload_path.exists()
        finally:
            await reopened_host_application.close_application_lifecycle()

    asyncio.run(run_upload_cleanup_scenario())


@pytest.mark.parametrize(("stage_directory_name", "expected_storage_state"), [("uploads", "ready"), ("renames", "unavailable")])
def test_startup_isolates_unreadable_recovery_directory(
    host_application_factory, monkeypatch, stage_directory_name, expected_storage_state
):
    """Keep the runtime available without opening an unchecked library."""
    original_directory_iterator = Path.iterdir

    def list_staging_entries(scanned_directory_path):
        """Reject enumeration of one staging directory.

        Args:
            scanned_directory_path: Directory visited during startup.
        """
        if scanned_directory_path.name == stage_directory_name and scanned_directory_path.parent.name == "staging":
            raise PermissionError("denied")
        return original_directory_iterator(scanned_directory_path)

    async def start_with_unreadable_directory():
        """Reopen an isolated root with an inaccessible staging directory."""
        initial_host_application = host_application_factory()
        await initial_host_application.start_application_lifecycle()
        await initial_host_application.close_application_lifecycle()
        recovery_staging_directory = (
            initial_host_application.effective_runtime_settings.library_root_path / "runtime" / "staging" / stage_directory_name
        )
        recovery_staging_directory.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(Path, "iterdir", list_staging_entries)
        reopened_host_application = host_application_factory()
        await reopened_host_application.start_application_lifecycle()
        try:
            with reopened_host_application.request_application_operation() as is_operation_admitted:
                assert is_operation_admitted
            library_storage_manager = reopened_host_application.library_storage_manager
            assert library_storage_manager.library_lifecycle_status == expected_storage_state
            if expected_storage_state == "unavailable":
                assert library_storage_manager.library_instance_identifier is None
                with FileLock(library_storage_manager.library_storage_layout.library_lock_path, timeout=0):
                    assert not reopened_host_application.is_cache_available
        finally:
            await reopened_host_application.close_application_lifecycle()

    asyncio.run(start_with_unreadable_directory())


def test_startup_logs_only_verified_rename_conflicts(host_application_factory):
    """Exercise the real log setup order and keep unverified paths out of diagnostics."""

    async def run_rename_conflict_scenario():
        """Create conflicting rename markers and read the new session's diagnostics."""
        initial_host_application = host_application_factory()
        await initial_host_application.start_application_lifecycle()
        try:
            with initial_host_application.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                media_runtime_service = library_service_binding.active_library_services.library_media_runtime
                isolated_transaction_manager = media_runtime_service.database_transaction_manager
                managed_media_paths = media_runtime_service.managed_media_paths
                verified_rename_asset_id, _, _ = create_asset_file(isolated_transaction_manager, managed_media_paths)
                with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
                    managed_asset_record = database_write_transaction.database_write_session.get(MediaAssetRecord, verified_rename_asset_id)
                    asset_rename_transaction = AssetRenameTransaction.prepare_rename_intent(
                        database_write_transaction.database_write_session,
                        isolated_transaction_manager,
                        managed_media_paths,
                        managed_asset_record,
                        "PrivateName",
                    )
                    managed_asset_record.asset_row_version += 1
                invalid_marker_path = asset_rename_transaction.marker_document_path.with_name(f"{verified_rename_asset_id + 1}.json")
                invalid_marker_path.write_bytes(asset_rename_transaction.marker_document_path.read_bytes())
        finally:
            await initial_host_application.close_application_lifecycle()

        reopened_host_application = host_application_factory()
        await reopened_host_application.start_application_lifecycle()
        try:
            recorded_log_events = read_session_snapshot(reopened_host_application._runtime_log_handler)[1]
            rename_conflict_rows = [
                json.loads(recorded_log_line)
                for recorded_log_line in recorded_log_events.splitlines()
                if b"asset.rename_recovery_conflict" in recorded_log_line
            ]
            assert len(rename_conflict_rows) == 2
            assert {conflict_log_record["attributes"].get("resource_id") for conflict_log_record in rename_conflict_rows} == {
                verified_rename_asset_id,
                None,
            }
            assert all(conflict_log_record["attributes"]["error_code"] == "INTERNAL_ERROR" for conflict_log_record in rename_conflict_rows)
            assert b"PrivateName" not in recorded_log_events and b".json" not in recorded_log_events
            assert asset_rename_transaction.marker_document_path.exists() and invalid_marker_path.exists()
        finally:
            await reopened_host_application.close_application_lifecycle()

    asyncio.run(run_rename_conflict_scenario())


@pytest.mark.parametrize("failing_release_stage_name", ["close_canvas_cache", "close_database", "stop_postgres", "release_root"])
def test_cleanup_failure_retains_lock_and_retries_remaining_steps(host_application_factory, tmp_path, capsys, failing_release_stage_name):
    """A failed release must preserve exclusive ownership until a successful retry."""

    async def run_staged_cleanup_scenario():
        """Inject one resource failure and observe the actual root lock and server."""
        host_application_instance = host_application_factory()
        await host_application_instance.start_application_lifecycle()
        library_storage_manager = host_application_instance.library_storage_manager
        library_postgres_manager = library_storage_manager._library_postgres_manager
        library_storage_layout = library_storage_manager.library_storage_layout
        release_target_resource, release_method_name = {
            "close_canvas_cache": (host_application_instance.canvas_result_cache, "close_canvas_cache"),
            "close_database": (library_storage_manager._database_transaction_manager, "close_database_engines"),
            "stop_postgres": (library_postgres_manager.postgres_server_controller, "stop_postgres_server"),
            "release_root": (library_postgres_manager._library_root_lock, "release"),
        }[failing_release_stage_name]
        try:
            with patch.object(release_target_resource, release_method_name, side_effect=OSError(str(tmp_path))):
                with pytest.raises(OSError):
                    await host_application_instance.close_application_lifecycle()
            fallback_diagnostic_output = capsys.readouterr().err
            assert f"stage={failing_release_stage_name}" in fallback_diagnostic_output
            assert host_application_instance.application_runtime_context.application_runtime_identifier in fallback_diagnostic_output
            assert str(tmp_path) not in fallback_diagnostic_output
            assert library_storage_manager.library_lifecycle_status == "closing"
            with pytest.raises(Timeout):
                FileLock(library_storage_layout.library_lock_path, timeout=0).acquire()
        finally:
            await host_application_instance.close_application_lifecycle()
        with FileLock(library_storage_layout.library_lock_path, timeout=0):
            assert library_storage_manager.library_lifecycle_status == "closed"
            assert not (library_storage_layout.postgres_data_directory / "postmaster.pid").exists()
            assert not (tmp_path / "cache").exists()

    asyncio.run(run_staged_cleanup_scenario())


@pytest.mark.parametrize("is_stream_closed_before_error", [True, False])
def test_log_stream_error_only_delays_unlock_if_handle_remains_open(
    host_application_factory,
    is_stream_closed_before_error,
    capsys,
):
    async def run_log_stream_failure_scenario():
        """Verify unlock timing depends only on the underlying stream state."""
        host_application_instance = host_application_factory()
        await host_application_instance.start_application_lifecycle()
        session_log_stream = host_application_instance._runtime_log_handler._session_log_stream
        original_stream_close_method = session_log_stream.close

        def raise_stream_close_error():
            """Close the log stream when configured, then raise a stream error."""
            if is_stream_closed_before_error:
                original_stream_close_method()
            raise OSError("private-path")

        with patch.object(
            session_log_stream,
            "close",
            side_effect=raise_stream_close_error,
        ):
            if is_stream_closed_before_error:
                await host_application_instance.close_application_lifecycle()
            else:
                with pytest.raises(OSError, match="still open"):
                    await host_application_instance.close_application_lifecycle()
                assert not session_log_stream.closed and host_application_instance.library_storage_manager.library_lifecycle_status == "closing"
                with pytest.raises(Timeout):
                    FileLock(
                        host_application_instance.library_storage_manager.library_storage_layout.library_lock_path,
                        timeout=0,
                    ).acquire()
        if not is_stream_closed_before_error:
            await host_application_instance.close_application_lifecycle()
        assert session_log_stream.closed and host_application_instance.library_storage_manager.library_lifecycle_status == "closed"
        fallback_diagnostic_output = capsys.readouterr().err
        assert "stage=close_session" in fallback_diagnostic_output and "private-path" not in fallback_diagnostic_output

    asyncio.run(run_log_stream_failure_scenario())
