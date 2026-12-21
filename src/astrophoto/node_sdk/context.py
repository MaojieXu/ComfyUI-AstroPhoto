from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from .parameters import Parameter
from .ports import Input, Output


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


@dataclass
class NodeContext:
    values: Mapping[Input[Any] | Parameter[Any], object]
    paths: Mapping[Output, tuple[Path, ...]]
    env: Any
    compute_factor: int
    checkpoint: Callable[[], None]
    geometry: dict[Input[Any], Geometry] = field(default_factory=dict)
    input_ranges: dict[Input[Any], tuple[float, float]] = field(default_factory=dict)
    # Full-resolution dimensions for outputs that change the input grid.
    output_sizes: dict[Output, tuple[int, int]] = field(default_factory=dict)

    def __getitem__[T](self, field: Input[T] | Parameter[T]) -> T:
        return cast(T, self.values[field])

    def output_path(self, port: Output, index: int = 0) -> Path:
        return self.paths[port][index]
