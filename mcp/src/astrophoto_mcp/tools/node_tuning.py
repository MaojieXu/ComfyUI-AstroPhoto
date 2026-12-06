"""Inspect a canvas node and compare its current result with its input."""

from typing import Literal
from uuid import UUID

from fastmcp.tools import ToolResult
from mcp.types import ImageContent, TextContent

from ..protocol.annotations import READ
from .canvas import NodeId


def register_node_tools(server, api):
    @server.tool(annotations=READ)
    async def node_inspect(session_id: UUID, target_id: UUID, node_id: NodeId) -> dict:
        """Read current parameters, available input reference, and any verified current result."""
        return await api.dispatch(session_id, {"action": "node_inspect", "target_id": str(target_id), "node_id": node_id})

    @server.tool(annotations=READ)
    async def node_compare(session_id: UUID, target_id: UUID, node_id: NodeId, input_ref: UUID,
                           view: Literal["full", "center", "tl", "tr", "bl", "br"] = "full") -> ToolResult:
        """Compare the node input with its latest completed result."""
        result = await api.compare(session_id, target_id, node_id, input_ref, view)
        images = result.pop("images")
        content = []
        for item in images:
            content.extend([TextContent(type="text", text=item["side"]),
                            ImageContent(type="image", data=item.pop("data"), mimeType="image/png")])
        return ToolResult(content=content, structured_content={**result, "images": images})
