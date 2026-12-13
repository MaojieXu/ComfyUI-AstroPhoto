"""Tool and transport events reach the host sink with a shared trace."""

import asyncio
import json
from uuid import uuid4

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
    from tests.mcp.support import HOST_URL, canvas_services

    events = []
    command = str(uuid4())

    async def exercise():
        server = create_server(HOST_URL, services=canvas_services(str(uuid4()), []),
                               event_sink=events.append)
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
