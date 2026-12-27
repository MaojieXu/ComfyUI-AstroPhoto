"""Resolve declared node inputs and allocate working output paths."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, TypedDict, cast

import numpy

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


@dataclass(frozen=True)
class ImageSourceContext:
    """Provide the current canvas with access to a selected library image."""

    resolve_image_callback: Callable[[str], Any]

    def resolve_image_source(self, source_locator_value: str) -> Any:
        """Return the cached image reference for a library selection.

        Args:
            source_locator_value: Library image or frame selector.
        """
        return self.resolve_image_callback(source_locator_value)

    def resolve_sequence_source(self, source_locator_value: str) -> Any:
        """Return cached sequence references for a library selection.

        Args:
            source_locator_value: Library sequence selector.
        """
        return self.resolve_image_callback(source_locator_value)


class ResourceNodeContext(Protocol):
    """Operations available to a resource node in the current canvas."""

    def merge_sequence_members(self, image_input_group: dict[str, object], sequence_input_group: dict[str, object]) -> object:
        """Publish a sequence of unique references."""
        ...

    def select_sequence_members(self, sequence_reference_values: object, selected_frame_names: str, *, is_multi_selection: bool) -> object:
        """Publish the selected frame or sequence."""
        ...

    def save_library_asset(self, source_reference_values: object, catalog_settings_text: str) -> int:
        """Submit formal inputs and return the import task ID."""
        ...

    def convert_to_comfy_image(self, source_image_reference: object) -> numpy.ndarray:
        """Return float32 RGB pixels for the native image writer."""
        ...

    def cache_image_tensor(self, input_image_tensor: object) -> object:
        """Publish one native tensor as a managed canvas frame."""
        ...


@dataclass
class NodeExecutionContext:
    """Bind frame paths, controls and allocated outputs for one execution."""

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
