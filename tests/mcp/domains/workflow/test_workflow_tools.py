import asyncio
from uuid import uuid4

from types import SimpleNamespace

from astrophoto.core.errors import StorageError
import pytest
from fastmcp import Client

from astrophoto.mcp.server import create_server


def server_for(**calls):
    service = SimpleNamespace(**calls)
    return create_server("http://127.0.0.1:8188", services=SimpleNamespace(canvas=service, workflow=service))


def test_workflow_recovers_task_receipt_and_cancels_only_selected_pending_job():
    choice, other = str(uuid4()), str(uuid4())
    queue = {choice, other}
    cancelled = []

    async def execution_status(query):
        request_id = query.get("request_id")
        task_id = query.get("task_id") or request_id
        return {"task_id": task_id, "outputs": [], "state": "pending" if task_id in queue else "cancelled",
                **({"request_id": request_id} if request_id else {})}

    async def execution_cancel(task_id):
        cancelled.append(task_id)
        existed = task_id in queue
        queue.discard(task_id)
        return {"task_id": task_id, "cancel_requested": existed, "state": "cancelled"}

    async def run():
        async with Client(server_for(execution_status=execution_status, execution_cancel=execution_cancel)) as client:
            async def call(name, **arguments):
                return (await client.call_tool("call_tool", {"name": name, "arguments": arguments})).data

            assert (await call("workflow_status", request_id=choice))["task_id"] == choice
            assert (await call("workflow_cancel", task_id=choice))["cancel_requested"] is True
            assert (await call("workflow_status", task_id=choice))["state"] == "cancelled"
            assert (await call("workflow_status", task_id=other))["state"] == "pending"
            assert cancelled == [choice]

    asyncio.run(run())


def test_workflow_status_recovers_evicted_receipt_and_resolves_siril_output():
    task_id, output_id, foreign_id = (str(uuid4()) for _ in range(3))
    available = {output_id}

    item = {"artifact_id": f"{task_id}:0", "node_id": "7", "media_type": "fits", "output_id": output_id}

    async def execution_status(query):
        assert query == {"request_id": task_id}
        return {"task_id": task_id, "request_id": task_id, "state": "completed", "outputs": [item]}

    async def artifact(identifier):
        if identifier != item["artifact_id"]:
            raise StorageError("ARTIFACT_NOT_FOUND")
        return {"metadata": {**item, "size": 2880},
                "availability": "available" if output_id in available else "missing"}

    async def run():
        async with Client(server_for(execution_status=execution_status, artifact=artifact)) as client:
            async def call(name, **arguments):
                return (await client.call_tool("call_tool", {"name": name, "arguments": arguments})).data

            status = await call("workflow_status", request_id=task_id)
            assert status["state"] == "completed" and status["task_id"] == task_id
            assert len(status["outputs"]) == 1 and status["outputs"][0]["output_id"] == output_id
            artifact_id = status["outputs"][0]["artifact_id"]
            resolved = await call("artifact_get", artifact_id=artifact_id)
            assert resolved["availability"] == "available" and resolved["metadata"]["size"] == 2880
            available.clear()
            assert (await call("artifact_get", artifact_id=artifact_id))["availability"] == "missing"
            invalid = await client.call_tool("call_tool", {"name": "artifact_get", "arguments": {
                "artifact_id": foreign_id + ":0"}}, raise_on_error=False)
            assert invalid.is_error

    asyncio.run(run())


@pytest.mark.parametrize(("state", "details"), [
    ("partial", {"sync_state": "failed", "error": "WORKFLOW_SYNC_FAILED", "file_revision": "a" * 64}),
    ("unconfirmed", {"error": "WORKFLOW_RESULT_UNCONFIRMED", "intended_file_revision": "a" * 64}),
])
def test_workflow_import_preserves_file_receipt(state, details):
    session, command = str(uuid4()), str(uuid4())

    async def dispatch(page, payload, identifier):
        assert identifier == command
        assert page == session
        return {"state": state, "path": "saved.json", **details,
                                             "session_id": session, "command_id": command}

    async def run():
        async with Client(server_for(dispatch=dispatch)) as client:
            result = (await client.call_tool("call_tool", {"name": "workflow_import", "arguments": {
                "session_id": session, "request_id": command, "path": "saved.json",
                "workflow": {"version": 0.4, "nodes": []},
            }})).data
            assert result["state"] == state and result["path"] == "saved.json"
            assert all(result[key] == value for key, value in details.items())

    asyncio.run(run())


def test_workflow_status_reports_invalid_host_job_json_instead_of_unknown():
    task_id = str(uuid4())

    async def execution_status(query):
        assert query == {"task_id": task_id}
        raise StorageError("INVALID_RESPONSE")

    async def run():
        async with Client(server_for(execution_status=execution_status)) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}},
                                            raise_on_error=False)
            assert result.is_error
            assert "INVALID_RESPONSE" in str(result.content)
            assert "not json" not in str(result.content)

    asyncio.run(run())


@pytest.mark.parametrize("receipt", [
    {"state": "completed"}, {"state": "completed", "task_id": "not-a-uuid"},
    {"state": "unconfirmed", "task_id": "different"}, {"state": []}, {"state": "rejected"},
    {"state": "unconfirmed", "command_id": "different"}, {"state": "unconfirmed", "request_id": "different"},
])
def test_workflow_status_rejects_invalid_submission_receipt(receipt):
    request_id = str(uuid4())
    calls = []

    async def execution_status(query):
        assert query == {"request_id": request_id}
        calls.append(query)
        return {"command_id": request_id, "request_id": request_id,
                                             "action": "workflow_run", **receipt}

    async def run():
        async with Client(server_for(execution_status=execution_status)) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"request_id": request_id}},
                                            raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in str(result.content)
        assert calls == [{"request_id": request_id}]

    asyncio.run(run())


def test_workflow_run_rejects_receipt_for_another_task():
    request_id, other_id, session_id, target_id, revision = (str(uuid4()) for _ in range(5))

    async def dispatch(page, payload, identifier):
        assert identifier == request_id
        assert page == session_id
        return {"command_id": request_id, "action": "workflow_run", "state": "completed",
                                         "session_id": session_id, "task_id": other_id}

    async def run():
        async with Client(server_for(dispatch=dispatch)) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_run", "arguments": {
                "session_id": session_id, "target_id": target_id, "expected_revision": revision,
                "request_id": request_id}}, raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in str(result.content)
            assert "original host" in str(result.content)

    asyncio.run(run())


def test_workflow_status_preserves_confirmed_rejection():
    request_id = str(uuid4())
    calls = []

    async def execution_status(query):
        assert query == {"request_id": request_id}
        calls.append(query)
        return {"command_id": request_id, "request_id": request_id,
                                         "action": "workflow_run", "state": "rejected", "error": "GRAPH_CONFLICT"}

    async def run():
        async with Client(server_for(execution_status=execution_status)) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"request_id": request_id}})
            assert result.data["state"] == "rejected" and result.data["error"] == "GRAPH_CONFLICT"
        assert calls == [{"request_id": request_id}]

    asyncio.run(run())


def test_workflow_status_preserves_siril_artifact_cleanup_state():
    task_id, output_id = str(uuid4()), str(uuid4())

    async def execution_status(query):
        assert query == {"task_id": task_id}
        return {"task_id": task_id, "state": "completed", "outputs": [
                {"artifact_id": f"{task_id}:0", "node_id": "7", "output_id": output_id,
                 "media_type": "txt", "cleanup_pending": True},
            ]}

    async def run():
        async with Client(server_for(execution_status=execution_status)) as client:
            result = (await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}})).data
            assert result["outputs"][0]["output_id"] == output_id
            assert result["outputs"][0]["cleanup_pending"] is True

    asyncio.run(run())


@pytest.mark.parametrize("fields", [
    {}, {"state": []}, {"state": "unexpected", "outputs": []}, {"state": "completed"},
    {"state": "completed", "outputs": None}, {"state": "pending", "outputs": {}},
])
def test_workflow_status_rejects_malformed_host_job(fields):
    task_id = str(uuid4())

    async def execution_status(query):
        assert query == {"task_id": task_id}
        return {"task_id": task_id, **fields}

    async def run():
        async with Client(server_for(execution_status=execution_status)) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}},
                                            raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in str(result.content)

    asyncio.run(run())


def test_workflow_cancel_rejects_malformed_receipt():
    task_id = str(uuid4())

    async def execution_cancel(identifier):
        assert identifier == task_id
        return {"task_id": task_id, "cancel_requested": "yes", "state": "cancelled"}

    async def run():
        async with Client(server_for(execution_cancel=execution_cancel)) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_cancel", "arguments": {"task_id": task_id}},
                                            raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in str(result.content)

    asyncio.run(run())


@pytest.mark.parametrize("outputs", [
    [{"node_id": "7", "media_type": "fits", "output_id": "not-a-uuid"}],
    {"7": {"astrophoto_output": "not-a-list"}},
    [None],
    [{"artifact_id": "different:0", "node_id": "7", "media_type": "fits"}],
])
def test_workflow_status_rejects_invalid_owned_outputs(outputs):
    task_id = str(uuid4())

    async def execution_status(query):
        assert query == {"task_id": task_id}
        return {"task_id": task_id, "state": "completed", "outputs": outputs}

    async def run():
        async with Client(server_for(execution_status=execution_status)) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}},
                                            raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in str(result.content)

    asyncio.run(run())


def test_workflow_status_preserves_backend_file_artifact():
    task_id = str(uuid4())
    outputs = [
        {"artifact_id": f"{task_id}:0", "node_id": "7", "media_type": "custom",
         "filename": "valid.png", "subfolder": "", "type": "output"},
    ]

    async def execution_status(query):
        assert query == {"task_id": task_id}
        return {"task_id": task_id, "state": "completed", "outputs": outputs}

    async def run():
        async with Client(server_for(execution_status=execution_status)) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}})
            assert not result.is_error and result.data["state"] == "completed"
            assert len(result.data["outputs"]) == 1 and result.data["outputs"][0]["filename"] == "valid.png"

    asyncio.run(run())
