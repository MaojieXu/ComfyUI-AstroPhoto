"""Fresh loopback server for each HTTP test. No host or application data root."""

from contextlib import nullcontext

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto_new.api.router import Route, register_routes
from astrophoto_new.runtime import Runtime
from astrophoto_new.schemas.common import OutputModel
from astrophoto_new.storage.runtime import StorageBinding


class Count(OutputModel):
    count: int


def client_for(*routes: Route, runtime: Runtime | None = None, client_max_size: int = 1024**2) -> TestClient:
    runtime = runtime or Runtime("runtime", True, lambda: nullcontext(StorageBinding("instance", object())))
    app = web.Application(client_max_size=client_max_size)
    table = web.RouteTableDef()
    register_routes(table, runtime, routes)
    app.add_routes(table)
    return TestClient(TestServer(app))
