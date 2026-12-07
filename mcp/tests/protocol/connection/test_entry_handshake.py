"""Exercise the AstroPhoto entry flow through an isolated FastMCP HTTP server."""

import asyncio
import socket

import uvicorn
from fastmcp import Client

from astrophoto_mcp.runtime.connections import ConnectionRegistry
from astrophoto_mcp.server import create_http_app


def test_client_receives_instructions_before_registering_and_discovering_tools(monkeypatch):
    monkeypatch.delenv("COMFYUI_URL", raising=False)

    async def run():
        registry = ConnectionRegistry()
        app = create_http_app(
            "http://127.0.0.1:1", "test-host", registry, route_prefix="/astrophoto-instance/test/",
        )
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="on"))
            task = asyncio.create_task(server.serve(sockets=[listener]))
            try:
                async with asyncio.timeout(10):
                    while not server.started:
                        if task.done():
                            await task
                            raise AssertionError("Test MCP server exited before startup")
                        await asyncio.sleep(0.01)

                    async with Client(f"http://127.0.0.1:{port}/mcp", mode="legacy") as client:
                        initialized = client.initialize_result
                        assert initialized is not None
                        instructions = initialized.instructions
                        assert instructions
                        assert "Before your first AstroPhoto tool call, call connect once" in instructions
                        for name in ("role", "list_tool_categories", "list_category_tools", "call_tool"):
                            assert name in instructions
                        assert registry.registrations() == []

                        registration = await client.call_tool("connect", {"role": "MCP Entry Test"})
                        assert registration.data == {"associated": True, "role": "MCP Entry Test"}
                        assert registry.registrations() == ["MCP Entry Test"]

                        categories = await client.call_tool("list_tool_categories", {})
                        assert "canvas" in {entry["name"] for entry in categories.data["categories"]}
                        tools = await client.call_tool("list_category_tools", {"category": "canvas"})
                        assert "canvas_get" in {entry["name"] for entry in tools.data["tools"]}
            finally:
                server.should_exit = True
                await asyncio.wait_for(task, timeout=5)

    asyncio.run(run())
