"""Check HTTP storage scopes, lease release, and canceled worker handling."""

import asyncio
import json
from contextlib import closing, contextmanager
from threading import Event
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from tests.support.http import AggregateCountResponse, create_route_test_client
from tests.support.logging import read_session_snapshot

from astrophoto.api.dependencies import RequestStorageScope
from astrophoto.api.middleware.security import RequestAccessPolicy
from astrophoto.api.router import (
    HTTP_API_BASE_PATH,
    JsonHttpRouteDefinition,
    register_http_routes,
)
from astrophoto.core.concurrency import run_blocking_work
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.exceptions import OperationFailureEvidence, WriteUnconfirmedError
from astrophoto.core.logging import configure_runtime_logging
from astrophoto.runtime import ApplicationRuntimeContext
from astrophoto.storage.library.runtime import LibraryServiceBinding


def test_unopened_storage_and_lease_release_on_service_error():
    """Report unopened storage and release leases after service errors."""
    active_storage_bindings = []
    current_storage_binding = None

    @contextmanager
    def open_storage_lease():
        """Expose one temporary storage binding and clean it up after the call."""
        active_storage_bindings.append(current_storage_binding)
        try:
            yield current_storage_binding
        finally:
            active_storage_bindings.pop()

    def run_storage_probe(http_request_context, validated_http_input):
        """Fail when a live storage binding is present and report active count.

        Args:
            http_request_context: Request context carrying any storage binding.
            validated_http_input: Unused validated request input.

        Returns:
            Aggregate count response when no live storage binding was supplied.
        """
        if http_request_context.active_storage_binding is not None:
            raise OSError("internal path")
        return AggregateCountResponse(count=len(active_storage_bindings))

    async def verify_unopened_storage_leases():
        """Exercise runtime, optional, and required storage scopes through HTTP."""
        nonlocal current_storage_binding
        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/" + storage_scope_option.value,
                storage_request_scope=storage_scope_option,
                request_access_policy=RequestAccessPolicy.PUBLIC,
                route_action_callback=run_storage_probe,
                response_output_model=AggregateCountResponse,
            )
            for storage_scope_option in RequestStorageScope
        ]
        application_runtime_context = ApplicationRuntimeContext(
            "id",
            True,
            storage_binding_request_callback=open_storage_lease,
        )
        async with create_route_test_client(
            *http_route_definitions,
            application_runtime_context=application_runtime_context,
        ) as http_test_client:
            assert (await (await http_test_client.get(HTTP_API_BASE_PATH + "/runtime")).json())["count"] == 0
            assert (await (await http_test_client.get(HTTP_API_BASE_PATH + "/optional")).json())["count"] == 1
            assert (await http_test_client.get(HTTP_API_BASE_PATH + "/storage")).status == 503
            current_storage_binding = LibraryServiceBinding("first", object())
            failed_http_response = await http_test_client.get(HTTP_API_BASE_PATH + "/storage")
            assert failed_http_response.status == 500 and "internal path" not in await failed_http_response.text()
            assert not active_storage_bindings

    asyncio.run(verify_unopened_storage_leases())


def test_cancelled_server_task_observes_late_write_failure_once(tmp_path):
    """Observe one late worker failure after the waiting server task cancels."""
    worker_entered_event, worker_release_event = Event(), Event()
    worker_lifecycle_events = []

    @contextmanager
    def open_storage_lease():
        """Yield one storage binding and record its release."""
        try:
            yield LibraryServiceBinding("instance", object())
        finally:
            worker_lifecycle_events.append("released")

    def save_unconfirmed_write(http_request_context, validated_http_input):
        """Block one worker write and then raise an uncertain commit failure.

        Args:
            http_request_context: Authorized context carrying the request identifier.
            validated_http_input: Unused validated request input.
        """
        worker_lifecycle_events.append(http_request_context.request_correlation_id)
        worker_entered_event.set()
        assert worker_release_event.wait(5)
        raise WriteUnconfirmedError(
            public_error_details={"secret": "private"},
            failure_diagnostic_evidence=OperationFailureEvidence("commit_database", "commit_outcome_unknown"),
        )

    async def verify_cancelled_write_observation():
        """Cancel the outer handler task and verify the worker exits first."""
        host_route_table = web.RouteTableDef()
        http_route_definition = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/write",
            route_action_callback=save_unconfirmed_write,
            request_access_policy=RequestAccessPolicy.PUBLIC,
            response_output_model=AggregateCountResponse,
        )
        register_http_routes(
            host_route_table,
            ApplicationRuntimeContext(
                "id",
                True,
                storage_binding_request_callback=open_storage_lease,
            ),
            [http_route_definition],
        )
        route_handler_task = asyncio.create_task(host_route_table[0].handler(make_mocked_request("POST", HTTP_API_BASE_PATH + "/write")))
        try:
            assert await asyncio.to_thread(worker_entered_event.wait, 3)
            route_handler_task.cancel()
            await asyncio.sleep(0)
            assert route_handler_task.cancelling() and not route_handler_task.done()
            assert len(worker_lifecycle_events) == 1
        finally:
            worker_release_event.set()
        with pytest.raises(asyncio.CancelledError):
            await route_handler_task

    runtime_application_settings = RuntimeAppSettings(library_root_path=tmp_path)
    with closing(configure_runtime_logging(runtime_application_settings, str(uuid4()))) as runtime_log_handler:
        asyncio.run(verify_cancelled_write_observation())
        raw_session_log = read_session_snapshot(runtime_log_handler)[1]
    assert (
        worker_lifecycle_events
        == [
            worker_lifecycle_events[0],
            "released",
        ]
        and b"private" not in raw_session_log
    )
    worker_failure_row, request_log_row = [json.loads(encoded_log_line) for encoded_log_line in raw_session_log.splitlines()]
    assert worker_failure_row["event_name"] == "http.worker_failed"
    assert worker_failure_row["attributes"]["error_code"] == "WRITE_UNCONFIRMED"
    assert request_log_row["attributes"]["outcome"] == "cancelled"
    assert worker_failure_row["attributes"]["request_id"] == request_log_row["attributes"]["request_id"] == worker_lifecycle_events[0]


@pytest.mark.parametrize("is_asynchronous_worker", [False, True])
def test_cancelled_waiter_never_releases_an_active_worker(
    is_asynchronous_worker,
):
    """Hold the storage lease until an already active worker finishes."""
    (
        worker_entered_event,
        worker_release_event,
        storage_lease_released_event,
        worker_completed_event,
    ) = (Event(), Event(), Event(), Event())
    early_release_results = []

    @contextmanager
    def open_storage_lease():
        """Yield one binding and record whether release happened too early."""
        try:
            yield LibraryServiceBinding("instance", object())
        finally:
            early_release_results.append(not worker_completed_event.is_set())
            storage_lease_released_event.set()

    def run_blocking_operation(http_request_context, validated_http_input):
        """Block one synchronous worker until the test releases it.

        Args:
            http_request_context: Request context held for the worker lifetime.
            validated_http_input: Unused validated request input.

        Returns:
            Aggregate count response created after the worker is released.
        """
        worker_entered_event.set()
        assert worker_release_event.wait(5)
        worker_completed_event.set()
        return AggregateCountResponse(count=1)

    async def run_async_blocking_operation(http_request_context, validated_http_input):
        """Run the synchronous worker through the blocking-work adapter."""
        return await run_blocking_work(lambda: run_blocking_operation(http_request_context, validated_http_input))

    async def verify_cancelled_waiter_release():
        """Cancel the HTTP waiter and verify the worker retains its lease."""
        http_route_definition = JsonHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/worker",
            route_action_callback=(run_async_blocking_operation if is_asynchronous_worker else run_blocking_operation),
            request_access_policy=RequestAccessPolicy.PUBLIC,
            response_output_model=AggregateCountResponse,
        )
        application_runtime_context = ApplicationRuntimeContext(
            "id",
            True,
            storage_binding_request_callback=open_storage_lease,
        )
        async with create_route_test_client(
            http_route_definition,
            application_runtime_context=application_runtime_context,
        ) as http_test_client:
            pending_request_task = asyncio.ensure_future(http_test_client.get(HTTP_API_BASE_PATH + "/worker"))
            try:
                assert await asyncio.to_thread(worker_entered_event.wait, 3)
                pending_request_task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending_request_task
                assert not storage_lease_released_event.is_set()
            finally:
                worker_release_event.set()
            assert await asyncio.to_thread(storage_lease_released_event.wait, 3)
            assert early_release_results == [False]

    asyncio.run(verify_cancelled_waiter_release())
