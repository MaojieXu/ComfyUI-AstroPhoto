"""Input contract for reading and comparing a live node preview."""

from typing import Annotated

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


class UpdatePreviewSettings(InputModel):
    expected_revision: int
    canvas: CanvasDimensions


class ResultOwner(InputModel):
    owner: CanonicalId
