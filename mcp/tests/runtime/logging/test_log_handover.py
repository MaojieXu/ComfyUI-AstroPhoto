"""Tool and transport events reach the host sink with a shared trace."""

import asyncio
from uuid import uuid4

import httpx
from fastmcp import Client

from astrophoto_mcp.server import create_server


def test_tool_and_transport_events_reach_the_host_sink():
    request_id = str(uuid4())
    seen = []

    def respond(request):
        if len([row for row in seen if row["event_name"] == "mcp.tool" and row["phase"] == "started"]) > 1:
            raise httpx.ConnectError("private networking details", request=request)
        return httpx.Response(201, headers={"X-Request-ID": request_id},
                              json={"id": str(uuid4()), "name": "private name", "revision": 1})

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond),
                               event_sink=seen.append)
        async with Client(server) as client:
            for _ in range(2):
                result = await client.call_tool(
                    "call_tool", {"name": "project_create", "arguments": {"name": "private name"}},
                    raise_on_error=False)
                assert result.is_error is (len(seen) > 0 and any(
                    row["outcome"] == "failed" for row in seen if row["phase"] == "finished"))

    asyncio.run(exercise())
    tools = [row for row in seen if row["event_name"] == "mcp.tool"]
    started = [row for row in tools if row["phase"] == "started"]
    finished = [row for row in tools if row["phase"] == "finished"]
    assert len(started) == len(finished) == 2
    assert [row["ids"]["trace_id"] for row in started] == [row["ids"]["trace_id"] for row in finished]
    assert all(row["attrs"]["tool_name"] == "project_create" for row in tools)
    assert "private name" not in str(seen)
    transport = [row for row in seen if row["event_name"] == "mcp.http" and row["phase"] == "finished"]
    assert any(row["error_code"] == "MCP_HOST_TRANSPORT_FAILED"
               and row["reason_code"] == "host_transport_failed" for row in transport)
    assert any(row["ids"].get("request_id") == request_id for row in transport if row["outcome"] == "succeeded")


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
    rejected = [row for row in seen if row["event_name"] == "mcp.tool" and row["phase"] == "finished"]
    assert rejected[0]["outcome"] == "rejected"
    assert rejected[0]["error_code"] == "MCP_TOOL_NOT_REGISTERED"
