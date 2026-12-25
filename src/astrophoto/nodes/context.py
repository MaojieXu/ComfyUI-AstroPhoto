"""Resolve declared node inputs and allocate working output paths."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict, cast

from .declarations.parameters import NodeParameterDescriptor
from .declarations.ports import NodeInputPort, NodeOutputPort


class RegionStatisticsRecord(TypedDict):
    """One entry per source region, with channels in storage order."""

    source_region_index: int
    total_region_count: int
    valid_pixel_counts: list[int]
    channel_level_values: list[float | None]
    channel_dispersion_values: list[float | None]
    residual_sigma_values: list[float | None]
    accepted_region_flags: list[bool]
    rejection_reason_text: str


@dataclass
class NodeExecutionContext:
    """Image inputs and outputs use unscaled float32 FITS. Working values may extend beyond [0, 1]."""

    declared_input_value_map: Mapping[NodeInputPort[Any] | NodeParameterDescriptor[Any], object]
    output_paths_by_port: Mapping[NodeOutputPort, tuple[Path, ...]]
    software_environment_context: Any
    execution_checkpoint_callback: Callable[[], None]
    input_sizes_by_port: dict[NodeInputPort[Any], tuple[int, int]] = field(default_factory=dict)
    input_ranges_by_port: dict[NodeInputPort[Any], tuple[float, float]] = field(default_factory=dict)
    region_statistics_records: list[RegionStatisticsRecord] = field(default_factory=list)
    sampling_dimension_size: tuple[int, int] | None = None

    def __getitem__[T](self, declared_node_input: NodeInputPort[T] | NodeParameterDescriptor[T]) -> T:
        """Resolve an input or parameter by its declaration."""
        return cast(T, self.declared_input_value_map[declared_node_input])

    def get_output_path(self, declared_output_port: NodeOutputPort, member_position_index: int = 0) -> Path:
        """Return the assigned working path for one result member."""
        return self.output_paths_by_port[declared_output_port][member_position_index]
