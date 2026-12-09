"""HTTP adapter logging and diagnostic tool registration."""

import asyncio

import httpx
from fastmcp import Client

from astrophoto_mcp.runtime.connections import ConnectionRegistry
from astrophoto_mcp.server import create_http_app, create_server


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

    from astrophoto_mcp.api.http import HTTPSession, PublicHTTP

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


def test_diagnostics_tools_are_only_available_with_a_host_binding():
    async def exercise():
        async with Client(create_server("http://127.0.0.1:8188")) as standalone:
            names = {tool.name for tool in await standalone.list_tools()}
            assert "diagnostics_search" not in names
        async with Client(create_server("http://127.0.0.1:8188", host_instance_id="host")) as bound:
            catalog = await bound.call_tool("list_tool_categories", {})
            categories = {item["name"] for item in catalog.data["categories"]}
            assert "diagnostics" in categories
            listed = await bound.call_tool("list_category_tools", {"category": "diagnostics"})
            names = {tool["name"] for tool in listed.data["tools"]}
            assert names == {"diagnostics_search", "diagnostics_get"}

    asyncio.run(exercise())


def test_diagnostics_tools_validate_the_host_projection():
    seen = []

    def respond(request):
        seen.append(request)
        assert request.headers["X-AstroPhoto-Agent"] == "1"
        assert request.headers["X-AstroPhoto-Runtime-ID"] == "host"
        assert "X-AstroPhoto-Instance-ID" not in request.headers
        return httpx.Response(200, headers={"X-AstroPhoto-Runtime-ID": "host"}, json={
            "items": [], "evidence_notes": [], "next_cursor": None,
            "request_id": "12345678-1234-1234-1234-123456789abc"})

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond),
                               host_instance_id="host", route_prefix="/astrophoto-instance/private/")
        async with Client(server) as client:
            result = await client.call_tool("diagnostics_search", {"source": "host.node"})
            assert result.data["items"] == []
            assert result.data["evidence_notes"] == []

    asyncio.run(exercise())
    assert len(seen) == 1
    assert seen[0].url.path.endswith("/astrophoto/v1/diagnostics/search")
