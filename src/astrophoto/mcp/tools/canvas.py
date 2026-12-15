"""Expose current-canvas operations without controlling a browser from MCP."""

from functools import partial
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr, model_validator
from fastmcp import Context

from ..api.canvas import catalog_page, command_status, dispatch, list_canvases, online_action, online_targets, search_nodes, select
from ..api.contracts import CanonicalID
from ..protocol.annotations import READ, WRITE_IDEMPOTENT
from ..protocol.binding import canvas_binding
from ..runtime.connections import session_id as mcp_session_id


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


NodeId = Annotated[StrictInt, Field(ge=0)]
Alias = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")]
Scalar = StrictBool | StrictInt | StrictFloat | StrictStr


class NodeRef(Model):
    node_id: NodeId | None = None
    ref: Alias | None = None

    @model_validator(mode="after")
    def exactly_one_reference(self):
        if (self.node_id is None) == (self.ref is None):
            raise ValueError("Provide exactly one node_id or ref")
        return self


class Endpoint(NodeRef):
    slot: NodeId


class Add(Model):
    action: Literal["add_node"]
    node_type: Annotated[str, Field(min_length=1, max_length=200)]
    ref: Alias | None = None
    position: tuple[float, float] | None = Field(default=None, description="Coordinates in the graph")


class Update(NodeRef):
    action: Literal["set_parameters"]
    values: Annotated[dict[str, Scalar], Field(min_length=1, max_length=32)]


class Remove(NodeRef):
    action: Literal["remove_node"]


class Connect(Model):
    action: Literal["connect"]
    source: Endpoint = Field(alias="from")
    target: Endpoint = Field(alias="to")
    replace: StrictBool = False


class Disconnect(Endpoint):
    action: Literal["disconnect"]


Command = Annotated[Add | Update | Remove | Connect | Disconnect, Field(discriminator="action")]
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

    @server.tool(annotations={"destructiveHint": True, "openWorldHint": False, "idempotentHint": True})
    async def canvas_apply(
        session_id: UUID, target_id: UUID, expected_revision: UUID,
        command_id: UUID, commands: Annotated[list[Command], Field(min_length=1, max_length=32)],
        ctx: Context,
    ) -> dict:
        """Apply canvas edits. Set parameters to update the node and its current preview."""
        payload = {"action": "apply", "target_id": str(target_id), "expected_revision": str(expected_revision),
                   "commands": [edit.model_dump(mode="json", by_alias=True, exclude_none=True) for edit in commands]}
        on_change = None
        if connections is not None:
            on_change = partial(connections.record_canvas_change, str(session_id), str(target_id),
                                str(command_id), mcp_session_id(ctx))
        return await dispatch(canvas_binding(services), session_id, payload, command_id, on_change=on_change)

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
