"""Compile inline single-frame operations into host node definitions."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from inspect import signature
from typing import Any, get_args

from .context import NodeExecutionContext
from .declarations.components import (
    ChoiceSelectControl,
    NodeControlComponent,
    NodePreviewComponent,
    NumberFieldControlComponent,
    SliderControlComponent,
    ToggleControlComponent,
)
from .declarations.definition import BatchExecutionPolicy, HostNodeDefinition
from .declarations.locales import LocalizedTextValue
from .declarations.parameters import NodeParameterDescriptor
from .declarations.ports import NodeInputPort, NodeOutputPort

IMAGE_PATH_TYPE = "image"


def _resolve_inline_text(inline_text_values: dict[str, str]) -> LocalizedTextValue:
    """Resolve both host languages.

    Args:
        inline_text_values: Inline translations.
    """
    return LocalizedTextValue(inline_text_values["en"], inline_text_values["zh"])


@dataclass(frozen=True)
class FrameOutputDefinition:
    """Describe a named frame output."""

    port_media_type: str
    port_title_text: dict[str, str] | None = None
    port_description_text: dict[str, str] | None = None


@dataclass(frozen=True)
class FrameInputDefinition(FrameOutputDefinition):
    """Describe a path consumed by a frame operation."""

    is_port_required: bool = True


@dataclass(frozen=True)
class FramePreviewPolicy:
    """Select the initial display transform."""

    preview_stretch_mode: str = "none"


def _create_parameter_control(parameter_value_type: type, **declared_parameter_options: Any) -> NodeControlComponent:
    """Bind a typed parameter to its editor control.

    Args:
        parameter_value_type: Expected runtime type.
        declared_parameter_options: Constraints and localized help.
    """
    declared_parameter_identifier = declared_parameter_options["id"]
    default_parameter_value = declared_parameter_options["default"]
    if parameter_value_type is float and type(default_parameter_value) is int:
        default_parameter_value = float(default_parameter_value)
    if type(default_parameter_value) is not parameter_value_type:
        raise ValueError(declared_parameter_identifier)
    parameter_description_values = declared_parameter_options.get("description")
    parameter_summary_values = declared_parameter_options.get("summary")
    if parameter_description_values and not parameter_summary_values:
        parameter_summary_values = {
            "en": parameter_description_values["en"].split(". ", 1)[0].rstrip(".") + ".",
            "zh": parameter_description_values["zh"].split("。", 1)[0] + "。",
        }
    inline_node_parameter = NodeParameterDescriptor(
        declared_parameter_identifier,
        _resolve_inline_text(declared_parameter_options["title"]),
        default_parameter_value,
        minimum_allowed_value=declared_parameter_options.get("min"),
        maximum_allowed_value=declared_parameter_options.get("max"),
        parameter_step_increment=declared_parameter_options.get("step", {int: 1, float: 0.01}.get(parameter_value_type)),
        choice_option_values=tuple(declared_parameter_options.get("options", ())),
        parameter_description_text=_resolve_inline_text(parameter_description_values) if parameter_description_values else None,
        parameter_summary_text=_resolve_inline_text(parameter_summary_values) if parameter_summary_values else None,
    )
    if parameter_value_type is bool:
        supported_control_types = {"toggle": ToggleControlComponent}
    elif parameter_value_type is str:
        supported_control_types = {"select": ChoiceSelectControl, "segmented": ChoiceSelectControl}
    else:
        supported_control_types = {}
        if inline_node_parameter.minimum_allowed_value is not None and inline_node_parameter.maximum_allowed_value is not None:
            supported_control_types["slider"] = SliderControlComponent
        supported_control_types["number"] = NumberFieldControlComponent
    selected_control_kind = declared_parameter_options.get("ui", next(iter(supported_control_types)))
    if selected_control_kind not in supported_control_types:
        raise ValueError(f"{declared_parameter_identifier}: invalid {selected_control_kind} control (slider requires min and max)")
    control_visibility_condition = declared_parameter_options.get("visible_when")
    if control_visibility_condition:
        visibility_selector_component, expected_selector_values = control_visibility_condition
        control_visibility_condition = (visibility_selector_component.bound_parameter_descriptor, tuple(expected_selector_values))
    return supported_control_types[selected_control_kind](
        inline_node_parameter,
        is_advanced_control=declared_parameter_options.get("advanced", False),
        control_visibility_condition=control_visibility_condition,
        **({"is_segmented_selection": True} if selected_control_kind == "segmented" else {}),
    )


class NodeParameterFactory:
    """Construct typed controls from inline node metadata."""

    create_float_parameter = staticmethod(partial(_create_parameter_control, float))
    create_integer_parameter = staticmethod(partial(_create_parameter_control, int))
    create_boolean_parameter = staticmethod(partial(_create_parameter_control, bool))
    create_choice_parameter = staticmethod(partial(_create_parameter_control, str))


def create_frame_definition(
    *,
    batch_execution_policy: BatchExecutionPolicy | None = None,
    **declared_node_options: Any,
) -> HostNodeDefinition:
    """Resolve image paths, UI and callback bindings once during registration.

    Args:
        batch_execution_policy: Optional sequence expansion.
        declared_node_options: Inline node metadata, frame ports, controls and execution callback.
    """
    source_ports_by_identifier = {}
    for source_port_identifier, source_port_declaration in declared_node_options["inputs"].items():
        if isinstance(source_port_declaration, str):
            source_port_declaration = FrameInputDefinition(source_port_declaration)
        if source_port_declaration.port_media_type != IMAGE_PATH_TYPE:
            raise ValueError("Frame execution requires image paths")
        source_ports_by_identifier[source_port_identifier] = NodeInputPort(
            source_port_identifier,
            "image",
            _resolve_inline_text(source_port_declaration.port_title_text)
            if source_port_declaration.port_title_text
            else LocalizedTextValue(source_port_identifier, source_port_identifier),
            is_port_optional=not source_port_declaration.is_port_required,
            port_description_text=_resolve_inline_text(source_port_declaration.port_description_text)
            if source_port_declaration.port_description_text else None,
        )
    ((target_port_identifier, target_port_declaration),) = declared_node_options["outputs"].items()
    if isinstance(target_port_declaration, str):
        target_port_declaration = FrameOutputDefinition(target_port_declaration)
    if target_port_declaration.port_media_type != IMAGE_PATH_TYPE or not source_ports_by_identifier:
        raise ValueError("Frame execution requires input and output image paths")
    target_image_port = NodeOutputPort(
        target_port_identifier,
        _resolve_inline_text(target_port_declaration.port_title_text)
        if target_port_declaration.port_title_text
        else LocalizedTextValue(target_port_identifier, target_port_identifier),
        declared_display_range=(0.0, 1.0),
        port_description_text=_resolve_inline_text(target_port_declaration.port_description_text)
        if target_port_declaration.port_description_text
        else None,
    )
    if batch_execution_policy:
        if batch_execution_policy.batch_source_input not in source_ports_by_identifier:
            raise ValueError("Unknown batch source")
        batch_execution_policy = replace(batch_execution_policy, batch_source_input=source_ports_by_identifier[batch_execution_policy.batch_source_input])
    parameter_control_components = declared_node_options["parameters"]
    declared_parameter_descriptors = tuple(
        declared_control_component.bound_parameter_descriptor for declared_control_component in parameter_control_components
    )
    frame_operation_callback: Callable[..., None] = declared_node_options["execute"]
    frame_operation_signature = signature(frame_operation_callback, eval_str=True)
    _, *operation_parameter_fields = frame_operation_signature.parameters.values()
    callback_names_by_identifier = {
        (
            get_args(operation_parameter_field.annotation)[1]
            if getattr(operation_parameter_field.annotation, "__metadata__", None)
            else operation_parameter_field.name
        ): operation_parameter_field.name
        for operation_parameter_field in operation_parameter_fields
    }
    if len(callback_names_by_identifier) != len(operation_parameter_fields) or callback_names_by_identifier.keys() != {
        declared_node_parameter.declared_parameter_identifier for declared_node_parameter in declared_parameter_descriptors
    }:
        raise ValueError(f"Parameter IDs do not match {frame_operation_callback.__name__}")
    frame_operation_signature.bind(None, **dict.fromkeys(callback_names_by_identifier.values()))

    def run_frame_operation(node_execution_context: NodeExecutionContext) -> None:
        """Inject the adapter and resolved widget values.

        Args:
            node_execution_context: Current frame bindings.
        """
        frame_operation_callback(
            node_execution_context.software_environment_context,
            **{
                callback_names_by_identifier[
                    declared_node_parameter.declared_parameter_identifier
                ]: declared_node_parameter.resolve_frame_value(node_execution_context[declared_node_parameter])
                for declared_node_parameter in declared_parameter_descriptors
            },
        )

    return HostNodeDefinition(
        declared_node_options["id"],
        _resolve_inline_text(declared_node_options["title"]),
        (target_image_port,),
        run_frame_operation,
        display_description_text=_resolve_inline_text(declared_node_options["description"]),
        declared_input_ports=tuple(source_ports_by_identifier.values()),
        declared_parameter_descriptors=declared_parameter_descriptors,
        category_label_text=_resolve_inline_text(declared_node_options["category"]),
        batch_execution_policy=batch_execution_policy,
        is_frame_adapter_enabled=True,
        node_search_aliases=tuple(declared_node_options.get("search_aliases", ())),
        declared_component_descriptors=(
            NodePreviewComponent(
                *source_ports_by_identifier.values(),
                target_image_port,
                default_preview_port=target_image_port,
                is_linear_display_enabled=declared_node_options["preview"].preview_stretch_mode == "none",
            ),
            *parameter_control_components,
        ),
    )
