"""HTTP input for rendering an exact published node result."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .common import InputModel, OutputModel, ResourceId
from .workflow import Canvas, NodeId, Result, Slot

Coordinate = Annotated[float, Field(ge=0, le=1)]
Extent = Annotated[int, Field(ge=1, le=2048)]
Center = Annotated[list[Coordinate], Field(min_length=2, max_length=2)]
Size = Annotated[list[Extent], Field(min_length=2, max_length=2)]


class PreviewTarget(InputModel):
    node_id: NodeId
    port: str | None = Field(None, min_length=1)
    frame: Slot = 0
    expected_generation: ResourceId | None = None


class RefreshPreview(Canvas, PreviewTarget):
    pass


class PreviewDisplay(InputModel):
    stretch: Literal["none", "normal", "strong"] = "normal"
    stretch_scope: Literal["shared", "independent"] = "shared"
    linked: bool = True
    max_edge: Extent = 1024


class FullPreview(RefreshPreview, PreviewDisplay):
    pass


class Region(InputModel):
    center: Center = Field(default_factory=lambda: [0.5, 0.5])
    size: Size = Field(default_factory=lambda: [512, 512])
    scale: Literal["native", "matched"] = "native"


class CropPreview(FullPreview, Region):
    pass


class InspectPreview(FullPreview):
    layout: Literal["corners_center", "grid_3x3"] = "corners_center"
    tile_size: Annotated[int, Field(ge=1, le=512)] = 384


class ComparePreview(Canvas, PreviewDisplay, Region):
    before: PreviewTarget
    after: PreviewTarget
    scale: Literal["native", "matched"] = "matched"


class PreviewImage(OutputModel):
    node_id: int
    port: str
    frame: Slot
    generation: ResourceId
    kind: Literal["preview", "output"]
    original_size: tuple[int, int]
    source_size: tuple[int, int]
    region: tuple[int, int, int, int]
    image_size: tuple[int, int]
    panel: str
    position: tuple[int, int]


class PreviewResult(Result):
    images: list[PreviewImage] = Field(default_factory=list)
    stretch: str | None = None
    stretch_scope: str | None = None
    scale: str | None = None


class NodeResultReference(InputModel):
    canvas_id: ResourceId
    node_id: str = Field(pattern=r"^[0-9]+(?:\.[0-9]+)*$")
    generation: ResourceId
    port: str = Field(min_length=1)


class NodeRenderRequest(InputModel):
    source: NodeResultReference
    baseline: NodeResultReference | None = None
    mode: Literal["none", "normal", "strong"]
    linked: bool
    native: bool = False

    @model_validator(mode="after")
    def same_canvas(self) -> Self:
        if self.baseline is not None and self.baseline.canvas_id != self.source.canvas_id:
            raise ValueError("Baseline must belong to the source canvas")
        return self
