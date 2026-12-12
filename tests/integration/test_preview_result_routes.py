"""Node removal through the real host router revokes both result scopes."""

import asyncio
import json
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.routes import register_routes
from astrophoto.core.config import AppConfig
from astrophoto.core.errors import StorageError
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.system.startup_log import StartupLog
from astrophoto_software.siril.bundle import SirilBundle

BASE = "/astrophoto/v1"
LOCAL = {"X-AstroPhoto-Local": "1"}


def test_removing_a_node_revokes_its_preview_and_result_scope(tmp_path, monkeypatch):
    app = web.Application()
    bundle = SirilBundle()
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "data"), processing_bundle=bundle)
    initialize_storage_runtime(runtime)
    bundle.lifecycle.set_enabled(True, lambda: None, busy=bundle.busy)
    forgotten = []
    monkeypatch.setattr(bundle.previews, "forget_current", forgotten.append)
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app.add_routes(routes)
    runtime.trusted_local = True
    storage = runtime.storage
    owner = str(uuid4())

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.delete(BASE + "/node-results/" + owner, headers=LOCAL)
            assert response.status == 200
            assert (await response.json())["request_id"]

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()
    assert forgotten == [owner]
    with pytest.raises(StorageError) as retired:
        storage.node_results.check_active(owner)
    assert retired.value.code == "OPERATION_CANCELLED"


def test_preview_route_errors_name_the_stage_and_reason(tmp_path):
    app = web.Application()
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime)
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app.add_routes(routes)
    runtime.trusted_local = True
    session_log = StartupLog(tmp_path / "logs", str(uuid4()))
    runtime.runlog.start(session_log)
    recorded = []

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            missing_cache = await client.post(BASE + "/node-components/fits-preview", headers=LOCAL, json={
                "image_path": "frame.fit",
                "cache_node": {"tab_id": str(uuid4()), "node_id": "1", "node_type": "MissingPreview"}})
            assert missing_cache.status == 404
            body = await missing_cache.json()
            assert body["error"]["code"] == "PREVIEW_NOT_FOUND"
            assert (body["error"]["stage"], body["error"]["reason_code"]) == (
                "resolve_preview_cache", "lookup_missing")
            recorded.append(body["request_id"])
            stale_revision = await client.put(BASE + "/previews/settings", headers=LOCAL, json={
                "expected_revision": "1", "canvas": {"width": 600, "max_height": 400}})
            assert stale_revision.status == 409
            body = await stale_revision.json()
            assert body["error"]["code"] == "REVISION_CONFLICT"
            assert (body["error"]["stage"], body["error"]["reason_code"]) == (
                "save_preview_settings", "revision_mismatch")
            recorded.append(body["request_id"])

    try:
        assert runtime.runlog.capabilities()["available"]
        asyncio.run(exercise())
        entries = [json.loads(line) for line in session_log.snapshot()[1].splitlines()]
        failures = {}
        for request_id in recorded:
            finished = [event for event in entries
                        if event["attributes"].get("request_id") == request_id
                        and event["event_name"] == "http.request"
                        and event["attributes"].get("phase") == "finished"]
            attributes = finished[-1]["attributes"]
            failures[request_id] = (attributes["stage"], attributes["reason_code"], attributes["outcome"])
    finally:
        runtime.runlog.close()
        runtime.lifecycle.close()
    assert failures[recorded[0]] == ("resolve_preview_cache", "lookup_missing", "rejected")
    assert failures[recorded[1]] == ("save_preview_settings", "revision_mismatch", "rejected")
