"""Inspect and tune an online node using ordered PNG previews."""

from base64 import b64encode
import json
from typing import Annotated, Literal

from fastmcp import Context
from pydantic import Field, JsonValue, StrictBool, StrictInt
from fastmcp.tools import ToolResult
from mcp.types import ImageContent, TextContent

from ..api.canvas import decide, inspect_node, observe, online_action
from ..api.contracts import CanonicalID
from ..runtime.connections import session_id as mcp_session_id
from ..protocol.annotations import READ, WRITE_IDEMPOTENT
from ..protocol.binding import canvas_binding
from .canvas import NodeId


Token = Annotated[str, Field(min_length=1, max_length=256, pattern=r"^\S+$")]
Region = Annotated[list[StrictInt], Field(min_length=4, max_length=4, description="Preview pixels [x,y,width,height] from top left")]
Stretch = Literal["none", "normal", "strong"]


def _result(meta, images):
    labels = ", ".join(f"图 {i} = {item['side']}" for i, item in enumerate(meta["images"], 1))
    content = [TextContent(type="text", text=f"{labels}\n{json.dumps(meta, ensure_ascii=False)}")]
    content.extend(ImageContent(type="image", data=b64encode(png).decode("ascii"), mime_type="image/png") for png in images)
    return ToolResult(content=content, structured_content=meta)


def register_node_tools(server, services, connections=None):
    @server.tool(annotations=READ)
    async def node_inspect(canvas_id: CanonicalID, node_id: NodeId) -> dict:
        """Read instance values, editable parameters, edges, preview port counts and viewer states."""
        return await inspect_node(canvas_binding(services), canvas_id, node_id)

    @server.tool(annotations=WRITE_IDEMPOTENT)
    async def node_update(canvas_id: CanonicalID, node_id: NodeId, command_id: CanonicalID,
                          parameters: Annotated[dict[str, JsonValue], Field(min_length=1)], ctx: Context) -> dict:
        """Set editable parameters together. Readback confirms values, not preview readiness."""
        return await online_action(canvas_binding(services), canvas_id, "draft_update", command_id,
                                   connections=connections, sid=mcp_session_id(ctx), node_id=node_id, parameters=parameters)

    @server.tool(annotations=WRITE_IDEMPOTENT)
    async def node_preview(canvas_id: CanonicalID, node_id: NodeId, port: Token,
                           direction: Literal["input", "output"] = "output",
                           index: Annotated[StrictInt, Field(ge=0)] | None = None, frame_id: Token | None = None,
                           stretch: Stretch = "normal", linked: StrictBool = True, region: Region | None = None) -> ToolResult:
        """Fetch one PNG and establish the first computed output as best. For sequences choose zero-based index or frame_id."""
        return _result(*await observe(canvas_binding(services), canvas_id, node_id, port, direction, False,
                                      index, frame_id, stretch, linked, region))

    @server.tool(annotations=READ)
    async def node_compare(canvas_id: CanonicalID, node_id: NodeId, port: Token, frame_id: Token | None = None,
                           stretch: Stretch = "normal", linked: StrictBool = True, region: Region | None = None) -> ToolResult:
        """Compare best then current on one output with shared stretch. Reuse node_preview frame_id for sequences."""
        return _result(*await observe(canvas_binding(services), canvas_id, node_id, port, "output", True,
                                      None, frame_id, stretch, linked, region))

    @server.tool(annotations=WRITE_IDEMPOTENT)
    async def node_decide(canvas_id: CanonicalID, node_id: NodeId, port: Token, frame_id: Token,
                          best: Token, current: Token, choice: Literal["accept_current", "keep_best", "undecided", "cancel"],
                          ctx: Context, finish: StrictBool = False, tuned_parameters: list[Token] | None = None,
                          command_id: CanonicalID | None = None) -> dict:
        """Decide the observed pair. To restore and verify the winner set finish with tuned_parameters and command_id. No save or run."""
        return await decide(canvas_binding(services), canvas_id, node_id, port, frame_id, best, current,
                            choice, finish, tuned_parameters, command_id, connections, mcp_session_id(ctx))
