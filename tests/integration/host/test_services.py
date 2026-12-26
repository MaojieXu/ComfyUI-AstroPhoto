"""Exercise bound services, operation draining, upload cleanup, and shutdown retry."""

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import uuid4

import pytest
from filelock import FileLock, Timeout
from tests.support.http import create_route_test_client
from tests.support.probe import IsolatedProbeService, ProbeRecordOutput

from astrophoto.api.dependencies import RequestStorageScope
from astrophoto.api.middleware.security import (
    INSTANCE_IDENTIFIER_HEADER,
    RequestAccessPolicy,
)
from astrophoto.api.router import HTTP_API_BASE_PATH, JsonHttpRouteDefinition
from astrophoto.core.concurrency import run_blocking_work
from astrophoto.core.logging import RuntimeLogHandler
from astrophoto.database.connection.transactions import DatabaseTransactionManager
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


def test_unavailable_optional_and_required_scopes(host_application_factory, tmp_path):
    async def run_scope_unavailable_scenario():
        """Verify optional scopes tolerate missing storage while required denies access."""
        (tmp_path / "foreign").touch()
        host_application_instance = host_application_factory(library_services_factory=IsolatedProbeService)
        await host_application_instance.start_application_lifecycle()

        def assert_missing_storage_context(
            scoped_request_context,
            request_call_record,
        ):
            """Assert that an unavailable storage scope has no library context.

            Args:
                scoped_request_context: Request context with optional storage scope.
                request_call_record: Parsed request call record supplied by the router.
            """
            assert scoped_request_context.active_storage_binding is None

        registered_route_entries = [
            JsonHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/" + access_scope_value.value,
                request_access_policy=RequestAccessPolicy.PUBLIC,
                storage_request_scope=access_scope_value,
                route_action_callback=assert_missing_storage_context,
                response_output_model=None,
                success_status_code=204,
            )
            for access_scope_value in RequestStorageScope
        ]
        async with create_route_test_client(
            *registered_route_entries,
            application_runtime_context=host_application_instance.application_runtime_context,
        ) as test_http_client:
            for access_scope_value in RequestStorageScope:
                assert (await test_http_client.get(HTTP_API_BASE_PATH + "/" + access_scope_value.value)).status == (
                    503 if access_scope_value == RequestStorageScope.STORAGE else 204
                )
        await host_application_instance.close_application_lifecycle()

    asyncio.run(run_scope_unavailable_scenario())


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

        def raise_service_construction_error(
            database_transaction_manager,
            library_storage_layout,
        ):
            """Raise after verifying the failed service construction arguments.

            Args:
                database_transaction_manager: Transaction manager passed to the factory.
                library_storage_layout: Library storage layout passed to the factory.
            """
            assert isinstance(database_transaction_manager, DatabaseTransactionManager)
            assert library_storage_layout is host_application_instance.library_storage_manager.library_storage_layout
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
                assert not (host_application_instance.library_storage_manager.library_storage_layout.postgres_data_directory / "postmaster.pid").exists()
        finally:
            await host_application_instance.close_application_lifecycle()
        assert host_application_instance.library_storage_manager.library_lifecycle_status == "closed"

    asyncio.run(run_failed_service_scenario())


@pytest.mark.parametrize("failure_scenario_name", ["changed", "busy"])
def test_startup_continues_after_one_expired_upload_cannot_be_removed(
    host_application_factory,
    monkeypatch,
    failure_scenario_name,
):
    async def run_upload_cleanup_scenario():
        """Verify startup tolerates one expired upload that cannot be removed."""
        first_application_instance = host_application_factory()
        await first_application_instance.start_application_lifecycle()
        try:
            with first_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                media_library_runtime = library_service_binding.active_library_services.library_media_runtime
                assert media_library_runtime.media_operation_runner is first_application_instance.media_operation_runner
                assert (
                    media_library_runtime.managed_media_paths.library_storage_layout
                    is first_application_instance.library_storage_manager.library_storage_layout
                )
                skipped_upload_path, expired_upload_path = (
                    media_upload_module.prepare_upload_path(
                        media_library_runtime.managed_media_paths,
                        str(uuid4()),
                    )
                    for _ in range(2)
                )
                for upload_file_path in (skipped_upload_path, expired_upload_path):
                    upload_file_path.write_bytes(b"old")
                    os.utime(upload_file_path, (1, 1))
        finally:
            await first_application_instance.close_application_lifecycle()

        original_iterdir_method = Path.iterdir
        original_unlink_method = Path.unlink
        original_read_regular_file_stat = media_upload_module.read_regular_file_stat
        recorded_upload_attempts = []

        def list_ordered_directory_entries(upload_directory_path):
            """List expired upload paths in deterministic test order.

            Args:
                upload_directory_path: Directory requested by the upload cleanup pass.

            Returns:
                Ordered iterator over the directory entries.
            """
            if upload_directory_path == skipped_upload_path.parent:
                return iter((skipped_upload_path, expired_upload_path))
            return original_iterdir_method(upload_directory_path)

        def inspect_upload_file_stat(
            candidate_file_path,
            *,
            is_single_link_required=False,
        ):
            """Inspect one upload path and optionally replace the first skipped file.

            Args:
                candidate_file_path: Upload path inspected for cleanup.
                is_single_link_required: Whether the path must be a single hard link.

            Returns:
                File stat record returned by the original inspector.
            """
            inspected_file_info = original_read_regular_file_stat(
                candidate_file_path,
                is_single_link_required=is_single_link_required,
            )
            if candidate_file_path == skipped_upload_path and failure_scenario_name == "changed" and not recorded_upload_attempts:
                recorded_upload_attempts.append(candidate_file_path)
                candidate_file_path.write_bytes(b"replacement")
            return inspected_file_info

        def remove_upload_file(
            candidate_file_path,
            *unlink_operation_arguments,
            **removal_keyword_arguments,
        ):
            """Remove one upload path or simulate a busy file lock.

            Args:
                candidate_file_path: Upload path requested for removal.
                unlink_operation_arguments: Positional arguments for Path.unlink.
                removal_keyword_arguments: Keyword arguments for Path.unlink.

            Returns:
                Result returned by the original Path.unlink method.
            """
            if candidate_file_path == skipped_upload_path and failure_scenario_name == "busy":
                recorded_upload_attempts.append(candidate_file_path)
                raise PermissionError("busy")
            return original_unlink_method(
                candidate_file_path,
                *unlink_operation_arguments,
                **removal_keyword_arguments,
            )

        monkeypatch.setattr(Path, "iterdir", list_ordered_directory_entries)
        monkeypatch.setattr(Path, "unlink", remove_upload_file)
        monkeypatch.setattr(
            media_upload_module,
            "read_regular_file_stat",
            inspect_upload_file_stat,
        )
        reopened_application_instance = host_application_factory()
        await reopened_application_instance.start_application_lifecycle()
        try:
            assert reopened_application_instance.library_storage_manager.library_lifecycle_status == "ready"
            assert recorded_upload_attempts == [skipped_upload_path]
            assert skipped_upload_path.read_bytes() == (b"replacement" if failure_scenario_name == "changed" else b"old")
            assert not expired_upload_path.exists()
        finally:
            await reopened_application_instance.close_application_lifecycle()

    asyncio.run(run_upload_cleanup_scenario())


@pytest.mark.parametrize("failing_release_stage_name", ["db", "log", "lock"])
def test_cleanup_failure_retains_lock_and_retries_remaining_steps(
    host_application_factory,
    tmp_path,
    monkeypatch,
    capsys,
    failing_release_stage_name,
):
    async def run_staged_cleanup_scenario():
        """Verify a cleanup stage failure retains the root lock for retry."""
        host_application_instance = host_application_factory(library_services_factory=IsolatedProbeService)
        await host_application_instance.start_application_lifecycle()
        recorded_release_events = []

        def wrap_release_method(
            managed_resource_class,
            method_name_text,
            release_stage_name,
        ):
            """Wrap one release method to fail its first call for a chosen stage.

            Args:
                managed_resource_class: Class owning the resource release method.
                method_name_text: Name of the release method to replace.
                release_stage_name: Release stage name recorded by the wrapper.
            """
            original_release_method = getattr(managed_resource_class, method_name_text)

            def release_managed_resource(
                managed_resource_instance,
                *resource_release_arguments,
                **release_keyword_arguments,
            ):
                """Record one release call and inject the scheduled failure.

                Args:
                    managed_resource_instance: Resource receiving the release call.
                    resource_release_arguments: Positional release arguments.
                    release_keyword_arguments: Keyword release arguments.

                Returns:
                    Result returned by the original release method.
                """
                # FileLock.__del__ also calls release on unlocked contenders.
                if isinstance(managed_resource_instance, FileLock) and not managed_resource_instance.is_locked:
                    return original_release_method(
                        managed_resource_instance,
                        *resource_release_arguments,
                        **release_keyword_arguments,
                    )
                recorded_release_events.append(release_stage_name)
                if release_stage_name == failing_release_stage_name and recorded_release_events.count(release_stage_name) == 1:
                    raise OSError("busy")
                return original_release_method(
                    managed_resource_instance,
                    *resource_release_arguments,
                    **release_keyword_arguments,
                )

            monkeypatch.setattr(
                managed_resource_class,
                method_name_text,
                release_managed_resource,
            )

        wrap_release_method(
            DatabaseTransactionManager,
            "close_database_engines",
            "db",
        )
        wrap_release_method(RuntimeLogHandler, "close", "log")
        wrap_release_method(FileLock, "release", "lock")
        with pytest.raises(OSError, match="busy"):
            await host_application_instance.close_application_lifecycle()
        fallback_diagnostic_text = capsys.readouterr().err
        assert {
            "db": "close_database",
            "log": "close_session",
            "lock": "release_root",
        }[failing_release_stage_name] in fallback_diagnostic_text
        assert host_application_instance.application_runtime_context.application_runtime_identifier in fallback_diagnostic_text and str(tmp_path) not in fallback_diagnostic_text
        assert host_application_instance.library_storage_manager.library_lifecycle_status == "closing"
        with pytest.raises(Timeout):
            FileLock(
                host_application_instance.library_storage_manager.library_storage_layout.library_lock_path,
                timeout=0,
            ).acquire()
        await host_application_instance.close_application_lifecycle()
        assert host_application_instance.library_storage_manager.library_lifecycle_status == "closed"
        expected_release_stage_names = ["db", "log", "lock"]
        assert (
            recorded_release_events
            == expected_release_stage_names[: expected_release_stage_names.index(failing_release_stage_name) + 1]
            + expected_release_stage_names[expected_release_stage_names.index(failing_release_stage_name) :]
        )
        with FileLock(
            host_application_instance.library_storage_manager.library_storage_layout.library_lock_path,
            timeout=0,
        ):
            assert host_application_instance.library_storage_manager.library_instance_identifier is None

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
