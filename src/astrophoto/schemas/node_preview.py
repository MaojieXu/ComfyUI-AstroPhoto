"""HTTP input for rendering an exact published node result."""

from typing import Literal, Self

from pydantic import Field, model_validator

from .common import InputModel, ResourceId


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
