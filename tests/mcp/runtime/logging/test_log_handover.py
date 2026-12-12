"""Tool and transport events reach the host sink with a shared trace."""

import asyncio
import json
from uuid import uuid4

import httpx
from fastmcp import Client

from astrophoto.mcp.server import create_server


def test_tool_and_transport_events_reach_the_host_sink():
    request_id, command_id = str(uuid4()), str(uuid4())
    seen = []

    request_traces = []

    def respond(request):
        request_traces.append(request.headers["traceparent"].split("-")[1])
        if len(request_traces) == 2:
            raise httpx.ConnectError("private networking details", request=request)
        return httpx.Response(200, headers={"X-Request-ID": request_id},
                              json={"session_id": str(uuid4()), "command_id": command_id,
                                    "state": "completed"})

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond),
                               event_sink=seen.append)
        async with Client(server) as client:
            for fails in (False, True):
                result = await client.call_tool(
                    "call_tool", {"name": "canvas_command_status", "arguments": {"command_id": command_id}},
                    raise_on_error=False)
                assert result.is_error is fails

    asyncio.run(exercise())
    tools = [row for row in seen if row["event_name"] == "mcp.tool"]
    public_calls = [row for row in tools if row["attrs"]["tool_name"] == "call_tool"]
    assert [(row["phase"], row["outcome"]) for row in public_calls] == [
        ("started", None), ("finished", "succeeded"), ("started", None), ("finished", "failed")]
    for begin, end in (public_calls[:2], public_calls[2:]):
        assert begin["ids"]["mcp_call_id"] == end["ids"]["mcp_call_id"]
        assert json.loads(begin["attrs"]["arguments_json"]) == {
            "name": "canvas_command_status", "arguments": {"command_id": command_id}}
        assert begin["attrs"]["arguments_truncated"] is False
        assert "arguments_json" not in end["attrs"]
    success, = [row for row in tools
                if row["attrs"]["tool_name"] == "canvas_command_status" and row["outcome"] == "succeeded"]
    assert success["phase"] == "finished" and success["outcome"] == "succeeded"
    assert success["attrs"]["tool_name"] == "canvas_command_status"
    assert success["ids"]["trace_id"] == request_traces[0]
    transport, = [row for row in seen if row["event_name"] == "mcp.http"]
    assert transport["ids"]["trace_id"] == request_traces[1]
    assert transport["phase"] == "finished"
    assert transport["error_code"] == "MCP_HOST_TRANSPORT_FAILED"
    assert transport["reason_code"] == "host_transport_failed"
    assert "private networking details" not in str(seen)


def test_a_standalone_server_writes_no_files(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_MCP_LOG_DATA_ROOT", str(tmp_path / "unopened"))

    async def exercise():
        async with Client(create_server("http://127.0.0.1:1")) as client:
            await client.list_tools()

    asyncio.run(exercise())
    assert not (tmp_path / "unopened").exists()


def test_unknown_tool_is_a_rejected_tool_event():
    seen = []

    async def exercise():
        server = create_server("http://127.0.0.1:8188", event_sink=seen.append)
        async with Client(server) as client:
            result = await client.call_tool("call_tool", {"name": "missing_tool", "arguments": {}},
                                            raise_on_error=False)
            assert result.is_error

    asyncio.run(exercise())
    begin, rejected = [row for row in seen if row["event_name"] == "mcp.tool"]
    assert (begin["phase"], rejected["phase"]) == ("started", "finished")
    assert begin["ids"]["mcp_call_id"] == rejected["ids"]["mcp_call_id"]
    assert rejected["outcome"] == "rejected"
    assert rejected["error_code"] == "MCP_TOOL_NOT_REGISTERED"
