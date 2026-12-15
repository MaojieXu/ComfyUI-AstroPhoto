"""Exercise Workflow tools through the shared page and the native job API."""

import asyncio
from uuid import uuid4
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from fastmcp import Client

from astrophoto.core.errors import StorageError
from astrophoto.host.bootstrap import initialize_storage_runtime
from astrophoto.host.services import HostServices
from astrophoto.host.services.workflow import queue_for
from astrophoto.mcp.server import create_server
from astrophoto.workflow.canvas.routes import canvas_routes
from tests.integration.test_canvas_direct import AGENT, BASE, _agent, _host, _page

REVISION = "a" * 64


@pytest.mark.parametrize("action,fields", [
    ("workflow_list", {"limit": 50}),
    ("workflow_get", {"path": "a.json"}),
    ("workflow_new", {}),
    ("workflow_open", {"path": "a.json"}),
    ("workflow_save", {"path": "a.json", "mode": "save_as"}),
    ("workflow_rename", {"path": "a.json", "new_path": "b.json", "expected_file_revision": REVISION}),
    ("workflow_delete", {"path": "a.json", "expected_file_revision": REVISION}),
    ("workflow_import", {"path": "a.json", "workflow": {"nodes": []}}),
    ("workflow_run", {}),
])
def test_workflow_commands_share_browser_and_ticket(tmp_path, action, fields):
    runtime = _host(tmp_path)
    runtime.workflow_root = tmp_path
    request = str(uuid4())
    write = action not in ("workflow_list", "workflow_get")
    if action in ("workflow_save", "workflow_run"):
        fields = {**fields, "target_id": str(uuid4()), "expected_revision": str(uuid4())}

    async def run():
        async with _page(runtime) as (http, page, session), _agent(runtime) as call:
            args = {"session_id": session, **fields}
            if write:
                args["request_id"] = request
            if action in ("workflow_save", "workflow_run"):
                # The legacy page command remains available over HTTP only.
                task = asyncio.create_task(http.post(BASE + "/commands", headers=AGENT, json={
                    "session_id": session, "command_id": request, "payload": {"action": action, **fields}}))
            else:
                task = asyncio.create_task(call("workflow_file_get" if action == "workflow_get" else action, **args))
            message = await page.receive_json(timeout=3)
            command = message.pop("command_id")
            assert message.pop("expires_at") > 0
            assert message == {"action": action, **fields}
            if write:
                assert command == request
            reply = {"state": "completed", "command_id": command}
            if action == "workflow_list":
                reply.update(items=[], next_cursor=None)
            if action == "workflow_run":
                reply["task_id"] = request
            await page.send_json(reply)
            result = await (await task).json() if action in ("workflow_save", "workflow_run") else (await task).data
            assert result["state"] == "completed" and result["command_id"] == command
            if action == "workflow_run":
                assert result["task_id"] == request
                legacy = await call(action, **args)
                assert legacy.is_error
            receipt = await http.get(BASE + "/commands/" + command, headers=AGENT)
            assert await receipt.json() == {k: v for k, v in result.items() if k != "request_id"}
            replay = await http.post(BASE + "/commands", headers=AGENT, json={
                "session_id": session, "payload": message, "command_id": command})
            assert await replay.json() == await receipt.json()
            assert len(runtime.canvas.commands) == 1

    asyncio.run(run())


def test_queue_recovery_cancel_and_artifacts_without_page(tmp_path):
    runtime = _host(tmp_path / "data")
    canvas_routes(runtime)
    pending, completed, invalid, registered, output = [str(uuid4()) for _ in range(5)]
    requests = []
    cancelled = []

    async def native(request):
        requests.append((request.method, request.path))
        if request.path == "/view":
            assert request.method == "HEAD" and request.query["filename"] == "frame.png"
            return web.Response()
        task_id = request.match_info["id"]
        if request.method == "POST":
            if task_id == completed:
                return web.json_response({"cancelled": False})
            if task_id != pending:
                raise web.HTTPNotFound()
            cancelled.append(task_id)
            return web.json_response({"cancelled": True})
        if task_id == invalid:
            return web.Response(body=b"not json", content_type="application/json")
        if task_id == pending:
            if cancelled:
                raise web.HTTPNotFound()
            return web.json_response({"id": task_id, "status": "pending"})
        if task_id == completed:
            outputs = {"7": {"images": [{"filename": "frame.png", "type": "output"}]}}
        elif task_id == registered:
            outputs = {"7": {"astrophoto_output": [output]}}
        else:
            raise web.HTTPNotFound()
        return web.json_response({"id": task_id, "status": "completed", "outputs": outputs})

    async def run():
        app = web.Application()
        app.router.add_get("/api/jobs/{id}", native)
        app.router.add_post("/api/jobs/{id}/cancel", native)
        app.router.add_head("/view", native)
        async with TestServer(app) as host:
            url = str(host.make_url("/").origin())
            server = create_server(url, services=HostServices(runtime, url))
            async with Client(server) as client:
                async def call(name, **args):
                    result = await client.call_tool("call_tool", {"name": name, "arguments": args}, raise_on_error=False)
                    return result.content[0].text if result.is_error else result.data

                assert (await call("workflow_status", task_id=pending))["state"] == "pending"
                assert (await call("workflow_cancel", task_id=pending))["state"] == "cancelled"
                done = await call("workflow_cancel", task_id=completed)
                assert done["cancel_requested"] is False and done["state"] == "completed"
                unknown = str(uuid4())
                assert "JOB_CANCEL_UNAVAILABLE" in await call("workflow_cancel", task_id=unknown)
                assert (await call("workflow_status", task_id=unknown))["state"] == "unknown"
                assert "INVALID_RESPONSE" in await call("workflow_status", task_id=invalid)
                status = await call("workflow_status", request_id=completed)
                assert status["request_id"] == status["task_id"] == completed
                artifact = await call("artifact_get", artifact_id=status["outputs"][0]["artifact_id"])
                assert artifact["availability"] == "available"
                assert "ARTIFACT_NOT_FOUND" in await call("artifact_get", artifact_id=completed + ":1")
                assert "STORAGE_NOT_OPEN" in await call("artifact_get", artifact_id=registered + ":0")
                await asyncio.to_thread(initialize_storage_runtime, runtime)
                assert (await call("workflow_status", task_id=pending))["state"] == "cancelled"
                assert (await call("artifact_get", artifact_id=registered + ":0"))["availability"] == "missing"
        assert cancelled == [pending]
        assert requests.count(("HEAD", "/view")) == 1

    try:
        asyncio.run(run())
    finally:
        runtime.lifecycle.close()


@pytest.mark.parametrize("origin", [None, "http://example.org:8188", "http://localhost", "http://localhost:8188/api",
                                    "http://user@localhost:8188", "https://localhost:8188"])
def test_queue_requires_a_local_http_origin(origin):
    with pytest.raises(StorageError, match="HOST_JOB_UNAVAILABLE"):
        queue_for(origin)


@pytest.mark.parametrize("operation", ["execution_status", "execution_cancel", "artifact"])
@pytest.mark.parametrize("outcome", ["error", "cancel"])
def test_queue_clients_are_closed_on_failure_and_cancellation(tmp_path, monkeypatch, operation, outcome):
    runtime = _host(tmp_path)
    canvas_routes(runtime)
    service = HostServices(runtime, "http://127.0.0.1:8188").workflow
    task = str(uuid4())
    args = {"execution_status": {"task_id": task}, "execution_cancel": task, "artifact": task + ":0"}
    queue = AsyncMock()
    failure = asyncio.CancelledError() if outcome == "cancel" else StorageError("HOST_JOB_UNAVAILABLE")
    queue.job.side_effect = queue.cancel.side_effect = failure
    monkeypatch.setattr("astrophoto.host.services.workflow.queue_for", lambda _: queue)
    with pytest.raises(type(failure)):
        asyncio.run(getattr(service, operation)(args[operation]))
    queue.close.assert_awaited_once()


def test_cancelled_history_is_bounded_and_native_job_takes_priority(tmp_path):
    from astrophoto.workflow.execution.schemas import StatusQuery

    runtime = _host(tmp_path)
    canvas_routes(runtime)
    execution = runtime.workflow_execution
    queue = AsyncMock()
    queue.cancel.return_value = {"cancelled": True}
    queue.job.return_value = None

    async def run():
        ids = [str(uuid4()) for _ in range(257)]
        for task_id in ids:
            assert (await execution.cancel(queue, task_id))["state"] == "cancelled"
        assert len(execution.cancelled_pending) == 256
        assert (await execution.status(queue, StatusQuery(task_id=ids[0])))["state"] == "unknown"
        queue.job.return_value = {"id": ids[-1], "status": "in_progress"}
        assert (await execution.status(queue, StatusQuery(task_id=ids[-1])))["state"] == "in_progress"
        running = str(uuid4())
        queue.job.return_value = {"id": running, "status": "in_progress"}
        assert await execution.cancel(queue, running) == {
            "task_id": running, "cancel_requested": True, "state": "in_progress"}
        assert running not in execution.cancelled_pending
        queue.job.return_value = {"id": running, "status": "cancelled", "outputs": {}}
        assert (await execution.status(queue, StatusQuery(request_id=running)))["state"] == "cancelled"

    asyncio.run(run())


def test_run_active_draft_once_and_recover_by_request(tmp_path, monkeypatch):
    runtime = _host(tmp_path)
    canvas, revision, request = (str(uuid4()) for _ in range(3))

    async def run():
        async with _page(runtime) as (_, page, _), _agent(runtime) as call:
            async def submit(rev):
                pending = asyncio.create_task(call("workflow_run", canvas_id=canvas, revision=rev, request_id=request))
                lookup = await page.receive_json(timeout=3)
                assert lookup["action"] == "draft_list"
                await page.send_json(dict(state="completed", command_id=lookup["command_id"],
                                          canvases=[dict(canvas_id=canvas, active=True, modified=True, name="A")]))
                return pending

            task = await submit(revision)
            message = await page.receive_json(timeout=3)
            assert message["action"] == "draft_run" and message["revision"] == revision
            assert message["canvas_id"] == canvas and message["command_id"] == request
            await page.send_json(dict(state="completed", command_id=request, task_id=request,
                                      submitted_revision=revision, canvas_id=canvas))
            receipt = (await task).data
            assert receipt["request_id"] == receipt["task_id"] == request
            assert (await (await submit(revision))).data == receipt
            assert (await (await submit(str(uuid4())))).is_error
            assert sum(t.payload["action"] == "draft_run" for t in runtime.canvas.commands.values()) == 1

            # A replay after eviction can be rejected by the page even though
            # the native job from the original command is still running.
            from astrophoto.host.queue import HostQueue
            runtime.canvas.commands.pop(request)
            replay = await submit(revision)
            second = await page.receive_json(timeout=3)
            assert second["command_id"] == request
            await page.send_json(dict(state="rejected", command_id=request, error="GRAPH_CONFLICT", canvas_id=canvas))
            await replay
            lookup = AsyncMock(return_value=None)
            monkeypatch.setattr(HostQueue, "job", lookup)
            rejected = (await call("workflow_status", request_id=request)).data
            assert rejected["state"] == "rejected" and rejected["error"] == "GRAPH_CONFLICT"
            for state in ("in_progress", "completed"):
                lookup.return_value = dict(id=request, status=state, outputs={})
                status = (await call("workflow_status", request_id=request)).data
                assert status["state"] == state and status["task_id"] == request
            assert lookup.await_count == 3

    asyncio.run(run())
