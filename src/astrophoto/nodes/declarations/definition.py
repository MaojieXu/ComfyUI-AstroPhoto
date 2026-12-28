"""Declare a node and validate its execution and component bindings."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy
from numpy.typing import NDArray

from ..context import NodeExecutionContext
from .components import (
    ChoiceSelectControl,
    NodeComponentDescriptor,
    NodeControlComponent,
    NodePreviewComponent,
    NumberFieldControlComponent,
    PointSelectorControl,
    RectangleSelectorControl,
    RegionGroupSelectorControl,
    SliderControlComponent,
    ToggleControlComponent,
)
from .locales import LocalizedTextValue
from .parameters import NodeParameterDescriptor
from .ports import NodeInputPort, NodeOutputPort

type NodeResourceActionKind = Literal["file", "folder", "aggregate", "extract", "select", "collect", "to_image", "from_image", "matrix"]


@dataclass(frozen=True)
class BatchExecutionPolicy:
    """Select the input whose members drive batch execution."""

    batch_source_input: NodeInputPort[Path] | str
    has_size_matching_requirement: bool = False


@dataclass(frozen=True)
class HostNodeDefinition:
    """Bind a stable node ID to its ports, controls and execution policy."""

    node_type_identifier: str
    display_title_text: LocalizedTextValue
    declared_output_ports: tuple[NodeOutputPort, ...]
    execution_backend_callback: Callable[[NodeExecutionContext], None] | None
    display_description_text: LocalizedTextValue = LocalizedTextValue("", "")
    declared_input_ports: tuple[NodeInputPort[Any], ...] = ()
    declared_parameter_descriptors: tuple[NodeParameterDescriptor[Any], ...] = ()
    batch_execution_policy: BatchExecutionPolicy | None = None
    declared_component_descriptors: tuple[NodeComponentDescriptor, ...] | None = None
    category_label_text: LocalizedTextValue | None = None
    resource_action_kind: NodeResourceActionKind | None = None
    is_terminal_node: bool = False
    image_backend_callback: Callable[..., NDArray[numpy.float32]] | None = None

    is_frame_adapter_enabled: bool = False
    node_search_aliases: tuple[str, ...] = ()
    resource_execution_callback: Callable[..., Any] | None = None
    trial_execution_policy: str = "disabled"
    trial_margin_pixels: int = 0

    def __post_init__(self) -> None:
        """Reject inconsistent declarations before host registration."""
        if self.trial_execution_policy not in ("disabled", "full_frame", "local", "local_with_margin"):
            raise ValueError("Unknown parameter trial policy")
        if type(self.trial_margin_pixels) is not int or self.trial_margin_pixels < 0 or (
            self.trial_execution_policy == "local_with_margin"
        ) != bool(self.trial_margin_pixels):
            raise ValueError("Only local_with_margin requires a positive pixel margin")
        reserved_parameter_names = {
            "astrophoto_canvas_id",
            "astrophoto_preview",
            "astrophoto_frame",
            "astrophoto_readonly",
            "astrophoto_view",
        }
        if (
            not self.node_type_identifier.isidentifier()
            or (self.resource_execution_callback is not None and self.resource_action_kind in (None, "matrix"))
            or (self.resource_action_kind not in (None, "matrix") and not callable(self.resource_execution_callback))
            or (
                self.resource_action_kind is None
                and (
                    not self.declared_output_ports
                    or callable(self.execution_backend_callback) == callable(self.image_backend_callback)
                )
            )
            or (
                self.image_backend_callback is not None
                and (
                    self.resource_action_kind
                    or self.batch_execution_policy
                    or len(self.declared_input_ports) != 1
                    or len(self.declared_output_ports) != 1
                )
            )
            or (
                self.resource_action_kind is not None
                and (
                    self.execution_backend_callback is not None
                    or self.batch_execution_policy is not None
                    or self.declared_component_descriptors is None
                )
            )
        ):
            raise ValueError(self.node_type_identifier)
        declared_field_descriptors: tuple[NodeInputPort[Any] | NodeParameterDescriptor[Any], ...] = (
            *self.declared_input_ports,
            *self.declared_parameter_descriptors,
        )
        for declared_field_descriptor in declared_field_descriptors:
            declared_field_identifier = (
                declared_field_descriptor.node_port_identifier
                if isinstance(declared_field_descriptor, NodeInputPort)
                else declared_field_descriptor.declared_parameter_identifier
            )
            if (
                not declared_field_identifier.isidentifier()
                or declared_field_identifier in reserved_parameter_names
            ):
                raise ValueError(declared_field_identifier)
            reserved_parameter_names.add(declared_field_identifier)
        if len(
            {declared_output_port.node_port_identifier for declared_output_port in self.declared_output_ports}
        ) != len(self.declared_output_ports) or any(
            not declared_output_port.node_port_identifier.isidentifier()
            for declared_output_port in self.declared_output_ports
        ):
            raise ValueError("Invalid output identifiers")
        for localized_title_text in (
            self.display_title_text,
            *(
                declared_label_descriptor.port_display_label
                if isinstance(declared_label_descriptor, NodeInputPort)
                else declared_label_descriptor.parameter_display_label
                for declared_label_descriptor in declared_field_descriptors
            ),
            *(declared_output_port.port_display_label for declared_output_port in self.declared_output_ports),
        ):
            if not localized_title_text.english_text_value.strip() or not localized_title_text.chinese_text_value.strip():
                raise ValueError("Missing translation")
        for declared_parameter_descriptor in self.declared_parameter_descriptors:
            if (
                declared_parameter_descriptor.relative_input_port is not None
                and declared_parameter_descriptor.relative_input_port not in self.declared_input_ports
            ):
                geometry_reference_kind = (
                    "geometry" if declared_parameter_descriptor.geometry_selection_kind else "input"
                )
                raise ValueError(
                    f"Unknown {geometry_reference_kind} reference for {declared_parameter_descriptor.declared_parameter_identifier}"
                )
        if self.batch_execution_policy and (
            self.batch_execution_policy.batch_source_input not in self.declared_input_ports
            or self.batch_execution_policy.batch_source_input.port_media_kind != "image"
            or self.batch_execution_policy.batch_source_input.is_port_optional
            or any(
                declared_output_port.port_media_kind != "image"
                for declared_output_port in self.declared_output_ports
            )
        ):
            raise ValueError("Invalid batch source")
        resolve_node_components(self)


def _validate_region_controls(
    selected_region_component: RegionGroupSelectorControl,
    available_node_components: tuple[NodeComponentDescriptor, ...],
) -> None:
    """Require valid grid, filter and override bindings for one region selector.

    Args:
        selected_region_component: Region selector whose control bindings are validated.
        available_node_components: Complete ordered set of declared node components.
    """
    declared_control_bindings = {
        resolved_component_descriptor.bound_parameter_descriptor
        for resolved_component_descriptor in available_node_components
        if isinstance(resolved_component_descriptor, NodeControlComponent)
    }
    override_parameter_keys = [
        override_parameter_key
        for override_parameter_key, _ in selected_region_component.parameter_override_records
    ]
    override_parameter_references = [
        override_parameter_field
        for _, override_parameter_field in selected_region_component.parameter_override_records
    ]
    if selected_region_component.automatic_filter_parameter is not None:
        if type(selected_region_component.automatic_filter_parameter.default_parameter_value) is not bool:
            raise ValueError("Expected boolean automatic filter")
        override_parameter_references.append(selected_region_component.automatic_filter_parameter)
    if selected_region_component.grid_parameter_descriptor is not None:
        if type(selected_region_component.grid_parameter_descriptor.default_parameter_value) is not int:
            raise ValueError("Expected integer region grid")
        override_parameter_references.append(selected_region_component.grid_parameter_descriptor)
    if (
        len(set(override_parameter_keys)) != len(override_parameter_keys)
        or not all(override_parameter_keys)
        or not declared_control_bindings.issuperset(
            [*override_parameter_references, *selected_region_component.indicator_parameter_descriptors]
        )
    ):
        raise ValueError("Invalid region control binding")
    if len(selected_region_component.default_region_size) != 2 or any(
        type(region_axis_dimension) is not int or region_axis_dimension < 1
        for region_axis_dimension in selected_region_component.default_region_size
    ):
        raise ValueError("Invalid region size")


def resolve_node_components(declared_node_definition: HostNodeDefinition) -> tuple[NodeComponentDescriptor, ...]:
    """Resolve ordered descriptors against the original declaration fields.

    Args:
        declared_node_definition: Node declaration whose preview and control descriptors are resolved.
    """
    declared_preview_sources: tuple[NodeInputPort[Any] | NodeOutputPort, ...] = (
        *declared_node_definition.declared_input_ports,
        *declared_node_definition.declared_output_ports,
    )
    if declared_node_definition.declared_component_descriptors is None:
        return (
            NodePreviewComponent(
                *declared_preview_sources,
                default_preview_port=declared_node_definition.declared_output_ports[0],
            ),
        )

    declared_preview_components: set[NodePreviewComponent] = set()
    bound_parameter_declarations: set[NodeParameterDescriptor[Any]] = set()
    for resolved_component_descriptor in declared_node_definition.declared_component_descriptors:
        if isinstance(resolved_component_descriptor, NodePreviewComponent):
            if resolved_component_descriptor in declared_preview_components or any(
                declared_preview_source not in declared_preview_sources
                for declared_preview_source in resolved_component_descriptor.preview_source_ports
            ):
                raise ValueError("Duplicate preview or unknown preview source")
            declared_preview_components.add(resolved_component_descriptor)
            continue
        if not isinstance(
            resolved_component_descriptor,
            (
                SliderControlComponent,
                NumberFieldControlComponent,
                ToggleControlComponent,
                ChoiceSelectControl,
                RectangleSelectorControl,
                PointSelectorControl,
                RegionGroupSelectorControl,
            ),
        ):
            raise ValueError("Unsupported node component")
        bound_parameter_descriptor = resolved_component_descriptor.bound_parameter_descriptor
        if (
            bound_parameter_descriptor not in declared_node_definition.declared_parameter_descriptors
            or bound_parameter_descriptor in bound_parameter_declarations
        ):
            raise ValueError(
                f"Unknown or duplicate component binding for {bound_parameter_descriptor.declared_parameter_identifier}"
            )
        bound_parameter_declarations.add(bound_parameter_descriptor)
        if (
            isinstance(resolved_component_descriptor, ChoiceSelectControl)
            and resolved_component_descriptor.option_display_labels
            and len(resolved_component_descriptor.option_display_labels)
            != len(bound_parameter_descriptor.choice_option_values)
        ):
            raise ValueError(
                f"Option labels must match {bound_parameter_descriptor.declared_parameter_identifier}"
            )
        if (
            isinstance(resolved_component_descriptor, NodeControlComponent)
            and resolved_component_descriptor.control_visibility_condition
        ):
            visibility_selector_parameter, visibility_option_values = (
                resolved_component_descriptor.control_visibility_condition
            )
            is_visibility_option_valid = (
                all(type(declared_option_value) is bool for declared_option_value in visibility_option_values)
                if isinstance(visibility_selector_parameter.default_parameter_value, bool)
                else all(
                    declared_option_value in visibility_selector_parameter.choice_option_values
                    for declared_option_value in visibility_option_values
                )
            )
            if (
                visibility_selector_parameter not in declared_node_definition.declared_parameter_descriptors
                or visibility_selector_parameter is bound_parameter_descriptor
                or not visibility_option_values
                or not is_visibility_option_valid
            ):
                raise ValueError(
                    f"Invalid visibility condition for {bound_parameter_descriptor.declared_parameter_identifier}"
                )
        if isinstance(
            resolved_component_descriptor,
            (RectangleSelectorControl, PointSelectorControl, RegionGroupSelectorControl),
        ):
            selector_geometry_kind = (
                "rect"
                if isinstance(resolved_component_descriptor, RectangleSelectorControl)
                else "points"
                if isinstance(resolved_component_descriptor, PointSelectorControl)
                else "regions"
            )
            if (
                bound_parameter_descriptor.geometry_selection_kind != selector_geometry_kind
                or resolved_component_descriptor.target_preview_component
                not in declared_node_definition.declared_component_descriptors
                or bound_parameter_descriptor.relative_input_port
                not in resolved_component_descriptor.target_preview_component.preview_source_ports
            ):
                raise ValueError(
                    f"Invalid geometry selector for {bound_parameter_descriptor.declared_parameter_identifier}"
                )
            if isinstance(resolved_component_descriptor, RegionGroupSelectorControl):
                _validate_region_controls(
                    resolved_component_descriptor,
                    declared_node_definition.declared_component_descriptors,
                )
            if (
                isinstance(resolved_component_descriptor, RectangleSelectorControl)
                and (crop_output_port := resolved_component_descriptor.crop_output_port) is not None
            ):
                if (
                    crop_output_port.port_media_kind != "image"
                    or crop_output_port not in declared_node_definition.declared_output_ports
                    or crop_output_port not in resolved_component_descriptor.target_preview_component.preview_source_ports
                ):
                    raise ValueError(
                        f"Invalid crop output for {bound_parameter_descriptor.declared_parameter_identifier}"
                    )
        elif isinstance(resolved_component_descriptor, (SliderControlComponent, NumberFieldControlComponent)):
            if type(bound_parameter_descriptor.default_parameter_value) not in (int, float):
                raise ValueError(
                    f"Expected a numeric parameter for {bound_parameter_descriptor.declared_parameter_identifier}"
                )
        elif isinstance(resolved_component_descriptor, ToggleControlComponent):
            if type(bound_parameter_descriptor.default_parameter_value) is not bool:
                raise ValueError(
                    f"Expected a Boolean parameter for {bound_parameter_descriptor.declared_parameter_identifier}"
                )
        elif not isinstance(bound_parameter_descriptor.default_parameter_value, str):
            raise ValueError(
                f"Expected a choice parameter for {bound_parameter_descriptor.declared_parameter_identifier}"
            )
    return declared_node_definition.declared_component_descriptors
