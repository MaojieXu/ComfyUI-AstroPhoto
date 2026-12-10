"""Session log download and browser reporting over diagnostic routes."""

import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.dispatch import handler
from astrophoto.system.routes import routes
from astrophoto.system.runlog import RunLog
from astrophoto.system.startup_log import StartupLog

BROWSER = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}


def runtime_for(tmp_path):
    writer = RunLog()
    log = StartupLog(tmp_path / "pending", str(uuid4()))
    writer.start(log)
    return SimpleNamespace(
        runlog=writer, startup_log=log, lifecycle=SimpleNamespace(storage=None), storage=None,
        config=SimpleNamespace(extension_id="ComfyUI_AstroPhoto", version="0.0", data_home=tmp_path),
        processing_bundle=None, trusted_local=True, node_registered=lambda: True, routes_registered=True,
        runtime_instance_id=str(uuid4()), mcp_route_prefix="/astrophoto-instance/" + uuid4().hex,
        storage_error=None,
    )


def client_for(runtime):
    app = web.Application()
    for spec in routes(runtime):
        if spec.group == "diagnostics":
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, handler(runtime, spec))
    return TestClient(TestServer(app))


def test_browser_errors_are_accepted_repeatedly_and_retired_fields_are_rejected(tmp_path):
    runtime = runtime_for(tmp_path)
    report = {"kind": "network_error", "area": "tasks"}

    async def exercise():
        async with client_for(runtime) as client:
            first = await client.post("/astrophoto/v1/diagnostics/frontend-errors", headers=BROWSER, json=report)
            assert first.status == 202
            assert (await first.json())["status"] == "accepted"
            repeated = await client.post("/astrophoto/v1/diagnostics/frontend-errors", headers=BROWSER, json=report)
            assert repeated.status == 202
            assert (await repeated.json())["status"] == "accepted"
            retired = await client.post("/astrophoto/v1/diagnostics/frontend-errors", headers=BROWSER,
                                        json={**report, "event_id": str(uuid4())})
            assert retired.status == 422
            error = (await retired.json())["error"]
            assert (error["code"], error["stage"], error["reason_code"]) == (
                "INVALID_REQUEST", "validate_input", "retired_diagnostics_field")
            snapshot = await client.get("/astrophoto/v1/diagnostics/session-log", headers=BROWSER)
            assert snapshot.status == 200
            entries = [json.loads(line) for line in (await snapshot.text()).splitlines()]
            logged = [entry for entry in entries if entry["event_name"] == "frontend.error"]
            assert len(logged) == 2
            assert {entry["attributes"]["area"] for entry in logged} == {"tasks"}
            assert all("event_id" not in entry for entry in entries)

    try:
        asyncio.run(exercise())
    finally:
        runtime.runlog.close()


def test_session_download_requires_same_origin_and_returns_fresh_snapshot(tmp_path):
    runtime = runtime_for(tmp_path)
    assert runtime.runlog.record("backend.started", "finished", outcome="succeeded", source="host.lifecycle")

    async def exercise():
        async with client_for(runtime) as client:
            forbidden = await client.get("/astrophoto/v1/diagnostics/session-log")
            assert forbidden.status == 403
            first = await client.get("/astrophoto/v1/diagnostics/session-log", headers=BROWSER)
            assert first.status == 200
            initial = [json.loads(line)["event_name"] for line in (await first.text()).splitlines()]
            assert initial == ["backend.started", "http.request"]
            assert runtime.runlog.record("frontend.started", "finished", outcome="succeeded", source="frontend")
            second = await client.get("/astrophoto/v1/diagnostics/session-log", headers=BROWSER)
            assert second.status == 200
            assert second.headers["Content-Type"].startswith("application/x-ndjson")
            assert [json.loads(line)["event_name"] for line in (await second.text()).splitlines()] == [
                *initial, "frontend.started"]
            for path in ("search", "get", "export"):
                assert (await client.post("/astrophoto/v1/diagnostics/" + path, headers=BROWSER, json={})).status == 404

    try:
        asyncio.run(exercise())
    finally:
        runtime.runlog.close()
