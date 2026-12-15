"""Exercise the AstroPhoto entry flow through an isolated FastMCP HTTP server."""

import asyncio
import socket

import uvicorn
from fastmcp import Client

from astrophoto.mcp.runtime.connections import ConnectionRegistry
from astrophoto.mcp.server import create_http_app


def test_client_receives_instructions_and_usage_guide_before_discovering_tools(monkeypatch):
    monkeypatch.delenv("COMFYUI_URL", raising=False)

    async def run():
        registry = ConnectionRegistry()
        app = create_http_app("http://127.0.0.1:1", registry)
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
                        assert "usage_guide" in instructions
                        for name in ("list_tool_categories", "list_category_tools", "call_tool"):
                            assert name in instructions

                        guide = (await client.call_tool("usage_guide", {})).data
                        assert "equipment: Equipment records and groups" in guide
                        assert "canvas: Legacy page commands" in guide
                        assert "workflow: Online drafts" in guide
                        assert "workflow_canvases" in guide and "next_cursor" in guide
                        assert "auto-queue" in guide and "canvas_command_status" in guide
                        assert "list_category_tools: pass a category" in guide
                        assert "Rules" in guide
                        assert "resume only the original query" in guide and "operation and storage" not in guide

                        categories = await client.call_tool("list_tool_categories", {})
                        assert "canvas" in {entry["name"] for entry in categories.data["categories"]}
                        tools = await client.call_tool("list_category_tools", {"category": "canvas"})
                        assert "canvas_get" in {entry["name"] for entry in tools.data["tools"]}
                        workflow = await client.call_tool("list_category_tools", {"category": "workflow"})
                        names = {entry["name"] for entry in workflow.data["tools"]}
                        assert {"node_search", "node_describe", "node_update", "workflow_canvases"} <= names
            finally:
                server.should_exit = True
                await asyncio.wait_for(task, timeout=5)

    asyncio.run(run())
