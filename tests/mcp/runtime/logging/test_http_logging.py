"""HTTP adapter logging and diagnostic tool registration."""

import asyncio

import httpx
from fastmcp import Client

from astrophoto.mcp.runtime.connections import ConnectionRegistry
from astrophoto.mcp.server import create_http_app, create_server


def test_embedded_server_does_not_create_a_data_root(tmp_path, monkeypatch):
    root = tmp_path / "unopened"
    monkeypatch.setenv("ASTROPHOTO_MCP_LOG_DATA_ROOT", str(root))
    app = create_http_app("http://127.0.0.1:8188", "host-id", ConnectionRegistry(),
                          route_prefix="/astrophoto-instance/test/")

    async def run():
        async with app.app.router.lifespan_context(app.app):
            pass

    asyncio.run(run())
    assert not root.exists()


def test_private_route_is_redacted_in_httpx_logs(caplog):
    import logging

    from astrophoto.mcp.api.http import HTTPSession, PublicHTTP

    async def run():
        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, json={}, headers={"X-AstroPhoto-Runtime-ID": "host"}))
        api = PublicHTTP("http://127.0.0.1:8188/", transport,
                         session=HTTPSession(transport, host_instance_id="host",
                                             route_prefix="/astrophoto-instance/private-token/"))
        await api.request_object("GET", "equipment")

    with caplog.at_level(logging.INFO, logger="httpx"):
        asyncio.run(run())
    assert "[redacted]" in caplog.text
    assert "private-token" not in caplog.text


def test_diagnostics_tools_are_not_registered():
    async def exercise():
        async with Client(create_server("http://127.0.0.1:8188")) as standalone:
            names = {tool.name for tool in await standalone.list_tools()}
            assert "diagnostics_search" not in names
        async with Client(create_server("http://127.0.0.1:8188", host_instance_id="host")) as bound:
            names = {tool.name for tool in await bound.list_tools()}
            assert "diagnostics_search" not in names
            assert "diagnostics_get" not in names

    asyncio.run(exercise())


