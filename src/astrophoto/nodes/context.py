"""Resolve declared node inputs and allocate working output paths."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict, cast

from .declarations.parameters import Parameter
from .declarations.ports import Input, Output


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


@dataclass
class NodeContext:
    """Image inputs and outputs use unscaled float32 FITS. Working values may extend beyond [0, 1]."""

    values: Mapping[Input[Any] | Parameter[Any], object]
    paths: Mapping[Output, tuple[Path, ...]]
    env: Any
    checkpoint: Callable[[], None]
    input_sizes: dict[Input[Any], tuple[int, int]] = field(default_factory=dict)
    input_ranges: dict[Input[Any], tuple[float, float]] = field(default_factory=dict)
    region_report: list[RegionReport] = field(default_factory=list)
    sampling_size: tuple[int, int] | None = None

    def __getitem__[T](self, declared_node_input: Input[T] | Parameter[T]) -> T:
        """Resolve an input or parameter by its declaration."""
        return cast(T, self.values[declared_node_input])

    def output_path(self, port: Output, index: int = 0) -> Path:
        """Return the assigned working path for one result member."""
        return self.paths[port][index]
