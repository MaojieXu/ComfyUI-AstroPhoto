"""Integration checks for MCP failure logging and request-context isolation."""

import asyncio
import json
from threading import Event
from types import SimpleNamespace

import pytest
from fastmcp import Client
from tests.support.http import create_route_test_client
from tests.support.mcp import build_sample_operation

from astrophoto.api.registry import build_http_routes
from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.exceptions import WriteUnconfirmedError
from astrophoto.core.logging import bind_log_context, get_current_request_id
from astrophoto.mcp import entrypoints, server
from astrophoto.mcp.discovery import PublicOperationCatalog


@pytest.mark.usefixtures("runtime_without_database")
@pytest.mark.parametrize(
    "public_tool_name, public_tool_parameters, expected_error_code",
    [("unknown", {}, "UNKNOWN_TOOL"), ("call_tool", {}, "INVALID_REQUEST")],
)
def test_blocked_failure_log_does_not_stall_http(
    tmp_path,
    monkeypatch,
    public_tool_name,
    public_tool_parameters,
    expected_error_code,
):
    logger_entered_event, logger_release_event = Event(), Event()
    logged_event_records = []

    def capture_warning_event(event_name_text, **event_attribute_fields):
        """Capture one warning event while optionally holding the worker thread.

        Args:
            event_name_text: Structured log event name.
            event_attribute_fields: Structured fields attached to the log event.
        """
        logger_entered_event.set()
        if logger_release_event.wait(5):
            logged_event_records.append((event_name_text, event_attribute_fields["request_id"]))

    monkeypatch.setattr(
        entrypoints,
        "get_module_logger",
        lambda _: SimpleNamespace(warning=capture_warning_event),
    )

    async def verify_nonblocking_failure_logging():
        """Verify a blocked logging worker does not stall HTTP status routing."""
        isolated_application_instance = AstroPhotoApplication(
            RuntimeAppSettings(library_root_path=tmp_path),
            is_trusted_local_host=True,
        )
        await isolated_application_instance.start_application_lifecycle()
        try:
            async with (
                create_route_test_client(
                    *build_http_routes(isolated_application_instance),
                    application_runtime_context=isolated_application_instance.application_runtime_context,
                ) as http_protocol_client,
                Client(server.create_mcp_server()) as mcp_protocol_client,
            ):
                tool_call_task = asyncio.create_task(
                    mcp_protocol_client.call_tool(
                        public_tool_name,
                        public_tool_parameters,
                        raise_on_error=False,
                    )
                )
                try:
                    assert await asyncio.to_thread(logger_entered_event.wait, 3)
                    async with asyncio.timeout(3):
                        status_http_response = await http_protocol_client.get(
                            HTTP_API_BASE_PATH + "/status",
                            headers={"X-AstroPhoto-Local": "1"},
                        )
                        assert status_http_response.status == 200
                        assert not tool_call_task.done()
                finally:
                    logger_release_event.set()
                failed_tool_result = await tool_call_task
                assert failed_tool_result.is_error
                public_error_response_body = json.loads(failed_tool_result.content[0].text)
                assert public_error_response_body["error"]["code"] == expected_error_code
                assert logged_event_records == [
                    (
                        "mcp.tool_failed",
                        public_error_response_body["request_id"],
                    )
                ]
        finally:
            await isolated_application_instance.close_application_lifecycle()

    asyncio.run(verify_nonblocking_failure_logging())


def test_logging_exception_preserves_write_receipt(monkeypatch, capsys):
    def raise_warning_log_error(
        *logging_call_arguments,
        **logging_keyword_arguments,
    ):
        """Raise a logging failure containing a private diagnostic value."""
        raise OSError("private-log-detail")

    monkeypatch.setattr(
        entrypoints,
        "get_module_logger",
        lambda _: SimpleNamespace(warning=raise_warning_log_error),
    )
    request_id_attempt_records = []

    def raise_unconfirmed_write_error(validated_write_input):
        """Record the active request ID and raise an unconfirmed write error.

        Args:
            validated_write_input: Validated empty write-operation input.
        """
        request_id_attempt_records.append(get_current_request_id())
        raise WriteUnconfirmedError(public_error_details={"record_id": 12})

    async def verify_write_receipt_logging_failure():
        """Verify a logging exception preserves the write failure and request ID."""
        public_operation_catalog = PublicOperationCatalog(
            {"example": "Example"},
            [
                build_sample_operation(
                    "write",
                    operation_execution_callback=raise_unconfirmed_write_error,
                    is_read_only=False,
                )
            ],
        )
        async with Client(server.create_mcp_server(public_operation_catalog)) as mcp_protocol_client:
            write_tool_result = await mcp_protocol_client.call_tool(
                "call_tool",
                {"name": "write"},
                raise_on_error=False,
            )
            assert write_tool_result.is_error
            public_error_response_body = json.loads(write_tool_result.content[0].text)
            assert request_id_attempt_records == [public_error_response_body["request_id"]]
            assert public_error_response_body["request_id"]
            assert public_error_response_body["error"]["code"] == "WRITE_UNCONFIRMED"
            assert public_error_response_body["error"]["details"] == {"record_id": 12}
            fallback_log_output = capsys.readouterr().err
            assert public_error_response_body["request_id"] in fallback_log_output
            assert "private-log-detail" not in fallback_log_output

    asyncio.run(verify_write_receipt_logging_failure())


def test_overlapping_calls_restore_context_after_cancellation():
    async def verify_log_context_restoration():
        """Verify overlapping MCP calls restore the parent request context."""
        public_tool_controller = entrypoints.PublicToolController()
        middleware_context_record = SimpleNamespace(
            message=SimpleNamespace(name="call_tool"),
            fastmcp_context=None,
        )
        middleware_active_event = asyncio.Event()
        seen_request_ids = []

        async def wait_for_middleware_cancel(tool_middleware_context):
            """Record the active request ID and block until the task is cancelled.

            Args:
                tool_middleware_context: Middleware context supplied to the handler.
            """
            seen_request_ids.append(get_current_request_id())
            middleware_active_event.set()
            await asyncio.Event().wait()

        async def run_cancelled_middleware():
            """Run one middleware call that is cancelled by the overlapping call."""
            try:
                await public_tool_controller.on_call_tool(
                    middleware_context_record,
                    wait_for_middleware_cancel,
                )
            finally:
                assert get_current_request_id() == "parent"

        async def complete_middleware_call(tool_middleware_context):
            """Cancel the overlapping call and verify its request context.

            Args:
                tool_middleware_context: Middleware context supplied to the handler.
            """
            seen_request_ids.append(get_current_request_id())
            cancelled_call_task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await cancelled_call_task
            assert get_current_request_id() == seen_request_ids[1]
            return entrypoints.ToolResult(content="done")

        with bind_log_context(request_id="parent"):
            cancelled_call_task = asyncio.create_task(run_cancelled_middleware())
            await middleware_active_event.wait()
            await public_tool_controller.on_call_tool(
                middleware_context_record,
                complete_middleware_call,
            )
            assert get_current_request_id() == "parent"
        assert all(seen_request_ids)
        assert len(set(seen_request_ids + ["parent"])) == 3

    asyncio.run(verify_log_context_restoration())
