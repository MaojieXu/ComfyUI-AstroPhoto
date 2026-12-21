"""Commands for a live browser. Only full graph payloads use the host's open format."""

from typing import Annotated, Literal

from pydantic import Field, JsonValue, model_validator

from .common import InputModel, OutputModel, ResourceId

Name = Annotated[str, Field(min_length=1, max_length=180, pattern=r'^[^\\/:*?"<>|\x00-\x1f]+$')]
Point = Annotated[list[float], Field(min_length=2, max_length=2)]
Slot = Annotated[int, Field(ge=0)]
NodeId = Annotated[int, Field(ge=0, le=9_007_199_254_740_991)]
Text = Annotated[str, Field(min_length=1)]


class Browser(InputModel):
    client_id: Text


class Result(OutputModel):
    ok: bool
    data: dict[str, JsonValue] = Field(default_factory=dict)
    error: str | None = None


class Reply(Browser):
    request_id: ResourceId
    result: Result


class Page(InputModel):
    client_id: ResourceId | None = Field(None, description="Page number from SELECT_CLIENT when multiple pages are online.")


class Canvas(Page):
    canvas_id: ResourceId


class GraphNode(InputModel):
    model_config = {"extra": "allow"}
    id: NodeId
    type: Text


class Graph(InputModel):
    # Keep unknown host and extension fields when forwarding official JSON.
    model_config = {"extra": "allow"}
    nodes: list[GraphNode]
    links: list[JsonValue]
    version: float


class Create(Page):
    name: Name
    workflow: Graph | None = None


class Update(Canvas):
    name: Name | None = None
    workflow: Graph | None = None

    @model_validator(mode="after")
    def single_change(self) -> "Update":
        if (self.name is None) == (self.workflow is None):
            raise ValueError("Supply name or workflow")
        return self


class Close(Canvas):
    discard_changes: bool = False


class Types(Page):
    search: str = ""
    offset: Slot = 0
    limit: int = Field(100, ge=1, le=500)


class Definition(Page):
    type: Text


class Node(Canvas):
    node_id: NodeId


class Fields(InputModel):
    title: str | None = None
    position: Point | None = None
    size: Annotated[list[Annotated[float, Field(gt=0)]], Field(min_length=2, max_length=2)] | None = None
    parameters: dict[str, JsonValue] = Field(default_factory=dict)


class Add(Canvas, Fields):
    type: Text


class AddAsset(Canvas):
    asset_id: ResourceId = Field(description="Asset ID returned by asset_search.")
    file_id: ResourceId | None = Field(None, description="Sequence member ID. Omit to use the whole asset.")
    position: Point | None = Field(None, description="Optional [x, y] in canvas coordinates.")


class Change(Node, Fields):
    pass


class Connect(Canvas):
    source_node_id: NodeId
    source_slot: Slot
    target_node_id: NodeId
    target_slot: Slot


class Disconnect(Canvas):
    link_id: ResourceId


class Insert(Fields):
    op: Literal["add_node"]
    type: Text
    ref: Text | None = None


class Modify(Fields):
    op: Literal["update_node"]
    node_id: NodeId | Text


class Remove(InputModel):
    op: Literal["delete_node"]
    node_id: NodeId | Text


class Wire(InputModel):
    op: Literal["connect"]
    source: tuple[NodeId | Text, Slot] = Field(alias="from", strict=False)
    to: tuple[NodeId | Text, Slot] = Field(strict=False)


class Unwire(InputModel):
    op: Literal["disconnect"]
    link_id: ResourceId


class Batch(Canvas):
    operations: list[Annotated[Insert | Modify | Remove | Wire | Unwire, Field(discriminator="op")]] = Field(min_length=1)
