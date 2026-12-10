"""HTTP integration at the ComfyUI V3 registration boundary."""

import asyncio
import json
import sys
from types import ModuleType, SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import pytest

from astrophoto.api.routes import STATUS_PATH, register_routes
from astrophoto.core.config import AppConfig
from astrophoto.host.bootstrap import bootstrap


def test_route_conflict_leaves_unopened_data_root_intact(extension, monkeypatch):
    root = extension.home / ".astrophoto"
    monkeypatch.setattr(sys.modules["folder_paths"], "get_system_user_directory",
                        lambda _user: str(extension.home / "user" / "__astrophoto"), raising=False)

    @extension.routes.get("/astrophoto/v1/storage")
    async def unrelated(_request):
        return web.Response()

    plugin = extension.module.AstroPhotoExtension()
    with pytest.raises(RuntimeError, match="already owns"):
        asyncio.run(plugin.on_load())
    assert not root.exists()
    assert [route.path for route in extension.routes] == ["/astrophoto/v1/storage"]


def test_v3_load_registers_once_and_browser_opens_the_library(extension, monkeypatch, tmp_path):
    root = extension.home / ".astrophoto"
    cli = ModuleType("comfy.cli_args")
    cli.args = SimpleNamespace(listen="127.0.0.1", multi_user=False, enable_cors_header=None)
    monkeypatch.setitem(sys.modules, "comfy.cli_args", cli)
    monkeypatch.setattr(sys.modules["folder_paths"], "get_public_user_directory", lambda _user: None, raising=False)
    monkeypatch.setattr(sys.modules["folder_paths"], "get_system_user_directory",
                        lambda _user: str(extension.home / "user" / "__astrophoto"), raising=False)
    host = sys.modules["server"].PromptServer.instance
    events = []
    host.send_sync = lambda *event: events.append(event)

    async def exercise():
        plugin = await extension.module.comfy_entrypoint()
        await plugin.on_load()
        again = await extension.module.comfy_entrypoint()
        await again.on_load()
        assert plugin.runtime is again.runtime
        assert len([route for route in extension.routes if route.path == STATUS_PATH]) == 1
        app = web.Application()
        app.add_routes(extension.routes)
        async with TestClient(TestServer(app)) as client:
            response = await client.get(STATUS_PATH)
            assert response.status == 200
            assert (await response.json())["status"] == "degraded"
            node = (await plugin.get_node_list())[0]
            extension.registry["AstroPhotoFileSource"] = node
            response = await client.get(STATUS_PATH)
            online = await response.json()
            assert online["status"] == "ok"
            assert online["storage"]["status"] == "not_open"
            assert online["storage_instance_id"] is None
            assert online["capabilities"]["database"] == {"available": False, "reason": "STORAGE_NOT_OPEN"}
            assert not root.exists()

            endpoint = "/astrophoto/v1/storage/open"
            denied = await client.post(endpoint, json={}, headers={"X-AstroPhoto-Agent": "1"})
            assert denied.status == 403
            assert not root.exists()
            opened = await client.post(endpoint, json={}, headers={"Sec-Fetch-Site": "same-origin"})
            assert opened.status in {200, 202}
            await asyncio.to_thread(plugin.runtime.lifecycle.wait)
            receipt = plugin.runtime.lifecycle.status()
            assert receipt["status"] == "ready"
            assert (root / "database/assets.db").is_file()

            trace_id = "0123456789abcdef0123456789abcdef"
            response = await client.get(STATUS_PATH, headers={"traceparent": f"00-{trace_id}-0123456789abcdef-01"})
            after = await response.json()
            assert response.headers["X-Request-ID"] == after["request_id"]
            assert after["storage_instance_id"] == receipt["storage_instance_id"]
            assert after["capabilities"]["database"] == {"available": True, "reason": None}
            assert after["storage"]["notices"] == []
            assert after["storage"]["notice_error"] is None
            storage_status = await client.get("/astrophoto/v1/storage/lifecycle", headers={"X-AstroPhoto-Local": "1"})
            assert storage_status.status == 200
            assert (await storage_status.json())["notices"] == receipt["notices"]
            assert [notice["type"] for notice in receipt["notices"]] == ["storage_created"]
            plugin.runtime.storage.db.on_library_changed()
            assert events == [("astrophoto.library_changed", {})]
        entries = [json.loads(line) for line in plugin.runtime.startup_log.snapshot()[1].splitlines()]
        plugin.runtime.lifecycle.close()
        plugin.runtime.runlog.close()
        assert plugin.runtime.lifecycle.phase == "closed"
        correlated = [entry for entry in entries if entry.get("trace_id") == trace_id]
        assert [entry["phase"] for entry in correlated] == ["started", "finished"]
        assert all(entry.get("request_id") == after["request_id"] for entry in correlated)
        assert any(entry.get("outcome") == "denied" for entry in entries)
    asyncio.run(exercise())


def test_route_ownership_and_per_server_isolation(tmp_path):
    config = AppConfig("test", "0.0.1", tmp_path)
    first, second = web.RouteTableDef(), web.RouteTableDef()
    runtime = bootstrap(lambda: True, config)
    assert register_routes(first, runtime) is runtime
    updated = bootstrap(lambda: False, config)
    assert register_routes(first, updated) is runtime
    assert not runtime.node_registered()
    register_routes(second, updated)
    assert len(first) == len(second) > 1
    foreign = web.RouteTableDef()

    @foreign.get(STATUS_PATH)
    async def unrelated(_request):
        return web.Response()

    with pytest.raises(RuntimeError, match="already owns"):
        register_routes(foreign, runtime)
