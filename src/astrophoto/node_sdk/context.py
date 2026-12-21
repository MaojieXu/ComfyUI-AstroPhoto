from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict, cast

from .parameters import Parameter, Rect, Regions
from .ports import Input, Output


class RegionReport(TypedDict):
    """One entry per source region, with channels in storage order."""

    index: int
    total: int
    valid: list[int]
    levels: list[float | None]
    dispersion: list[float | None]
    residual_sigma: list[float | None]
    accepted: list[bool]
    reason: str


@dataclass(frozen=True)
class Geometry:
    original_size: tuple[int, int]
    current_size: tuple[int, int]

    @property
    def scale_x(self) -> float:
        return self.current_size[0] / self.original_size[0]

    @property
    def scale_y(self) -> float:
        return self.current_size[1] / self.original_size[1]

    def map_rect(self, rect: Rect) -> Rect:
        x, y, width, height = rect
        full_width, full_height = self.original_size
        current_width, current_height = self.current_size
        if x + width > full_width or y + height > full_height:
            raise ValueError("Rectangle outside the original image")
        left = x * current_width // full_width
        top = y * current_height // full_height
        right = ((x + width) * current_width + full_width - 1) // full_width
        bottom = ((y + height) * current_height + full_height - 1) // full_height
        return left, top, right - left, bottom - top


@dataclass
class NodeContext:
    """Image inputs and outputs use unscaled float32 FITS. Working values may extend beyond [0, 1]."""

    values: Mapping[Input[Any] | Parameter[Any], object]
    paths: Mapping[Output, tuple[Path, ...]]
    env: Any
    compute_factor: int
    checkpoint: Callable[[], None]
    geometry: dict[Input[Any], Geometry] = field(default_factory=dict)
    input_ranges: dict[Input[Any], tuple[float, float]] = field(default_factory=dict)
    # Full-resolution dimensions for outputs that change the input grid.
    output_sizes: dict[Output, tuple[int, int]] = field(default_factory=dict)
    # Leased originals for preview statistics. Decode raw samples with samples.working_scale.
    range_sources: dict[Input[Any], Path] = field(default_factory=dict)
    original_regions: dict[Parameter[Any], Regions] = field(default_factory=dict)
    region_report: list[RegionReport] = field(default_factory=list)
    sampling_size: tuple[int, int] | None = None

    def __getitem__[T](self, field: Input[T] | Parameter[T]) -> T:
        return cast(T, self.values[field])

    def output_path(self, port: Output, index: int = 0) -> Path:
        return self.paths[port][index]
