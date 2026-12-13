"""Tool and transport events reach the host sink with a shared trace."""

import asyncio
import json
from uuid import uuid4

import httpx
from fastmcp import Client

from astrophoto.mcp.server import create_server


def test_direct_workflow_events_reach_the_host_sink():
    from types import SimpleNamespace
    from astrophoto.core.errors import FailureEvidence, StorageError

    task_id = str(uuid4())
    seen = []
    calls = []

    async def status(query):
        calls.append(query)
        if len(calls) == 2:
            raise StorageError("HOST_JOB_UNAVAILABLE", diagnostic=FailureEvidence(
                "read_host_job", "host_job_interface_unavailable"))
        return {"task_id": task_id, "state": "completed", "outputs": []}

    async def exercise():
        services = SimpleNamespace(workflow=SimpleNamespace(execution_status=status))
        server = create_server("http://127.0.0.1:8188", services=services, event_sink=seen.append)
        async with Client(server) as client:
            for fails in (False, True):
                result = await client.call_tool(
                    "call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}},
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
            "name": "workflow_status", "arguments": {"task_id": task_id}}
        assert begin["attrs"]["arguments_truncated"] is False
        assert "arguments_json" not in end["attrs"]
    success, = [row for row in tools
                if row["attrs"]["tool_name"] == "workflow_status" and row["outcome"] == "succeeded"]
    assert success["phase"] == "finished" and success["outcome"] == "succeeded"
    assert success["attrs"]["tool_name"] == "workflow_status"
    assert success["ids"]["trace_id"]
    assert calls == [{"task_id": task_id}] * 2
    assert any(row["error_code"] == "HOST_JOB_UNAVAILABLE" and row["stage"] == "read_host_job"
               for row in tools)
    assert not any(row["event_name"] == "mcp.http" for row in seen)


def test_canvas_receipt_failure_reaches_host_with_direct_lookup_evidence():
    from tests.mcp.support import HOST_INSTANCE, HOST_URL, canvas_services

    events = []
    command = str(uuid4())

    def reject_http(request):
        raise AssertionError(f"Unexpected HTTP {request.method} for a direct receipt lookup")

    async def exercise():
        server = create_server(HOST_URL, host_instance_id=HOST_INSTANCE, services=canvas_services(str(uuid4()), []),
                               transport=httpx.MockTransport(reject_http), event_sink=events.append)
        async with Client(server) as client:
            result = await client.call_tool("call_tool", {
                "name": "canvas_command_status", "arguments": {"command_id": command}}, raise_on_error=False)
            assert result.is_error and "CANVAS_COMMAND_UNKNOWN" in result.content[0].text

    asyncio.run(exercise())
    failure, = [event for event in events if event["event_name"] == "mcp.tool"
                and event["attrs"]["tool_name"] == "canvas_command_status" and event["phase"] == "finished"]
    assert failure["error_code"] == "CANVAS_COMMAND_UNKNOWN"
    assert failure["stage"] == "resolve_canvas_command"
    assert failure["reason_code"] == "lookup_missing"
    assert failure["ids"]["trace_id"] and failure["ids"]["mcp_call_id"]
    assert not any(event["event_name"] == "mcp.http" for event in events)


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


def test_http_transport_retains_trace_and_sanitizes_failure():
    from fastmcp import FastMCP
    from astrophoto.mcp.api.http import PublicHTTP
    from astrophoto.mcp.runtime.runlog import RunLog, ToolRunLog

    events, traces = [], []

    def respond(request):
        traces.append(request.headers["traceparent"].split("-")[1])
        if len(traces) == 2:
            raise httpx.ConnectError("private networking details", request=request)
        return httpx.Response(200, json={"ok": True})

    server = FastMCP("transport")
    server.add_middleware(ToolRunLog(RunLog(events.append)))
    api = PublicHTTP("http://127.0.0.1:8188", httpx.MockTransport(respond))

    @server.tool
    async def probe():
        return await api.request_object("GET", "status")

    async def exercise():
        async with Client(server) as client:
            await client.call_tool("probe")
            failed = await client.call_tool("probe", raise_on_error=False)
            assert failed.is_error and "private networking details" not in str(failed.content)

    asyncio.run(exercise())
    success, = [row for row in events if row["outcome"] == "succeeded"]
    transport, = [row for row in events if row["event_name"] == "mcp.http"]
    assert success["ids"]["trace_id"] == traces[0]
    assert transport["ids"]["trace_id"] == traces[1]
    assert transport["error_code"] == "MCP_HOST_TRANSPORT_FAILED"
    assert transport["reason_code"] == "host_transport_failed"
    assert "private networking details" not in str(events)
