"""Real aiohttp HTTP integration with a mocked ComfyUI registration boundary."""

import asyncio
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import pytest

from astrophoto.api.routes import STATUS_PATH, register_routes
from astrophoto.bootstrap import bootstrap
from astrophoto.core.config import AppConfig


@pytest.mark.parametrize("cleanup_fails", [False, True])
def test_host_route_setup_failure_closes_new_storage(extension, monkeypatch, caplog, cleanup_fails):
    calls = []

    class Storage:
        def close(self, *, startup_failure):
            calls.append(("close", startup_failure))
            if cleanup_fails:
                raise RuntimeError("private cleanup failure")

        def retain_for_cleanup(self):
            calls.append(("retain",))

    runtime = SimpleNamespace(storage=Storage(), processing_bundle=None)
    monkeypatch.setattr(extension.module, "host_runtime", lambda *_args, **_kwargs: runtime)

    def fail_registration(*_args):
        raise ValueError("route setup failed")

    monkeypatch.setattr(extension.module, "register_routes", fail_registration)
    plugin = extension.module.AstroPhotoExtension()
    with pytest.raises(ValueError, match="route setup failed"):
        asyncio.run(plugin.on_load())
    assert calls == ([('close', True), ('retain',)] if cleanup_fails else [('close', True)])
    if cleanup_fails:
        assert "private cleanup failure" in caplog.text


def test_host_route_setup_reuses_registered_runtime_without_leaking_new_storage(extension, monkeypatch):
    calls = []
    created = SimpleNamespace(storage=SimpleNamespace(close=lambda **kwargs: calls.append(kwargs)), processing_bundle=None)
    existing = SimpleNamespace(storage=None, processing_bundle=None)
    monkeypatch.setattr(extension.module, "host_runtime", lambda *_args, **_kwargs: created)
    monkeypatch.setattr(extension.module, "register_routes", lambda *_args: existing)
    plugin = extension.module.AstroPhotoExtension()
    asyncio.run(plugin.on_load())
    assert calls == [{"startup_failure": True}]
    assert plugin.runtime is existing


def test_host_route_reuse_retains_storage_if_cleanup_fails(extension, monkeypatch):
    calls = []

    class Storage:
        def close(self, *, startup_failure):
            assert startup_failure
            raise RuntimeError("cleanup failed")

        def retain_for_cleanup(self):
            calls.append("retained")

    created = SimpleNamespace(storage=Storage(), processing_bundle=None)
    existing = SimpleNamespace(storage=None, processing_bundle=None)
    monkeypatch.setattr(extension.module, "host_runtime", lambda *_args, **_kwargs: created)
    monkeypatch.setattr(extension.module, "register_routes", lambda *_args: existing)
    plugin = extension.module.AstroPhotoExtension()
    with pytest.raises(RuntimeError, match="cleanup failed"):
        asyncio.run(plugin.on_load())
    assert calls == ["retained"]


def test_real_storage_locks_release_after_route_conflict(extension, monkeypatch, tmp_path):
    from astrophoto.storage.data_root import DataRoots
    from astrophoto.storage.runtime import StorageRuntime

    root = tmp_path / "data"
    monkeypatch.setenv("ASTROPHOTO_HOME", str(root))

    @extension.routes.get("/astrophoto/v1/storage")
    async def unrelated(_request):
        return web.Response()

    plugin = extension.module.AstroPhotoExtension()
    with pytest.raises(RuntimeError, match="already owns"):
        asyncio.run(plugin.on_load())
    recovered = DataRoots(root).open(root, lambda path: StorageRuntime.initialize(path, {}))
    recovered.close()


def test_v3_load_registers_one_live_status_route(extension, monkeypatch, tmp_path):
    monkeypatch.setenv("ASTROPHOTO_HOME", str(tmp_path / "data"))

    async def exercise():
        plugin = await extension.module.comfy_entrypoint()
        await plugin.on_load()
        await plugin.on_load()
        assert len([r for r in extension.routes if r.path == STATUS_PATH]) == 1
        app = web.Application()
        app.add_routes(extension.routes)
        async with TestClient(TestServer(app)) as client:
            response = await client.get(STATUS_PATH)
            assert response.status == 200
            assert (await response.json())["status"] == "degraded"
            node = (await plugin.get_node_list())[0]
            extension.registry["vue-basic"] = node
            response = await client.get(STATUS_PATH)
            assert (await response.json())["status"] == "ok"
        assert (tmp_path / "data/database/assets.db").is_file()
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
