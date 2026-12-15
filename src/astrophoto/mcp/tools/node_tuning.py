"""Inspect a canvas node and compare its current result with its input."""

from typing import Annotated, Literal
from uuid import UUID

from fastmcp import Context
from pydantic import Field, JsonValue
from fastmcp.tools import ToolResult
from mcp.types import ImageContent, TextContent

from ..api.canvas import compare, dispatch, online_action
from ..api.contracts import CanonicalID
from ..runtime.connections import session_id as mcp_session_id
from ..protocol.annotations import READ, WRITE_IDEMPOTENT
from ..protocol.binding import canvas_binding
from .canvas import NodeId


def register_node_tools(server, services, connections=None):
    @server.tool(annotations=READ)
    async def node_inspect(canvas_id: CanonicalID, node_id: NodeId) -> dict:
        """Read instance values, editable parameters, adjacent edges and observed preview states."""
        return await online_action(canvas_binding(services), canvas_id, "draft_node", node_id=node_id)

    @server.tool(annotations=WRITE_IDEMPOTENT)
    async def node_update(canvas_id: CanonicalID, node_id: NodeId, command_id: CanonicalID,
                          parameters: Annotated[dict[str, JsonValue], Field(min_length=1)], ctx: Context) -> dict:
        """Set editable parameters together. Readback confirms values, not preview readiness."""
        return await online_action(canvas_binding(services), canvas_id, "draft_update", command_id,
                                   connections=connections, sid=mcp_session_id(ctx), node_id=node_id, parameters=parameters)

    @server.tool(annotations=READ)
    async def node_input_inspect(session_id: UUID, target_id: UUID, node_id: NodeId) -> dict:
        """Read current parameters, available input reference, and any verified current result."""
        return await dispatch(canvas_binding(services), session_id,
                              {"action": "node_inspect", "target_id": str(target_id), "node_id": node_id})

    @server.tool(annotations=READ)
    async def node_compare(session_id: UUID, target_id: UUID, node_id: NodeId, input_ref: UUID,
                           view: Literal["full", "center", "tl", "tr", "bl", "br"] = "full") -> ToolResult:
        """Compare the node input with its latest completed result."""
        result = await compare(canvas_binding(services), session_id, target_id, node_id, input_ref, view)
        images = result.pop("images")
        content = []
        for item in images:
            content.extend([TextContent(type="text", text=item["side"]),
                            ImageContent(type="image", data=item.pop("data"), mimeType="image/png")])
        return ToolResult(content=content, structured_content={**result, "images": images})
