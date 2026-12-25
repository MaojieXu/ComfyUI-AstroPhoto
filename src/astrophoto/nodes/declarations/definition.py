"""Declare a node and validate its execution and component bindings."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from ..context import NodeContext
from .components import Component, Control, NumberField, PointsSelector, Preview, RectSelector, RegionsSelector, Select, Slider, Toggle
from .locales import Text
from .parameters import Parameter
from .ports import Input, Output

type ResourceAction = Literal["file", "folder", "aggregate", "extract", "select", "collect_image", "collect_folder", "matrix"]


@dataclass(frozen=True)
class Batch:
    """Select the input whose members drive batch execution."""

    source: Input[Path]
    require_same_size: bool = False


@dataclass(frozen=True)
class NodeDefinition:
    """Bind a stable node ID to its ports, controls and execution policy."""

    node_id: str
    title: Text
    outputs: tuple[Output, ...]
    backend: Callable[[NodeContext], None] | None
    description: Text = Text("", "")
    inputs: tuple[Input[Any], ...] = ()
    parameters: tuple[Parameter[Any], ...] = ()
    execution: Batch | None = None
    components: tuple[Component, ...] | None = None
    category: Text | None = None
    resource: ResourceAction | None = None
    terminal: bool = False
    image_backend: Callable[..., NDArray[np.float32]] | None = None

    def __post_init__(self) -> None:
        """Reject inconsistent declarations before host registration."""
        reserved_parameter_names = {
            "astrophoto_canvas_id",
            "astrophoto_preview",
            "astrophoto_frame",
            "astrophoto_readonly",
            "astrophoto_view",
        }
        if (
            not self.node_id.isidentifier()
            or (self.resource is None and (not self.outputs or callable(self.backend) == callable(self.image_backend)))
            or (self.image_backend is not None and (self.resource or self.execution or len(self.inputs) != 1 or len(self.outputs) != 1))
            or (self.resource is not None and (self.backend is not None or self.execution is not None or self.components is None))
        ):
            raise ValueError(self.node_id)
        declared_field_descriptors: tuple[Input[Any] | Parameter[Any], ...] = (
            *self.inputs,
            *self.parameters,
        )
        for declared_field_descriptor in declared_field_descriptors:
            if (
                not declared_field_descriptor.id.isidentifier()
                or declared_field_descriptor.id in reserved_parameter_names
            ):
                raise ValueError(declared_field_descriptor.id)
            reserved_parameter_names.add(declared_field_descriptor.id)
        if len(
            {declared_output_port.id for declared_output_port in self.outputs}
        ) != len(self.outputs) or any(
            not declared_output_port.id.isidentifier()
            for declared_output_port in self.outputs
        ):
            raise ValueError("Invalid output identifiers")
        for localized_title_text in (
            self.title,
            *(
                declared_label_descriptor.label
                for declared_label_descriptor in (*declared_field_descriptors, *self.outputs)
            ),
        ):
            if not localized_title_text.en.strip() or not localized_title_text.zh.strip():
                raise ValueError("Missing translation")
        for declared_parameter_descriptor in self.parameters:
            if (
                declared_parameter_descriptor.relative_to is not None
                and declared_parameter_descriptor.relative_to not in self.inputs
            ):
                geometry_reference_kind = (
                    "geometry" if declared_parameter_descriptor.geometry else "input"
                )
                raise ValueError(
                    f"Unknown {geometry_reference_kind} reference for {declared_parameter_descriptor.id}"
                )
        if self.execution and (
            self.execution.source not in self.inputs
            or self.execution.source.kind != "image"
            or self.execution.source.optional
            or any(
                declared_output_port.kind != "image"
                for declared_output_port in self.outputs
            )
        ):
            raise ValueError("Invalid batch source")
        resolve_components(self)


def _validate_region_controls(
    selected_region_component: RegionsSelector,
    available_node_components: tuple[Component, ...],
) -> None:
    """Require valid grid, filter and override bindings for one region selector.

    Args:
        selected_region_component: Region selector whose control bindings are validated.
        available_node_components: Complete ordered set of declared node components.
    """
    declared_control_bindings = {
        resolved_component_descriptor.bind
        for resolved_component_descriptor in available_node_components
        if isinstance(resolved_component_descriptor, Control)
    }
    override_parameter_keys = [
        override_parameter_key
        for override_parameter_key, _ in selected_region_component.overrides
    ]
    override_parameter_references = [
        override_parameter_field
        for _, override_parameter_field in selected_region_component.overrides
    ]
    if selected_region_component.auto_filter is not None:
        if type(selected_region_component.auto_filter.default) is not bool:
            raise ValueError("Expected boolean automatic filter")
        override_parameter_references.append(selected_region_component.auto_filter)
    if selected_region_component.grid is not None:
        if type(selected_region_component.grid.default) is not int:
            raise ValueError("Expected integer region grid")
        override_parameter_references.append(selected_region_component.grid)
    if (
        len(set(override_parameter_keys)) != len(override_parameter_keys)
        or not all(override_parameter_keys)
        or not declared_control_bindings.issuperset(
            [*override_parameter_references, *selected_region_component.indicators]
        )
    ):
        raise ValueError("Invalid region control binding")
    if len(selected_region_component.default_size) != 2 or any(
        type(region_axis_dimension) is not int or region_axis_dimension < 1
        for region_axis_dimension in selected_region_component.default_size
    ):
        raise ValueError("Invalid region size")


def resolve_components(node: NodeDefinition) -> tuple[Component, ...]:
    """Resolve ordered descriptors against the original declaration fields.

    Args:
        node: Node declaration whose preview and control descriptors are resolved.
    """
    declared_preview_sources: tuple[Input[Any] | Output, ...] = (*node.inputs, *node.outputs)
    if node.components is None:
        return (Preview(*declared_preview_sources, default=node.outputs[0]),)

    declared_preview_components: set[Preview] = set()
    bound_parameter_declarations: set[Parameter[Any]] = set()
    for resolved_component_descriptor in node.components:
        if isinstance(resolved_component_descriptor, Preview):
            if resolved_component_descriptor in declared_preview_components or any(
                declared_preview_source not in declared_preview_sources
                for declared_preview_source in resolved_component_descriptor.sources
            ):
                raise ValueError("Duplicate preview or unknown preview source")
            declared_preview_components.add(resolved_component_descriptor)
            continue
        if not isinstance(
            resolved_component_descriptor,
            (Slider, NumberField, Toggle, Select, RectSelector, PointsSelector, RegionsSelector),
        ):
            raise ValueError("Unsupported node component")
        bound_parameter_descriptor = resolved_component_descriptor.bind
        if (
            bound_parameter_descriptor not in node.parameters
            or bound_parameter_descriptor in bound_parameter_declarations
        ):
            raise ValueError(
                f"Unknown or duplicate component binding for {bound_parameter_descriptor.id}"
            )
        bound_parameter_declarations.add(bound_parameter_descriptor)
        if (
            isinstance(resolved_component_descriptor, Select)
            and resolved_component_descriptor.labels
            and len(resolved_component_descriptor.labels) != len(bound_parameter_descriptor.options)
        ):
            raise ValueError(f"Option labels must match {bound_parameter_descriptor.id}")
        if isinstance(resolved_component_descriptor, Control) and resolved_component_descriptor.visible_when:
            visibility_selector_parameter, visibility_option_values = resolved_component_descriptor.visible_when
            is_visibility_option_valid = (
                all(type(declared_option_value) is bool for declared_option_value in visibility_option_values)
                if isinstance(visibility_selector_parameter.default, bool)
                else all(
                    declared_option_value in visibility_selector_parameter.options
                    for declared_option_value in visibility_option_values
                )
            )
            if (
                visibility_selector_parameter not in node.parameters
                or visibility_selector_parameter is bound_parameter_descriptor
                or not visibility_option_values
                or not is_visibility_option_valid
            ):
                raise ValueError(f"Invalid visibility condition for {bound_parameter_descriptor.id}")
        if isinstance(
            resolved_component_descriptor,
            (RectSelector, PointsSelector, RegionsSelector),
        ):
            selector_geometry_kind = (
                "rect"
                if isinstance(resolved_component_descriptor, RectSelector)
                else "points"
                if isinstance(resolved_component_descriptor, PointsSelector)
                else "regions"
            )
            if (
                bound_parameter_descriptor.geometry != selector_geometry_kind
                or resolved_component_descriptor.view not in node.components
                or bound_parameter_descriptor.relative_to not in resolved_component_descriptor.view.sources
            ):
                raise ValueError(f"Invalid geometry selector for {bound_parameter_descriptor.id}")
            if isinstance(resolved_component_descriptor, RegionsSelector):
                _validate_region_controls(resolved_component_descriptor, node.components)
            if (
                isinstance(resolved_component_descriptor, RectSelector)
                and (crop_output_port := resolved_component_descriptor.crop_output) is not None
            ):
                if (
                    crop_output_port.kind != "image"
                    or crop_output_port not in node.outputs
                    or crop_output_port not in resolved_component_descriptor.view.sources
                ):
                    raise ValueError(f"Invalid crop output for {bound_parameter_descriptor.id}")
        elif isinstance(resolved_component_descriptor, (Slider, NumberField)):
            if type(bound_parameter_descriptor.default) not in (int, float):
                raise ValueError(f"Expected a numeric parameter for {bound_parameter_descriptor.id}")
        elif isinstance(resolved_component_descriptor, Toggle):
            if type(bound_parameter_descriptor.default) is not bool:
                raise ValueError(f"Expected a Boolean parameter for {bound_parameter_descriptor.id}")
        elif not isinstance(bound_parameter_descriptor.default, str):
            raise ValueError(f"Expected a choice parameter for {bound_parameter_descriptor.id}")
    return node.components
