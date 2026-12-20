"""HTTP adapter logging and diagnostic tool registration."""

import asyncio

from fastmcp import Client

from astrophoto.mcp.runtime.connections import ConnectionRegistry
from astrophoto.mcp.server import create_http_app, create_server


def test_embedded_server_does_not_create_a_data_root(tmp_path, monkeypatch):
    root = tmp_path / "unopened"
    monkeypatch.setenv("ASTROPHOTO_MCP_LOG_DATA_ROOT", str(root))
    app = create_http_app("http://127.0.0.1:8188", ConnectionRegistry())

    async def run():
        async with app.app.router.lifespan_context(app.app):
            pass

    asyncio.run(run())
    assert not root.exists()


def test_diagnostics_tools_are_not_registered():
    async def exercise():
        async with Client(create_server("http://127.0.0.1:8188")) as standalone:
            names = {tool.name for tool in await standalone.list_tools()}
            assert "diagnostics_search" not in names
        async with Client(create_server("http://127.0.0.1:8188", services=object())) as bound:
            names = {tool.name for tool in await bound.list_tools()}
            assert "diagnostics_search" not in names
            assert "diagnostics_get" not in names

    asyncio.run(exercise())


