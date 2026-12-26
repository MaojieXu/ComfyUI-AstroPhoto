"""Check HTTP request correlation, non-blocking logs, and fallback safety."""

import asyncio
import json
from contextlib import closing
from functools import partial
from threading import Event
from uuid import uuid4

from tests.support.http import AggregateCountResponse, create_route_test_client
from tests.support.logging import read_session_snapshot

from astrophoto.api.dependencies import RequestStorageScope
from astrophoto.api.middleware import logging as http_logging_module
from astrophoto.api.middleware.security import RequestAccessPolicy
from astrophoto.api.router import HTTP_API_BASE_PATH, JsonHttpRouteDefinition
from astrophoto.core.config import RuntimeAppSettings, RuntimeLoggingSettings
from astrophoto.core.logging import configure_runtime_logging, get_module_logger
from astrophoto.runtime import ApplicationRuntimeContext
from astrophoto.schemas.schema_models import ProtocolInputModel


def test_log_io_does_not_block_event_loop(monkeypatch):
    """Keep the event loop responsive while request log output is blocked."""
    (
        log_entered_event,
        log_release_event,
        watchdog_timed_out_event,
    ) = (Event(), Event(), Event())

    def wait_for_log_release(*logging_call_arguments, **logging_keyword_arguments):
        """Block one log write until the test explicitly releases it.

        Args:
            *logging_call_arguments: Positional arguments supplied by the logger.
            **logging_keyword_arguments: Keyword fields supplied by the logger.
        """
        log_entered_event.set()
        if not log_release_event.wait(4):
            watchdog_timed_out_event.set()

    async def verify_nonblocking_log_write():
        """Release the blocked writer and verify the pending response completes."""
        http_route_definition = JsonHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/busy",
            route_action_callback=lambda *_: AggregateCountResponse(count=1),
            request_access_policy=RequestAccessPolicy.LOCAL,
            response_output_model=AggregateCountResponse,
        )
        async with create_route_test_client(http_route_definition) as http_test_client:
            pending_request_task = asyncio.ensure_future(http_test_client.get(HTTP_API_BASE_PATH + "/busy"))
            try:
                assert await asyncio.to_thread(log_entered_event.wait, 3)
                assert not pending_request_task.done() and not watchdog_timed_out_event.is_set()
                # The event loop must be able to release the writer before its watchdog expires.
                log_release_event.set()
                assert (await pending_request_task).status == 200
            finally:
                log_release_event.set()

    monkeypatch.setattr(
        http_logging_module._http_request_logger,
        "info",
        wait_for_log_release,
    )
    asyncio.run(verify_nonblocking_log_write())


def test_same_callable_has_distinct_template_labels_without_actual_path_values(tmp_path):
    """Derive distinct route log actions from templates without logging path values."""

    class ResourcePathInput(ProtocolInputModel):
        """Declare one string path field used only to distinguish route templates."""

        resource_path_identifier: str

    def list_equipment_resources(http_request_context, validated_http_input):
        """Return the same count response for every catalog route."""
        return AggregateCountResponse(count=1)

    async def verify_template_action_labels():
        """Request both catalog templates using private path values."""
        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/" + resource_group_name + "/{resource_path_identifier}",
                path_input_model=ResourcePathInput,
                request_access_policy=RequestAccessPolicy.LOCAL,
                route_action_callback=partial(list_equipment_resources),
                response_output_model=AggregateCountResponse,
            )
            for resource_group_name in (
                "equipment",
                "equipment-setups",
            )
        ]
        async with create_route_test_client(*http_route_definitions) as http_test_client:
            for request_route_path in (
                "/equipment",
                "/equipment-setups",
            ):
                assert (await http_test_client.get(HTTP_API_BASE_PATH + request_route_path + "/private-id")).status == 200

    runtime_application_settings = RuntimeAppSettings(library_root_path=tmp_path)
    with closing(configure_runtime_logging(runtime_application_settings, str(uuid4()))) as runtime_log_handler:
        asyncio.run(verify_template_action_labels())
        raw_session_log = read_session_snapshot(runtime_log_handler)[1]
        logged_action_names = [json.loads(encoded_log_line)["attributes"]["action"] for encoded_log_line in raw_session_log.splitlines()]
    assert logged_action_names == [
        "get_equipment_resource_path_identifier",
        "get_equipment_setups_resource_path_identifier",
    ]
    assert b"private-id" not in raw_session_log


def test_concurrent_requests_correlate_worker_and_http_logs_without_raw_input(tmp_path):
    """Correlate worker and HTTP logs while keeping raw request input out."""
    test_http_logger = get_module_logger("test.http")

    def create_asset_item(http_request_context, validated_http_input):
        """Write one worker log event tied to the active request context.

        Args:
            http_request_context: Request context supplying the correlation ID.
            validated_http_input: Unused validated request input.

        Returns:
            Aggregate count response emitted after the worker log event.
        """
        test_http_logger.info("item.created")
        return AggregateCountResponse(count=1)

    async def verify_concurrent_request_correlation():
        """Send concurrent traced requests and one invalid body request."""
        http_route_definition = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/create",
            request_access_policy=RequestAccessPolicy.LOCAL,
            route_action_callback=create_asset_item,
            response_output_model=AggregateCountResponse,
        )
        async with create_route_test_client(http_route_definition) as http_test_client:
            http_request_awaitables = [
                http_test_client.post(
                    HTTP_API_BASE_PATH + "/create",
                    headers={"traceparent": f"00-{trace_number_index:032x}-1234567890abcdef-01"},
                )
                for trace_number_index in range(1, 5)
            ]
            received_http_responses = await asyncio.gather(*http_request_awaitables)
            trace_ids_by_request_id = {
                received_http_response.headers["X-Request-ID"]: (f"{response_number_index:032x}")
                for response_number_index, received_http_response in enumerate(received_http_responses, 1)
            }
            assert len(trace_ids_by_request_id) == 4
            invalid_http_response = await http_test_client.post(
                HTTP_API_BASE_PATH + "/create",
                json={"secret": "sensitive"},
            )
            assert invalid_http_response.status == 422
            return (
                trace_ids_by_request_id,
                invalid_http_response.headers["X-Request-ID"],
            )

    runtime_application_settings = RuntimeAppSettings(library_root_path=tmp_path)
    with closing(configure_runtime_logging(runtime_application_settings, str(uuid4()))) as runtime_log_handler:
        (
            trace_ids_by_request_id,
            failed_request_identifier,
        ) = asyncio.run(verify_concurrent_request_correlation())
        raw_session_log = read_session_snapshot(runtime_log_handler)[1]
    assert b"sensitive" not in raw_session_log and b"secret" not in raw_session_log
    parsed_log_rows = [json.loads(encoded_log_line) for encoded_log_line in raw_session_log.splitlines()]
    for (
        trace_request_identifier,
        trace_context_identifier,
    ) in trace_ids_by_request_id.items():
        matching_log_rows = [
            parsed_log_row for parsed_log_row in parsed_log_rows if parsed_log_row["attributes"]["request_id"] == trace_request_identifier
        ]
        assert [parsed_log_row["event_name"] for parsed_log_row in matching_log_rows] == ["item.created", "http.request"]
        assert all(parsed_log_row["attributes"]["trace_id"] == trace_context_identifier for parsed_log_row in matching_log_rows)
    (failed_request_row,) = [
        parsed_log_row["attributes"]
        for parsed_log_row in parsed_log_rows
        if parsed_log_row["attributes"]["request_id"] == failed_request_identifier
    ]
    assert failed_request_row["error_code"] == "INVALID_REQUEST"
    assert failed_request_row["http_status"] == 422


def test_poll_logging_keeps_denials_and_slow_responses(tmp_path):
    """Always log denied polls and slow successful background polls."""

    async def verify_poll_logging_outcomes():
        """Exercise normal, denied, and slow-threshold poll requests."""
        poll_http_route_definition = JsonHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/poll",
            request_access_policy=RequestAccessPolicy.LOCAL,
            storage_request_scope=RequestStorageScope.RUNTIME,
            route_action_callback=lambda *_: AggregateCountResponse(count=0),
            response_output_model=AggregateCountResponse,
            is_poll_request=True,
        )
        async with create_route_test_client(poll_http_route_definition) as http_test_client:
            assert (await http_test_client.get(HTTP_API_BASE_PATH + "/poll")).status == 200
            assert (
                await http_test_client.get(
                    HTTP_API_BASE_PATH + "/poll",
                    headers={"Origin": "null"},
                )
            ).status == 403
        application_runtime_context = ApplicationRuntimeContext(
            "runtime",
            True,
            runtime_logging_settings=RuntimeLoggingSettings(slow_background_request_ms=0),
        )
        async with create_route_test_client(
            poll_http_route_definition,
            application_runtime_context=application_runtime_context,
        ) as http_test_client:
            assert (await http_test_client.get(HTTP_API_BASE_PATH + "/poll")).status == 200

    runtime_application_settings = RuntimeAppSettings(library_root_path=tmp_path)
    with closing(configure_runtime_logging(runtime_application_settings, str(uuid4()))) as runtime_log_handler:
        asyncio.run(verify_poll_logging_outcomes())
        parsed_log_row_attributes = [
            json.loads(encoded_log_line)["attributes"] for encoded_log_line in read_session_snapshot(runtime_log_handler)[1].splitlines()
        ]
    assert [log_row_attributes["outcome"] for log_row_attributes in parsed_log_row_attributes] == ["denied", "succeeded"]


def test_logging_failure_never_replays_successful_write(monkeypatch, capsys):
    """Report logging failure safely without replaying a committed response."""
    recorded_request_identifiers = []

    def save_successful_write(http_request_context, validated_http_input):
        """Record the request identifier and return one successful count.

        Args:
            http_request_context: Request context carrying the correlation ID.
            validated_http_input: Unused validated request input.

        Returns:
            Aggregate count response containing the recorded write count.
        """
        recorded_request_identifiers.append(http_request_context.request_correlation_id)
        return AggregateCountResponse(count=len(recorded_request_identifiers))

    def raise_logging_error(*logging_call_arguments, **logging_keyword_arguments):
        """Raise a private logging failure while recording the response.

        Args:
            *logging_call_arguments: Positional arguments supplied by the logger.
            **logging_keyword_arguments: Keyword fields supplied by the logger.
        """
        raise OSError("private logging failure")

    async def verify_logging_failure_safety():
        """Send one write and verify its response survives logging failure."""
        save_http_route_definition = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/save",
            request_access_policy=RequestAccessPolicy.LOCAL,
            route_action_callback=save_successful_write,
            response_output_model=AggregateCountResponse,
        )
        async with create_route_test_client(save_http_route_definition) as http_test_client:
            save_http_response = await http_test_client.post(HTTP_API_BASE_PATH + "/save")
            assert save_http_response.status == 200
            assert await save_http_response.json() == {
                "count": 1,
                "request_id": save_http_response.headers["X-Request-ID"],
            }
            assert recorded_request_identifiers == [save_http_response.headers["X-Request-ID"]]

    monkeypatch.setattr(
        http_logging_module._http_request_logger,
        "info",
        raise_logging_error,
    )
    asyncio.run(verify_logging_failure_safety())
    fallback_error_text = capsys.readouterr().err
    assert f"stage=http_log request_id={recorded_request_identifiers[0]}" in fallback_error_text
    assert "private" not in fallback_error_text
