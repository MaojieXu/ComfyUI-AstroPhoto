"""Real HTTP, Streamable HTTP MCP and PostgreSQL; only the host event sink is a test double."""

import asyncio
import sys
from contextlib import asynccontextmanager
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from fastmcp import Client
from tests.support.listener import available_port
from tests.support.probe import Probe
from tests.support.probe_adapters import probe_catalog, probe_routes

from astrophoto.api.middleware.security import INSTANCE_HEADER, RUNTIME_HEADER
from astrophoto.host.extension import load_extension


@asynccontextmanager
async def opened(root, monkeypatch, send, *, isolated=False):
    host = web.Application()
    server = SimpleNamespace(app=host, routes=web.RouteTableDef(), send_sync=send)
    settings = SimpleNamespace(listen="127.0.0.1", port=0, multi_user=False, enable_cors_header=None)
    monkeypatch.setitem(sys.modules, "server", SimpleNamespace(PromptServer=SimpleNamespace(instance=server)))
    monkeypatch.setitem(sys.modules, "comfy.cli_args", SimpleNamespace(args=settings))
    monkeypatch.setitem(sys.modules, "folder_paths", SimpleNamespace(get_system_user_directory=lambda name: root / name))
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(root))
    port = available_port()
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(port))
    app = load_extension(services=Probe, routes=probe_routes(), catalog=probe_catalog) if isolated else load_extension()
    host.add_routes(server.routes)
    async with TestClient(TestServer(host)) as http:
        async with asyncio.timeout(10):
            while app.listener.summary().status == "starting":
                await asyncio.sleep(0.01)
        assert app.listener.details().url == f"http://127.0.0.1:{port}/mcp"
        headers = {
            "X-AstroPhoto-Local": "1",
            RUNTIME_HEADER: app.runtime.runtime_id,
            INSTANCE_HEADER: app.storage.library_instance_identifier,
        }
        async with Client(app.listener.details().url) as mcp:
            yield http, mcp, headers
