"""Input contract for reading and comparing a live node preview."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ...api.contract import CanonicalId, InputModel, OutputModel
from ...core.config import CANVAS_PREVIEW_MAX, CANVAS_PREVIEW_MIN
from ..canvas.schemas import CanvasID


class CompareInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    session_id: CanvasID
    target_id: CanvasID
    node_id: Annotated[int, Field(ge=0)]
    input_ref: CanvasID
    view: str = "full"


class CanvasDimensions(InputModel):
    width: Annotated[int, Field(ge=CANVAS_PREVIEW_MIN, le=CANVAS_PREVIEW_MAX)]
    max_height: Annotated[int, Field(ge=CANVAS_PREVIEW_MIN, le=CANVAS_PREVIEW_MAX)]


class PreviewSettings(OutputModel):
    canvas: CanvasDimensions
    canvas_min: int
    canvas_max: int
    revision: int
    default_factor: Literal[1, 2, 4, 8, 16]


class UpdatePreviewSettings(InputModel):
    expected_revision: int
    canvas: CanvasDimensions
    default_factor: Literal[1, 2, 4, 8, 16] | None = None


class ResultOwner(InputModel):
    owner: CanonicalId


class Edge(InputModel):
    node: str
    port: str


class SnapshotNode(InputModel):
    type: str
    inputs: dict[str, Edge | list[Edge] | str | bool | int | float | list[int] | list[list[int]] | None]


class Snapshot(InputModel):
    tab: CanonicalId
    sequence: int | None = Field(default=None, ge=0)
    graph: dict[str, SnapshotNode]
    binning: Literal[1, 2, 4, 8, 16]
