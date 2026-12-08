import asyncio
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.routes import register_routes
from astrophoto.core.config import AppConfig
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime

BASE = "/astrophoto/v1"
LOCAL = {"X-AstroPhoto-Local": "1"}


def test_data_root_move_is_unavailable_but_external_location_registration_still_works(tmp_path):
    root = tmp_path / "data"
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", root))
    initialize_storage_runtime(runtime, coordinate=True)
    runtime.trusted_local = True
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)
    external = tmp_path / "external"
    external.mkdir()

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            for action in ("preflight", "move"):
                response = await client.post(f"{BASE}/storage/data-root/{action}", headers=LOCAL,
                                             json={"target_path": str(tmp_path / "moved-root")})
                assert response.status == 404
            response = await client.post(BASE + "/storage/cache/configure", headers=LOCAL,
                                         json={"path": str(tmp_path / "custom-cache"), "max_size_gb": 8})
            assert response.status == 404
            registered = await client.post(BASE + "/storage/locations", headers=LOCAL,
                                           json={"name": "External", "path": str(external)})
            assert registered.status == 201
            snapshot = await (await client.get(BASE + "/storage", headers=LOCAL)).json()
            assert Path(snapshot["data_root"]["path"]) == root
            assert any(Path(workspace["root_path"]) == external for workspace in snapshot["workspaces"])
            assert not (root / "storage/outputs").exists()
            assert not (tmp_path / "moved-root").exists()

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()
