"""Expose current-canvas operations without controlling a browser from MCP."""

from typing import Annotated
from uuid import UUID

from pydantic import Field, StrictInt
from fastmcp import Context

from ..api.canvas import catalog_page, command_status, dispatch, list_canvases, online_action, online_targets, search_nodes, select
from ..api.contracts import CanonicalID
from ..protocol.annotations import READ, WRITE_IDEMPOTENT
from ..protocol.binding import canvas_binding
from ..runtime.connections import session_id as mcp_session_id


NodeId = Annotated[StrictInt, Field(ge=0)]
Query = Annotated[str, Field(max_length=200)]


def register_canvas_tools(server, services, connections=None):

    @server.tool(annotations=READ)
    async def workflow_canvases() -> dict:
        """List open tabs. Choose an active canvas_id for reading or editing."""
        return await list_canvases(canvas_binding(services))

    @server.tool(annotations=READ)
    async def workflow_inspect(canvas_id: CanonicalID) -> dict:
        """Read node IDs, types and edges of the active AstroPhoto draft."""
        return await online_action(canvas_binding(services), canvas_id, "draft_inspect")

    @server.tool(annotations=READ)
    async def workflow_get(canvas_id: CanonicalID) -> dict:
        """Read the full live workflow JSON, including unsaved edits."""
        return await online_action(canvas_binding(services), canvas_id, "draft_get")

    @server.tool(annotations={**WRITE_IDEMPOTENT, "destructiveHint": True})
    async def workflow_replace(canvas_id: CanonicalID, workflow: dict, command_id: CanonicalID, ctx: Context) -> dict:
        """Replace the active draft with native workflow JSON without saving."""
        return await online_action(canvas_binding(services), canvas_id, "draft_replace", command_id,
                                   connections=connections, sid=mcp_session_id(ctx), workflow=workflow)

    @server.tool(annotations={**WRITE_IDEMPOTENT, "destructiveHint": True})
    async def workflow_patch(canvas_id: CanonicalID, patch: Annotated[list[dict], Field(min_length=1)],
                             command_id: CanonicalID, ctx: Context) -> dict:
        """Apply JSON Patch to workflow_get JSON. Array paths use indices, not node IDs."""
        return await online_action(canvas_binding(services), canvas_id, "draft_patch", command_id,
                                   connections=connections, sid=mcp_session_id(ctx), patch=patch)

    @server.tool(annotations=READ)
    async def canvas_list_sessions() -> dict:
        """List connected ComfyUI pages and their current workflow/graph targets."""
        return {"sessions": await online_targets(canvas_binding(services))}

    @server.tool(annotations=READ)
    async def canvas_get(session_id: UUID | None = None, target_id: UUID | None = None) -> dict:
        """Read the live graph, including unsaved nodes, widget values, slots and links."""
        canvas = canvas_binding(services)
        return await dispatch(canvas, await select(canvas, session_id), {
            "action": "inspect", **({"target_id": str(target_id)} if target_id else {}),
        })

    @server.tool(annotations=READ)
    async def canvas_find_nodes(
        query: Query = "", node_id: NodeId | None = None, session_id: UUID | None = None, target_id: UUID | None = None,
    ) -> dict:
        """Find instances in the current graph by title, node type or graph-local node ID."""
        payload = {"action": "find", "query": query}
        if node_id is not None:
            payload["node_id"] = node_id
        if target_id is not None:
            payload["target_id"] = str(target_id)
        canvas = canvas_binding(services)
        return await dispatch(canvas, await select(canvas, session_id), payload)

    @server.tool(annotations=READ)
    async def node_search(
        query: Query, canvas_id: CanonicalID | None = None,
        limit: Annotated[int, Field(strict=True, ge=1, le=10)] = 10,
        cursor: Annotated[str, Field(min_length=1, max_length=8192,
                                     description="Use next_cursor with the same query and limit.")] | None = None,
    ) -> dict:
        """Find AstroPhoto node types by name, ID, category, or alias. Narrow the query for fewer matches."""
        canvas = canvas_binding(services)
        return await search_nodes(canvas, await catalog_page(canvas, canvas_id), query, limit, cursor)

    @server.tool(annotations=READ)
    async def node_describe(node_type: Query, canvas_id: CanonicalID | None = None) -> dict:
        """Read the host definition for an AstroPhoto node type."""
        canvas = canvas_binding(services)
        return await dispatch(canvas, await catalog_page(canvas, canvas_id),
                              {"action": "node_describe", "node_type": node_type})

    @server.tool(annotations=READ)
    async def canvas_command_status(command_id: CanonicalID) -> dict:
        """Check the receipt before retrying an edit whose outcome is unconfirmed."""
        return await command_status(canvas_binding(services), command_id)

    @server.tool(annotations=READ)
    async def canvas_list_subgraphs(session_id: UUID, target_id: UUID) -> dict:
        """List the main graph and each subgraph instance without switching the canvas."""
        return await dispatch(canvas_binding(services), session_id,
                              {"action": "canvas_list_subgraphs", "target_id": str(target_id)})

    @server.tool
    async def canvas_open_subgraph(session_id: UUID, target_id: UUID, graph_id: Query, request_id: UUID) -> dict:
        """Open an instance from canvas_list_subgraphs; root returns to the main canvas."""
        return await dispatch(canvas_binding(services), session_id,
                              {"action": "canvas_open_subgraph", "target_id": str(target_id),
                               "graph_id": graph_id}, request_id)
