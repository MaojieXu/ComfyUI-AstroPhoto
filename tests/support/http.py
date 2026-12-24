"""Loopback HTTP helpers for isolated protocol tests."""

from contextlib import asynccontextmanager, nullcontext

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from tests.support.application import INSTANCE, LOCAL, RUNTIME, application

from astrophoto.api.registry import build_routes
from astrophoto.api.router import BASE, Route, register_routes
from astrophoto.runtime import Runtime
from astrophoto.schemas.common import OutputModel
from astrophoto.storage.library.runtime import LibraryServiceBinding


class Count(OutputModel):
    count: int


def client_for(*routes: Route, runtime: Runtime | None = None, client_max_size: int = 1024**2) -> TestClient:
    runtime = runtime or Runtime("runtime", True, lambda: nullcontext(LibraryServiceBinding("instance", object())))
    app = web.Application(client_max_size=client_max_size)
    table = web.RouteTableDef()
    register_routes(table, runtime, routes)
    app.add_routes(table)
    return TestClient(TestServer(app))


@asynccontextmanager
async def http_app(root, groups=None):
    """Bind the test application to the HTTP routes under test."""
    async with application(root) as app, client_for(*build_routes(app, groups=groups), runtime=app.runtime) as http:
        headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, INSTANCE: app.storage.library_instance_identifier or "unavailable"}
        yield http, headers


async def request(http, headers, method, path, status=200, **kwargs):
    """Submit a request through the test HTTP boundary."""
    async with http.request(method, BASE + path, headers=headers, **kwargs) as response:
        assert response.status == status, (path, response.status, await response.text())
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Request-ID"]
        if status == 204:
            assert await response.read() == b""
            return None
        body = await response.json()
        assert body.pop("request_id") == response.headers["X-Request-ID"]
        assert "name_key" not in str(body) and "first_used_at_utc" not in str(body)
        return body["error"] if status >= 400 else body
