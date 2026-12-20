import asyncio
from types import SimpleNamespace
from uuid import uuid4

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.dispatch import native_handler
from astrophoto.core.errors import StorageError
from astrophoto.workflow.canvas.routes import canvas_routes


def test_workflow_status_and_cancellation_use_the_same_native_host(tmp_path):
    async def exercise():
        active, cancelled, malformed, bad_artifact, output_id = (str(uuid4()) for _ in range(5))
        instance = str(uuid4())
        job_calls = []
        cancel_calls = []
        probes = []
        output = tmp_path / "managed.fit"
        output.write_bytes(b"FITS")

        def resolve_output(requested):
            if requested != output_id:
                raise StorageError("OUTPUT_NOT_FOUND")
            return output

        runtime = SimpleNamespace(lifecycle=None, trusted_local=True, runlog=None, storage=SimpleNamespace(
            workspaces=SimpleNamespace(instance_id=instance),
            library=SimpleNamespace(resolve_output=resolve_output),
        ))

        async def job(request):
            task_id = request.match_info["id"]
            job_calls.append(task_id)
            if task_id == malformed:
                return web.json_response({"id": active, "status": "completed", "outputs": {}})
            if task_id == bad_artifact:
                return web.json_response({"id": task_id, "status": "completed", "outputs": {
                    "8": {"astrophoto_output": ["forged"]},
                }})
            if task_id != active:
                return web.json_response({"error": "Unknown"}, status=404)
            return web.json_response({"id": active, "status": "completed", "outputs": {
                "8": {"images": [
                    {"filename": "image.fit", "subfolder": "test/job", "type": "output"},
                    {"filename": "private.fit", "subfolder": "../outside", "type": "output"},
                    {"filename": "missing.fit", "type": "temp"},
                ], "astrophoto_output": [output_id]},
            }})

        async def cancel(request):
            task_id = request.match_info["id"]
            cancel_calls.append(task_id)
            return web.json_response({"cancelled": task_id == cancelled})

        async def probe(request):
            probes.append(dict(request.query))
            return web.Response(status=200 if request.query["filename"] == "image.fit" else 404)

        app = web.Application()
        app.router.add_get("/api/jobs/{id}", job)
        app.router.add_post("/api/jobs/{id}/cancel", cancel)
        app.router.add_head("/view", probe)
        for spec in canvas_routes(runtime):
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, native_handler(runtime, spec))

        async with TestClient(TestServer(app)) as client:
            prefix = "/astrophoto/v1/workflow"
            agent = {"X-AstroPhoto-Agent": "1", "X-AstroPhoto-Instance-ID": instance}
            browser = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}
            denied = await client.get(prefix + "/status", params={"task_id": active})
            assert denied.status == 403
            mismatch = await client.post(prefix + f"/jobs/{cancelled}/cancel", headers={
                **agent, "X-AstroPhoto-Instance-ID": str(uuid4()),
            })
            assert mismatch.status == 409 and cancel_calls == []

            response = await client.get(prefix + "/status", headers={**agent, "Host": "127.0.0.1:1"},
                                        params={"request_id": active})
            status = await response.json()
            assert response.status == 200 and status["state"] == "completed" and status["request_id"] == active
            assert [item.get("filename") for item in status["outputs"]] == ["image.fit", "missing.fit", None]
            native_read = await client.get(prefix + f"/artifacts/{active}:0", headers=browser)
            missing_read = await client.get(prefix + f"/artifacts/{active}:1", headers=agent)
            registered_read = await client.get(prefix + f"/artifacts/{active}:2", headers=agent)
            forged_read = await client.get(prefix + f"/artifacts/{active}:3", headers=agent)
            assert (await native_read.json())["availability"] == "available"
            assert (await missing_read.json())["availability"] == "missing"
            assert (await registered_read.json())["metadata"]["path"] == str(output)
            assert forged_read.status == 404 and len(probes) == 2

            response = await client.post(prefix + f"/jobs/{cancelled}/cancel", headers=agent)
            assert await response.json() == {"task_id": cancelled, "cancel_requested": True, "state": "cancelled"}
            response = await client.get(prefix + "/status", headers=agent, params={"task_id": cancelled})
            assert (await response.json())["state"] == "cancelled" and cancel_calls == [cancelled]
            response = await client.get(prefix + "/status", headers=agent, params={"task_id": malformed})
            assert response.status == 502 and (await response.json())["error"]["code"] == "INVALID_RESPONSE"
            response = await client.get(prefix + "/status", headers=agent, params={"task_id": bad_artifact})
            assert response.status == 502 and (await response.json())["error"]["code"] == "INVALID_RESPONSE"
            assert set(job_calls) == {active, cancelled, malformed, bad_artifact}

    asyncio.run(exercise())


def test_workflow_status_recovers_the_original_canvas_receipt_and_then_native_job():
    async def exercise():
        instance = str(uuid4())
        runtime = SimpleNamespace(lifecycle=None, trusted_local=True, runlog=None, storage=SimpleNamespace(
            workspaces=SimpleNamespace(instance_id=instance),
        ))
        jobs = {}
        native_requests = []

        async def native_job(request):
            task_id = request.match_info["id"]
            native_requests.append(task_id)
            if task_id not in jobs:
                return web.Response(status=404)
            return web.json_response(jobs[task_id])

        app = web.Application()
        app.router.add_get("/api/jobs/{id}", native_job)
        for spec in canvas_routes(runtime):
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url("/").origin())}
            agent = {"X-AstroPhoto-Agent": "1", "X-AstroPhoto-Instance-ID": instance}
            base = "/astrophoto/v1"
            async with client.ws_connect(base + "/canvas/socket?scoped_nodes=4", headers=origin) as page:
                session = (await page.receive_json())["session_id"]

                async def send(action, reply):
                    request_id = str(uuid4())
                    payload = {"action": action}
                    if action == "draft_run":
                        payload.update(canvas_id=str(uuid4()), revision=str(uuid4()))
                    pending = asyncio.create_task(client.post(base + "/canvas/commands", headers=agent, json={
                        "session_id": session, "command_id": request_id, "payload": payload,
                    }))
                    wire = await page.receive_json(timeout=2)
                    assert wire["command_id"] == request_id
                    await page.send_json({"command_id": request_id, **reply})
                    assert (await pending).status == 200
                    return request_id

                async def status(request_id):
                    response = await client.get(base + "/workflow/status", headers=agent, params={"request_id": request_id})
                    return response.status, await response.json()

                other = await send("inspect", {"state": "completed"})
                code, receipt = await status(other)
                assert code == 404 and receipt["error"]["code"] == "WORKFLOW_REQUEST_UNKNOWN"
                rejected = await send("workflow_run", {"state": "rejected", "error": "REVISION_CONFLICT"})
                _, receipt = await status(rejected)
                assert receipt["state"] == "rejected" and receipt["error"] == "REVISION_CONFLICT"
                assert native_requests == [rejected]
                jobs[rejected] = {"id": rejected, "status": "completed", "outputs": {}}
                _, recovered = await status(rejected)
                assert recovered["task_id"] == rejected and recovered["state"] == "completed"

                uncertain = await send("workflow_run", {"state": "unconfirmed"})
                _, receipt = await status(uncertain)
                assert receipt == {"request_id": uncertain, "command_id": uncertain, "session_id": session,
                                   "action": "workflow_run", "state": "unconfirmed"}
                jobs[uncertain] = {"id": uncertain, "status": "pending"}
                _, result = await status(uncertain)
                assert result == {"request_id": uncertain, "task_id": uncertain, "state": "pending", "outputs": []}
                assert native_requests == [rejected, rejected, uncertain, uncertain]
                draft = await send("draft_run", {"state": "unconfirmed"})
                _, response = await status(draft)
                assert response["state"] == "unconfirmed" and response["action"] == "workflow_run"
                jobs[draft] = {"id": draft, "status": "in_progress"}
                assert (await status(draft))[1]["task_id"] == draft

    asyncio.run(exercise())
