"""Integration checks for MCP client activity tracking and HTTP visibility."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastmcp import Client
from mcp_types import Implementation
from tests.support.http import create_route_test_client
from tests.support.listener import find_available_loopback_port

from astrophoto.api.middleware.security import RUNTIME_IDENTIFIER_HEADER
from astrophoto.api.registry import build_http_routes
from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.mcp.activity import ClientActivityRegistry
from astrophoto.mcp.entrypoints import PublicToolEntry
from astrophoto.mcp.lifecycle import McpListenerController


def build_activity_context(
    client_display_name="Example",
    client_version_text="1",
    *,
    transport_session_identifier="not-public",
):
    """Build the minimal middleware context consumed by client activity tracking."""
    return SimpleNamespace(
        fastmcp_context=SimpleNamespace(
            request_context=SimpleNamespace(
                session=SimpleNamespace(
                    client_params=SimpleNamespace(
                        client_info=SimpleNamespace(
                            name=client_display_name,
                            version=client_version_text,
                        )
                    )
                    if client_display_name is not None
                    else None
                )
            ),
            session_id=transport_session_identifier,
        )
    )


def test_unnamed_requests_pass_through_and_failures_are_released():
    async def verify_unnamed_activity_requests():
        """Verify unnamed requests pass through and failed wrappers release activity."""
        client_activity_registry = ClientActivityRegistry()

        async def return_successful_request(tool_middleware_context):
            """Assert active tracking before returning a successful tool result.

            Args:
                tool_middleware_context: Middleware context for one synthetic call.
            """
            assert client_activity_registry.read_activity_snapshot()[0].is_client_active
            return "ok"

        for middleware_context_record in (
            SimpleNamespace(fastmcp_context=None),
            build_activity_context(None),
            build_activity_context("   "),
        ):
            assert (
                await client_activity_registry.on_call_tool(
                    middleware_context_record,
                    return_successful_request,
                )
                == "ok"
            )

        async def dispatch_operation_failure(tool_middleware_context):
            """Raise an operation failure after checking the active display group.

            Args:
                tool_middleware_context: Middleware context for one synthetic call.
            """
            assert client_activity_registry.read_activity_snapshot()[0].client_display_name == "Example"
            raise RuntimeError("operation failed")

        with pytest.raises(RuntimeError, match="operation failed"):
            await client_activity_registry.on_call_tool(
                build_activity_context(client_version_text=""),
                dispatch_operation_failure,
            )
        assert [activity_snapshot_record.client_display_name for activity_snapshot_record in client_activity_registry.read_activity_snapshot()] == [
            "Example",
            None,
        ]
        assert not any(activity_snapshot_record.is_client_active for activity_snapshot_record in client_activity_registry.read_activity_snapshot())

    asyncio.run(verify_unnamed_activity_requests())


def test_overlap_cancellation_and_late_completion():
    async def verify_overlap_and_cancellation():
        """Verify overlapping calls and cancellation release activity counts."""
        client_activity_registry = ClientActivityRegistry()
        entered_call_queue = asyncio.Queue()
        release_call_event = asyncio.Event()

        async def wait_for_release(tool_middleware_context):
            """Block one synthetic tool call until the test releases it.

            Args:
                tool_middleware_context: Middleware context for one synthetic call.
            """
            entered_call_queue.put_nowait(True)
            await release_call_event.wait()

        activity_call_tasks = [
            asyncio.create_task(
                client_activity_registry.on_call_tool(
                    build_activity_context(),
                    wait_for_release,
                )
            )
            for _ in range(2)
        ]
        await entered_call_queue.get()
        await entered_call_queue.get()
        assert len(client_activity_registry.read_activity_snapshot()) == 1
        activity_call_tasks[0].cancel()
        with pytest.raises(asyncio.CancelledError):
            await activity_call_tasks[0]
        assert len(client_activity_registry.read_activity_snapshot()) == 1
        client_activity_registry.close_activity_tracker()
        assert not client_activity_registry.read_activity_snapshot()
        release_call_event.set()
        await activity_call_tasks[1]
        assert not client_activity_registry.read_activity_snapshot()

    asyncio.run(verify_overlap_and_cancellation())


@pytest.mark.parametrize("negotiated_protocol_mode", ["auto", "legacy"])
def test_two_real_clients_share_display_name_and_remain_recent(
    tmp_path,
    monkeypatch,
    negotiated_protocol_mode,
):
    mcp_listener_port = find_available_loopback_port()
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(mcp_listener_port))
    original_tool_run_method = PublicToolEntry.run

    async def verify_shared_client_activity():
        """Verify two real clients share one recent display-name group."""
        entered_call_queue = asyncio.Queue()

        async def wait_public_tool_execution(
            public_tool_entry_instance,
            raw_tool_arguments,
        ):
            """Pause one tool invocation until the test releases its gate.

            Args:
                public_tool_entry_instance: PublicToolEntry instance being invoked.
                raw_tool_arguments: Raw MCP tool arguments for this invocation.
            """
            execution_gate_event = asyncio.Event()
            entered_call_queue.put_nowait(execution_gate_event)
            await execution_gate_event.wait()
            return await original_tool_run_method(
                public_tool_entry_instance,
                raw_tool_arguments,
            )

        monkeypatch.setattr(PublicToolEntry, "run", wait_public_tool_execution)
        mcp_listener_controller = McpListenerController(is_trusted_local=True)
        isolated_application_context = AstroPhotoApplication(
            RuntimeAppSettings(library_root_path=tmp_path),
            is_trusted_local_host=True,
            mcp_listener_instance=mcp_listener_controller,
        )
        await isolated_application_context.start_application_lifecycle()
        await mcp_listener_controller.retry_listener_startup()
        listener_endpoint_url = (
            mcp_listener_controller.read_listener_details().listener_service_url
        )
        assert listener_endpoint_url == f"http://127.0.0.1:{mcp_listener_port}/mcp"
        runtime_request_headers = {
            "X-AstroPhoto-Local": "1",
            RUNTIME_IDENTIFIER_HEADER: isolated_application_context.application_runtime_context.application_runtime_identifier,
        }
        client_implementation_record = Implementation(name="Twin", version="2.7")
        try:
            async with create_route_test_client(
                *build_http_routes(isolated_application_context),
                application_runtime_context=isolated_application_context.application_runtime_context,
            ) as http_protocol_client:

                async def read_recent_client_activities():
                    """Read recent MCP clients through the runtime HTTP detail route."""
                    activity_response_payload = await http_protocol_client.get(
                        HTTP_API_BASE_PATH + "/mcp",
                        headers=runtime_request_headers,
                    )
                    assert activity_response_payload.status == 200
                    return (await activity_response_payload.json())["recent_clients"]

                async with (
                    Client(
                        listener_endpoint_url,
                        mode=negotiated_protocol_mode,
                        client_info=client_implementation_record,
                    ) as first_protocol_client,
                    Client(
                        listener_endpoint_url,
                        mode=negotiated_protocol_mode,
                        client_info=client_implementation_record,
                    ) as second_protocol_client,
                ):
                    assert await read_recent_client_activities() == []
                    tool_call_tasks = []
                    execution_gate_events = []
                    try:
                        for connected_protocol_client in (
                            first_protocol_client,
                            second_protocol_client,
                        ):
                            tool_call_tasks.append(
                                asyncio.create_task(
                                    connected_protocol_client.call_tool(
                                        "usage_guide",
                                        {},
                                    )
                                )
                            )
                            execution_gate_events.append(await asyncio.wait_for(entered_call_queue.get(), 3))
                        assert [
                            (
                                activity_snapshot_record["name"],
                                activity_snapshot_record["active"],
                            )
                            for activity_snapshot_record in await read_recent_client_activities()
                        ] == [("Twin", True)]
                        runtime_status_payload = await (
                            await http_protocol_client.get(
                                HTTP_API_BASE_PATH + "/status",
                                headers=runtime_request_headers,
                            )
                        ).json()
                        assert runtime_status_payload["mcp"] == {"status": "running"}
                        execution_gate_events[0].set()
                        await tool_call_tasks[0]
                        assert (await read_recent_client_activities())[0]["active"]
                        execution_gate_events[1].set()
                        await tool_call_tasks[1]
                        last_activity_snapshot = await read_recent_client_activities()
                        assert len(last_activity_snapshot) == 1
                        assert not last_activity_snapshot[0]["active"]
                        assert datetime.fromisoformat(last_activity_snapshot[0]["last_seen"]).tzinfo is not None
                    finally:
                        for execution_gate_event in execution_gate_events:
                            execution_gate_event.set()
                        await asyncio.gather(
                            *tool_call_tasks,
                            return_exceptions=True,
                        )
        finally:
            await isolated_application_context.close_application_lifecycle()
        assert not mcp_listener_controller.read_listener_details().recent_client_activities

    asyncio.run(verify_shared_client_activity())


def test_recent_activity_is_bounded_and_expires(monkeypatch):
    from astrophoto.mcp import activity

    current_timestamp_utc = datetime.now(UTC)
    monkeypatch.setattr(
        activity,
        "datetime",
        SimpleNamespace(now=lambda timezone_descriptor_record: current_timestamp_utc),
    )
    client_activity_registry = ClientActivityRegistry()

    async def verify_activity_retention_bounds():
        """Verify recent-client bounds and retention expiry."""

        async def complete_activity_request(_):
            """Complete one synthetic activity-tracked request."""
            return None

        for client_number_index in range(12):
            await client_activity_registry.on_call_tool(
                build_activity_context(str(client_number_index)),
                complete_activity_request,
            )
        await client_activity_registry.on_call_tool(
            build_activity_context("4"),
            complete_activity_request,
        )

    asyncio.run(verify_activity_retention_bounds())
    activity_snapshot_records = client_activity_registry.read_activity_snapshot()
    assert len(activity_snapshot_records) == 10
    assert activity_snapshot_records[0].client_display_name == "4"
    current_timestamp_utc += timedelta(minutes=30)
    assert not client_activity_registry.read_activity_snapshot()
