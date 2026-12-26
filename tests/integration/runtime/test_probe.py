"""Real HTTP, Streamable HTTP MCP and PostgreSQL; only the host event sink is a test double."""

import asyncio
import json
from threading import Barrier, Event

from tests.support.postgres import open_postgres_connection
from tests.support.probe import IsolatedProbeService
from tests.support.runtime_http import open_isolated_runtime

from astrophoto.api.middleware.security import (
    INSTANCE_IDENTIFIER_HEADER,
    RUNTIME_IDENTIFIER_HEADER,
)
from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.host.events import MCP_ACTIVITY_EVENT, RESOURCE_CHANGED_EVENT

PROBE_HTTP_PATH = HTTP_API_BASE_PATH + "/test/probe"


async def read_probe_record(test_http_client, request_header_values):
    """Read and validate the test probe record through HTTP.

    Args:
        test_http_client: HTTP client bound to the isolated host instance.
        request_header_values: Host authentication and identity headers.

    Returns:
        Decoded probe record with request metadata removed.
    """
    probe_http_response = await test_http_client.get(
        PROBE_HTTP_PATH,
        headers=request_header_values,
    )
    assert probe_http_response.status == 200
    probe_record_payload = await probe_http_response.json()
    assert probe_record_payload.pop("request_id") == probe_http_response.headers["X-Request-ID"]
    return probe_record_payload


async def write_probe_record(test_mcp_client, probe_update_payload):
    """Submit one probe update through the raw MCP tool call.

    Args:
        test_mcp_client: MCP client bound to the isolated host instance.
        probe_update_payload: Probe value and expected version arguments.

    Returns:
        MCP call result for the update request.
    """
    return await test_mcp_client.call_tool(
        "call_tool",
        {"name": "probe_set", "arguments": probe_update_payload},
        raise_on_error=False,
    )


def test_shared_record_and_scoped_events(tmp_path, monkeypatch):
    async def run_shared_probe_scenario():
        """Exercise shared probe records, domain routes, and scoped events."""
        published_event_queue = asyncio.Queue()
        running_event_loop = asyncio.get_running_loop()

        def capture_host_event(event_name_text, event_payload_record):
            """Queue resource change events for assertions on the test loop.

            Args:
                event_name_text: Published host event name.
                event_payload_record: Published host event payload.
            """
            if event_name_text == RESOURCE_CHANGED_EVENT:
                running_event_loop.call_soon_threadsafe(
                    published_event_queue.put_nowait,
                    (event_name_text, event_payload_record),
                )

        async with open_isolated_runtime(
            tmp_path,
            monkeypatch,
            capture_host_event,
            should_enable_probe_extension=True,
        ) as (test_http_client, test_mcp_client, request_header_values):
            expected_change_event = (
                "astrophoto.resources.changed",
                {
                    "runtime_id": request_header_values[RUNTIME_IDENTIFIER_HEADER],
                    "instance_id": request_header_values[INSTANCE_IDENTIFIER_HEADER],
                    "scope": "equipment",
                },
            )
            assert await read_probe_record(test_http_client, request_header_values) == {
                "value": "before",
                "row_version": 1,
            }
            assert (
                await test_http_client.get(
                    HTTP_API_BASE_PATH + "/equipment",
                    headers=request_header_values,
                )
            ).status == 404
            assert (
                await test_http_client.get(
                    HTTP_API_BASE_PATH + "/equipment-setups",
                    headers=request_header_values,
                )
            ).status == 404
            assert (
                await (
                    await test_http_client.get(
                        HTTP_API_BASE_PATH + "/status",
                        headers=request_header_values,
                    )
                ).json()
            )["capabilities"] == {}
            assert (
                await test_mcp_client.call_tool(
                    "call_tool",
                    {"name": "equipment_list"},
                    raise_on_error=False,
                )
            ).is_error
            probe_update_payload = {"value": "after", "expected_version": 1}
            denied_http_response = await test_http_client.patch(
                PROBE_HTTP_PATH,
                headers={**request_header_values, INSTANCE_IDENTIFIER_HEADER: "other"},
                json=probe_update_payload,
            )
            assert denied_http_response.status == 409
            invalid_http_response = await test_http_client.patch(
                PROBE_HTTP_PATH,
                headers=request_header_values,
                json={**probe_update_payload, "extra": 2},
            )
            assert invalid_http_response.status == 422
            assert not (
                await write_probe_record(
                    test_mcp_client,
                    {"value": "before", "expected_version": 1},
                )
            ).is_error
            assert published_event_queue.empty()
            changed_mcp_result = await write_probe_record(test_mcp_client, probe_update_payload)
            assert await asyncio.wait_for(published_event_queue.get(), 2) == expected_change_event
            assert (
                await read_probe_record(test_http_client, request_header_values)
                == changed_mcp_result.structured_content
                == {"value": "after", "row_version": 2}
            )
            reverse_http_response = await test_http_client.patch(
                PROBE_HTTP_PATH,
                headers=request_header_values,
                json={"value": "reverse", "expected_version": 2},
            )
            assert reverse_http_response.status == 200
            assert await asyncio.wait_for(published_event_queue.get(), 2) == expected_change_event
            read_mcp_result = await test_mcp_client.call_tool(
                "call_tool",
                {"name": "probe_get"},
            )
            assert (
                read_mcp_result.structured_content
                == await read_probe_record(test_http_client, request_header_values)
                == {"value": "reverse", "row_version": 3}
            )
            assert published_event_queue.empty()

    asyncio.run(run_shared_probe_scenario())


def test_same_version_race_has_one_commit_and_one_event(tmp_path, monkeypatch):
    recorded_event_payloads = []
    concurrent_race_barrier = Barrier(2, timeout=5)
    original_probe_update_method = IsolatedProbeService.update_probe_record

    def wait_before_probe_update(
        probe_service_instance,
        *probe_update_arguments,
        **update_keyword_arguments,
    ):
        """Synchronize competing probe updates before delegating the write.

        Args:
            probe_service_instance: Probe instance receiving the update.
            probe_update_arguments: Positional probe update arguments.
            update_keyword_arguments: Keyword probe update arguments.

        Returns:
            Updated probe record from the original probe implementation.
        """
        concurrent_race_barrier.wait()
        return original_probe_update_method(
            probe_service_instance,
            *probe_update_arguments,
            **update_keyword_arguments,
        )

    monkeypatch.setattr(
        IsolatedProbeService,
        "update_probe_record",
        wait_before_probe_update,
    )

    async def run_concurrent_probe_scenario():
        """Exercise racing HTTP and MCP updates against one expected version."""
        async with open_isolated_runtime(
            tmp_path,
            monkeypatch,
            lambda event_name_text, event_payload_record: (
                recorded_event_payloads.append(event_payload_record) if event_name_text == RESOURCE_CHANGED_EVENT else None
            ),
            should_enable_probe_extension=True,
        ) as (
            test_http_client,
            test_mcp_client,
            request_header_values,
        ):
            http_update_response, mcp_update_result = await asyncio.gather(
                test_http_client.patch(
                    PROBE_HTTP_PATH,
                    headers=request_header_values,
                    json={"value": "http", "expected_version": 1},
                ),
                write_probe_record(
                    test_mcp_client,
                    {"value": "mcp", "expected_version": 1},
                ),
            )
            assert http_update_response.status in (200, 409)
            assert mcp_update_result.is_error == (http_update_response.status == 200)
            conflict_response_payload = (
                json.loads(mcp_update_result.content[0].text) if mcp_update_result.is_error else await http_update_response.json()
            )
            assert conflict_response_payload["error"]["code"] == "REVISION_CONFLICT"
            assert len(recorded_event_payloads) == 1
            current_probe_record = await read_probe_record(
                test_http_client,
                request_header_values,
            )
            assert current_probe_record == {
                "value": "http" if mcp_update_result.is_error else "mcp",
                "row_version": 2,
            }
            assert (await test_mcp_client.call_tool("call_tool", {"name": "probe_get"})).structured_content == current_probe_record

    asyncio.run(run_concurrent_probe_scenario())


def test_delivery_failure_does_not_repeat_or_reject_commits(tmp_path, monkeypatch):
    delivery_attempt_payloads = []

    def raise_resource_change_delivery_error(event_name_text, event_payload_record):
        """Simulate host event delivery failure after the database commit.

        Args:
            event_name_text: Published host event name.
            event_payload_record: Published event payload to record.
        """
        if event_name_text != RESOURCE_CHANGED_EVENT:
            return
        delivery_attempt_payloads.append(event_payload_record)
        raise RuntimeError("private event failure")

    async def run_delivery_failure_scenario():
        """Verify event delivery failures do not repeat or reject commits."""
        async with open_isolated_runtime(
            tmp_path,
            monkeypatch,
            raise_resource_change_delivery_error,
            should_enable_probe_extension=True,
        ) as (test_http_client, test_mcp_client, request_header_values):
            assert not (
                await write_probe_record(
                    test_mcp_client,
                    {"value": "mcp", "expected_version": 1},
                )
            ).is_error
            http_update_response = await test_http_client.patch(
                PROBE_HTTP_PATH,
                headers=request_header_values,
                json={"value": "http", "expected_version": 2},
            )
            assert http_update_response.status == 200
            assert await read_probe_record(test_http_client, request_header_values) == {
                "value": "http",
                "row_version": 3,
            }
            assert len(delivery_attempt_payloads) == 2

    asyncio.run(run_delivery_failure_scenario())
    combined_log_text = "".join(log_file_path.read_text(encoding="utf-8") for log_file_path in (tmp_path / "logs").glob("*.jsonl"))
    assert "private event failure" not in combined_log_text


def test_default_host_does_not_offer_probe(tmp_path, monkeypatch):
    async def run_default_host_scenario():
        """Confirm the production host does not expose test probes."""
        async with open_isolated_runtime(
            tmp_path,
            monkeypatch,
            lambda *_: None,
            should_enable_probe_extension=False,
        ) as (test_http_client, test_mcp_client, request_header_values):
            runtime_status_payload = await (
                await test_http_client.get(
                    HTTP_API_BASE_PATH + "/status",
                    headers={"X-AstroPhoto-Local": "1"},
                )
            ).json()
            assert runtime_status_payload["runtime_id"] == request_header_values[RUNTIME_IDENTIFIER_HEADER]
            assert runtime_status_payload["storage"]["instance_id"] == request_header_values[INSTANCE_IDENTIFIER_HEADER]
            assert runtime_status_payload["storage"]["status"] == "ready"
            mcp_details_payload = await (
                await test_http_client.get(
                    HTTP_API_BASE_PATH + "/mcp",
                    headers=request_header_values,
                )
            ).json()
            assert mcp_details_payload["status"] == "running"
            assert (
                await test_http_client.get(
                    PROBE_HTTP_PATH,
                    headers=request_header_values,
                )
            ).status == 404
            assert (
                await test_http_client.patch(
                    PROBE_HTTP_PATH,
                    headers=request_header_values,
                    json={},
                )
            ).status == 404
            tool_category_records = (await test_mcp_client.call_tool("list_tool_categories", {})).structured_content["categories"]
            assert {tool_category_record["name"] for tool_category_record in tool_category_records} == {
                "equipment",
                "assets",
                "node_preview",
                "workflow",
            }
            hidden_probe_result = await write_probe_record(
                test_mcp_client,
                {"value": "hidden", "expected_version": 1},
            )
            assert hidden_probe_result.is_error and json.loads(hidden_probe_result.content[0].text)["error"]["code"] == "UNKNOWN_TOOL"

    asyncio.run(run_default_host_scenario())


def test_activity_during_write_is_not_commit(tmp_path, monkeypatch):
    original_probe_update_method = IsolatedProbeService.update_probe_record
    write_paused_event = Event()
    write_release_event = Event()

    def wait_before_commit():
        """Pause the probe commit until the test finishes observing activity."""
        write_paused_event.set()
        assert write_release_event.wait(8)

    def wait_for_probe_commit(
        probe_service_instance,
        updated_probe_value,
        expected_probe_row_version,
    ):
        """Pause one probe update before its commit callback runs.

        Args:
            probe_service_instance: Probe instance receiving the update.
            updated_probe_value: Replacement probe value text.
            expected_probe_row_version: Expected current row version.

        Returns:
            Updated probe record after the test releases the commit.
        """
        return original_probe_update_method(
            probe_service_instance,
            updated_probe_value,
            expected_probe_row_version,
            before_commit_callback=wait_before_commit,
        )

    monkeypatch.setattr(
        IsolatedProbeService,
        "update_probe_record",
        wait_for_probe_commit,
    )

    async def run_activity_scenario():
        """Verify MCP activity is not treated as a committed probe change."""
        running_event_loop = asyncio.get_running_loop()
        mcp_activity_queue = asyncio.Queue()
        resource_change_payloads = []

        def capture_host_event(event_name_text, event_payload_record):
            """Route activity and resource change events to test collectors.

            Args:
                event_name_text: Published host event name.
                event_payload_record: Published host event payload.
            """
            if event_name_text == MCP_ACTIVITY_EVENT:
                running_event_loop.call_soon_threadsafe(
                    mcp_activity_queue.put_nowait,
                    event_payload_record,
                )
            elif event_name_text == RESOURCE_CHANGED_EVENT:
                resource_change_payloads.append(event_payload_record)

        async with open_isolated_runtime(
            tmp_path,
            monkeypatch,
            capture_host_event,
            should_enable_probe_extension=True,
        ) as (_, test_mcp_client, request_header_values):
            background_mcp_task = asyncio.create_task(
                write_probe_record(
                    test_mcp_client,
                    {"value": "activity", "expected_version": 1},
                )
            )
            try:
                assert await asyncio.to_thread(write_paused_event.wait, 3)
                assert await asyncio.wait_for(mcp_activity_queue.get(), 3) == {
                    "runtime_id": request_header_values[RUNTIME_IDENTIFIER_HEADER]
                }
                assert not resource_change_payloads
            finally:
                write_release_event.set()
            assert not (await background_mcp_task).is_error
            assert resource_change_payloads == [
                {
                    "runtime_id": request_header_values[RUNTIME_IDENTIFIER_HEADER],
                    "instance_id": request_header_values[INSTANCE_IDENTIFIER_HEADER],
                    "scope": "equipment",
                }
            ]

    asyncio.run(run_activity_scenario())


def test_database_swapped_while_idle_rejects_both_adapters(tmp_path, monkeypatch):
    resource_change_payloads = []

    def capture_host_event(event_name_text, event_payload_record):
        """Record resource change events observed during database swap.

        Args:
            event_name_text: Published host event name.
            event_payload_record: Published host event payload.
        """
        if event_name_text == RESOURCE_CHANGED_EVENT:
            resource_change_payloads.append(event_payload_record)

    async def run_database_swap_scenario():
        """Verify both adapters reject a changed library identity."""
        isolated_library_root = tmp_path / "owner"
        async with open_isolated_runtime(
            isolated_library_root,
            monkeypatch,
            capture_host_event,
            should_enable_probe_extension=True,
        ) as (test_http_client, test_mcp_client, request_header_values):
            assert await read_probe_record(test_http_client, request_header_values) == {
                "value": "before",
                "row_version": 1,
            }
            with open_postgres_connection(
                isolated_library_root,
                is_administrator_login=True,
                is_write_enabled=True,
            ) as administrator_database_connection:
                administrator_database_connection.execute("UPDATE storage_identity SET library_instance_id='other'")
            blocked_probe_update = {"value": "must-not-write", "expected_version": 1}
            for http_error_response in (
                await test_http_client.get(
                    PROBE_HTTP_PATH,
                    headers=request_header_values,
                ),
                await test_http_client.patch(
                    PROBE_HTTP_PATH,
                    headers=request_header_values,
                    json=blocked_probe_update,
                ),
            ):
                assert http_error_response.status == 503
                assert (await http_error_response.json())["error"]["code"] == ("DATABASE_IDENTITY_MISMATCH")
            for adapter_error_result in (
                await test_mcp_client.call_tool(
                    "call_tool",
                    {"name": "probe_get"},
                    raise_on_error=False,
                ),
                await write_probe_record(test_mcp_client, blocked_probe_update),
            ):
                assert adapter_error_result.is_error
                assert adapter_error_result.structured_content["error"]["code"] == "DATABASE_IDENTITY_MISMATCH"
            with open_postgres_connection(isolated_library_root) as read_database_connection:
                assert read_database_connection.execute("SELECT value,row_version FROM harness.probe").fetchall() == [("before", 1)]
        assert resource_change_payloads == []

    asyncio.run(run_database_swap_scenario())
