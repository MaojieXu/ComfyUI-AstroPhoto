"""Node removal through the real host router revokes both result scopes."""

import asyncio
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.routes import register_routes
from astrophoto.core.config import AppConfig
from astrophoto.core.errors import StorageError
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from extension.siril.bundle import SirilBundle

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
