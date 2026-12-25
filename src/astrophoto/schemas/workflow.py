"""Commands for a live browser. Only full graph payloads use the host's open format."""

from typing import Annotated, Literal

from pydantic import Field, JsonValue, model_validator

from .schema_models import InputModel, OutputModel, ResourceId

Name = Annotated[str, Field(min_length=1, max_length=180, pattern=r'^[^\\/:*?"<>|\x00-\x1f]+$')]
Point = Annotated[list[float], Field(min_length=2, max_length=2)]
Slot = Annotated[int, Field(ge=0)]
NodeId = Annotated[int, Field(ge=0, le=9_007_199_254_740_991)]
Text = Annotated[str, Field(min_length=1)]


class Browser(InputModel):
    """Identify the browser client issuing a workflow command."""

    client_id: Text


class Result(OutputModel):
    """Return command success data or one error message."""

    ok: bool
    data: dict[str, JsonValue] = Field(default_factory=dict)
    error: str | None = None


class Reply(Browser):
    """Correlate one workflow reply with its browser request."""

    request_id: ResourceId
    result: Result


class Page(InputModel):
    """Identify an optional target page for a workflow command."""

    client_id: ResourceId | None = Field(None, description="Page number from SELECT_CLIENT when multiple pages are online.")


class Canvas(Page):
    """Identify one workflow canvas for a command."""

    canvas_id: ResourceId


class GraphNode(InputModel):
    """Represent one host graph node while preserving unknown fields."""

    model_config = {"extra": "allow"}
    id: NodeId
    type: Text


class Graph(InputModel):
    """Represent one workflow graph while preserving unknown fields."""

    # Keep unknown host and extension fields when forwarding official JSON.
    model_config = {"extra": "allow"}
    nodes: list[GraphNode]
    links: list[JsonValue]
    version: float


class Create(Page):
    """Create a new workflow canvas."""

    name: Name
    workflow: Graph | None = None


class Update(Canvas):
    """Update either a workflow name or its graph."""

    name: Name | None = None
    workflow: Graph | None = None

    @model_validator(mode="after")
    def validate_single_change(self) -> "Update":
        """Require exactly one of workflow name or graph payload."""
        if (self.name is None) == (self.workflow is None):
            raise ValueError("Supply name or workflow")
        return self


class Close(Canvas):
    """Close a canvas and optionally discard unsaved changes."""

    discard_changes: bool = False


class Types(Page):
    """Search available node types with pagination."""

    search: str = ""
    offset: Slot = 0
    limit: int = Field(100, ge=1, le=500)


class Definition(Page):
    """Read one node definition by registered type."""

    type: Text


class Node(Canvas):
    """Address one node on a canvas."""

    node_id: NodeId


class Fields(InputModel):
    """Carry optional node fields shared by workflow mutations."""

    title: str | None = None
    position: Point | None = None
    size: Annotated[list[Annotated[float, Field(gt=0)]], Field(min_length=2, max_length=2)] | None = None
    parameters: dict[str, JsonValue] = Field(default_factory=dict)


class Add(Canvas, Fields):
    """Add one node of a registered type to a canvas."""

    type: Text


class AddAsset(Canvas):
    """Add one library asset or selected file to a canvas."""

    asset_id: ResourceId = Field(description="Asset ID returned by asset_search.")
    file_id: ResourceId | None = Field(None, description="Sequence member ID. Omit to use the whole asset.")
    position: Point | None = Field(None, description="Optional [x, y] in canvas coordinates.")


class Change(Node, Fields):
    """Change optional fields on one canvas node."""

    pass


class Connect(Canvas):
    """Connect one source output slot to a target input slot."""

    source_node_id: NodeId
    source_slot: Slot
    target_node_id: NodeId
    target_slot: Slot


class Disconnect(Canvas):
    """Remove one connection from a canvas."""

    link_id: ResourceId


class Insert(Fields):
    """Insert a node as one operation inside a batch."""

    op: Literal["add_node"]
    type: Text
    ref: Text | None = None


class Modify(Fields):
    """Modify a node as one operation inside a batch."""

    op: Literal["update_node"]
    node_id: NodeId | Text


class Remove(InputModel):
    """Remove a node as one operation inside a batch."""

    op: Literal["delete_node"]
    node_id: NodeId | Text


class Wire(InputModel):
    """Connect two nodes as one operation inside a batch."""

    op: Literal["connect"]
    source: tuple[NodeId | Text, Slot] = Field(alias="from", strict=False)
    to: tuple[NodeId | Text, Slot] = Field(strict=False)


class Unwire(InputModel):
    """Remove a connection as one operation inside a batch."""

    op: Literal["disconnect"]
    link_id: ResourceId


class Batch(Canvas):
    """Apply an ordered list of node mutations to a canvas."""

    operations: list[Annotated[Insert | Modify | Remove | Wire | Unwire, Field(discriminator="op")]] = Field(min_length=1)
