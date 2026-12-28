"""Compile inline resource and frame operations into host node definitions."""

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
    PointSelectorControl,
    SliderControlComponent,
    ToggleControlComponent,
)
from .declarations.definition import BatchExecutionPolicy, HostNodeDefinition
from .declarations.locales import LocalizedTextValue
from .declarations.parameters import NodeParameterDescriptor, NodeResourceControlKind
from .declarations.ports import NodeInputPort, NodeOutputPort

IMAGE_PATH_TYPE = "image"
SEQUENCE_PATH_TYPE = "folder"
COMFY_IMAGE_TYPE = "native_image"
IMAGE_OR_SEQUENCE_TYPE = "image_or_sequence"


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
    dynamic_port_prefix: str | None = None


@dataclass(frozen=True)
class FramePreviewPolicy:
    """Select the initial display transform."""

    preview_stretch_mode: str = "none"
    is_input_preview_enabled: bool = False


@dataclass(frozen=True)
class FramePointSelectionDefinition:
    """Bind the existing Inspector point editor to a frame input by port identifier."""

    declared_parameter_identifier: str
    input_port_identifier: str
    parameter_display_label: LocalizedTextValue
    parameter_description_text: LocalizedTextValue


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
        control_group_label=declared_parameter_options.get("group"),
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

    @staticmethod
    def create_resource_parameter(
        *,
        resource_control_kind: NodeResourceControlKind,
        **declared_parameter_options: Any,
    ) -> NodeParameterDescriptor[str]:
        """Create a serialized field for a workbench resource editor.

        Args:
            resource_control_kind: Editor for the resource value.
            declared_parameter_options: Stable identifier, text and initial value.
        """
        parameter_display_label = _resolve_inline_text(declared_parameter_options["title"])
        return NodeParameterDescriptor(
            declared_parameter_options["id"],
            parameter_display_label,
            declared_parameter_options.get("default", ""),
            resource_control_kind=resource_control_kind,
            parameter_summary_text=parameter_display_label,
            parameter_description_text=_resolve_inline_text(declared_parameter_options["description"]),
        )

    create_image_source_parameter = partial(create_resource_parameter, resource_control_kind="file-source")
    create_sequence_source_parameter = partial(create_resource_parameter, resource_control_kind="folder-source")


def _bind_operation_parameters(
    frame_operation_callback: Callable[..., Any],
    declared_field_identifiers: set[str],
) -> dict[str, str]:
    """Match serialized field IDs to callback arguments at registration.

    Args:
        frame_operation_callback: Node function with a leading execution context.
        declared_field_identifiers: Input and parameter IDs supplied to the callback.
    """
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
    if (
        len(callback_names_by_identifier) != len(operation_parameter_fields)
        or callback_names_by_identifier.keys() != declared_field_identifiers
    ):
        raise ValueError(f"Parameter IDs do not match {frame_operation_callback.__name__}")
    frame_operation_signature.bind(None, **dict.fromkeys(callback_names_by_identifier.values()))
    return callback_names_by_identifier


def _create_resource_definition(**declared_node_options: Any) -> HostNodeDefinition:
    """Bind resource ports, editors, preview and execution without a frame adapter.

    Args:
        declared_node_options: Resource declaration supplied by a workbench node.
    """
    resource_action_kind = declared_node_options["resource_action"]
    preview_display_policy = declared_node_options["preview"]
    if preview_display_policy.preview_stretch_mode not in ("none", "normal"):
        raise ValueError("Unsupported resource preview mode")
    resource_ports_by_identifier = {
        port_identifier_text: NodeInputPort(
            port_identifier_text,
            port_definition_record.port_media_type,
            _resolve_inline_text(port_definition_record.port_title_text)
            if port_definition_record.port_title_text
            else LocalizedTextValue(port_identifier_text, port_identifier_text),
            dynamic_port_prefix=port_definition_record.dynamic_port_prefix,
            is_port_optional=not port_definition_record.is_port_required,
            port_description_text=_resolve_inline_text(port_definition_record.port_description_text)
            if port_definition_record.port_description_text
            else None,
        )
        for port_identifier_text, port_definition_record in declared_node_options["inputs"].items()
    }
    resource_output_ports = tuple(
        NodeOutputPort(
            port_identifier_text,
            _resolve_inline_text(port_definition_record.port_title_text)
            if port_definition_record.port_title_text
            else LocalizedTextValue(port_identifier_text, port_identifier_text),
            port_definition_record.port_media_type,
            port_description_text=_resolve_inline_text(port_definition_record.port_description_text)
            if port_definition_record.port_description_text
            else None,
        )
        for port_identifier_text, port_definition_record in declared_node_options["outputs"].items()
    )
    resource_parameter_descriptors = declared_node_options["parameters"]
    if any(
        parameter_descriptor_record.resource_control_kind in ("member", "members")
        for parameter_descriptor_record in resource_parameter_descriptors
    ):
        (selection_sequence_port,) = (
            input_port_record
            for input_port_record in resource_ports_by_identifier.values()
            if input_port_record.port_media_kind == SEQUENCE_PATH_TYPE
        )
        resource_parameter_descriptors = tuple(
            replace(resource_parameter_descriptor, relative_input_port=selection_sequence_port)
            if resource_parameter_descriptor.resource_control_kind in ("member", "members")
            else resource_parameter_descriptor
            for resource_parameter_descriptor in resource_parameter_descriptors
        )
    if resource_action_kind in ("file", "folder"):
        expected_port_type = IMAGE_PATH_TYPE if resource_action_kind == "file" else SEQUENCE_PATH_TYPE
        if (
            resource_ports_by_identifier
            or len(resource_output_ports) != 1
            or resource_output_ports[0].port_media_kind != expected_port_type
        ):
            raise ValueError("Source output type does not match its resource action")
        if (
            len(resource_parameter_descriptors) != 1
            or resource_parameter_descriptors[0].resource_control_kind != f"{resource_action_kind}-source"
        ):
            raise ValueError("Source requires one matching library selector")
    resource_operation_callback = declared_node_options["execute"]
    callback_names_by_identifier = _bind_operation_parameters(
        resource_operation_callback,
        set(resource_ports_by_identifier)
        | {parameter_descriptor_record.declared_parameter_identifier for parameter_descriptor_record in resource_parameter_descriptors},
    )

    def run_resource_callback(resource_node_context: Any, supplied_parameter_values: dict[str, Any]) -> Any:
        """Pass only declared ports and parameter values to the node.

        Args:
            resource_node_context: Service operations for this canvas execution.
            supplied_parameter_values: Host fields including internal metadata.
        """
        argument_values_by_name = {
            callback_names_by_identifier[input_port_identifier]: (
                supplied_parameter_values.get(input_port_identifier, {})
                if input_port_record.dynamic_port_prefix
                else supplied_parameter_values[input_port_identifier]
            )
            for input_port_identifier, input_port_record in resource_ports_by_identifier.items()
        }
        for resource_parameter_descriptor in resource_parameter_descriptors:
            resource_parameter_identifier = resource_parameter_descriptor.declared_parameter_identifier
            argument_values_by_name[callback_names_by_identifier[resource_parameter_identifier]] = (
                resource_parameter_descriptor.resolve_frame_value(
                    supplied_parameter_values.get(resource_parameter_identifier, resource_parameter_descriptor.default_parameter_value)
                )
            )
        return resource_operation_callback(resource_node_context, **argument_values_by_name)

    preview_input_ports = tuple(resource_ports_by_identifier.values()) if preview_display_policy.is_input_preview_enabled else ()
    if not preview_input_ports and not resource_output_ports:
        raise ValueError("A resource without outputs must preview its input")
    return HostNodeDefinition(
        declared_node_options["id"],
        _resolve_inline_text(declared_node_options["title"]),
        resource_output_ports,
        None,
        _resolve_inline_text(declared_node_options["description"]),
        category_label_text=_resolve_inline_text(declared_node_options["category"]),
        declared_input_ports=tuple(resource_ports_by_identifier.values()),
        declared_parameter_descriptors=resource_parameter_descriptors,
        declared_component_descriptors=(
            NodePreviewComponent(
                *preview_input_ports,
                *resource_output_ports,
                default_preview_port=resource_output_ports[0] if resource_output_ports else preview_input_ports[0],
                is_linear_display_enabled=preview_display_policy.preview_stretch_mode == "none",
            ),
        ),
        node_search_aliases=tuple(declared_node_options.get("search_aliases", ())),
        is_terminal_node=declared_node_options.get("is_terminal_node", False),
        resource_action_kind=resource_action_kind,
        resource_execution_callback=run_resource_callback,
    )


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
    if "resource_action" in declared_node_options:
        if batch_execution_policy is not None:
            raise ValueError("Resource nodes do not support automatic batch execution")
        return _create_resource_definition(**declared_node_options)
    source_ports_by_identifier = {}
    for source_port_identifier, source_port_declaration in declared_node_options["inputs"].items():
        if isinstance(source_port_declaration, str):
            source_port_declaration = FrameInputDefinition(source_port_declaration)
        if source_port_declaration.port_media_type not in (IMAGE_PATH_TYPE, SEQUENCE_PATH_TYPE):
            raise ValueError("Frame execution requires image paths")
        source_ports_by_identifier[source_port_identifier] = NodeInputPort(
            source_port_identifier,
            "sequence" if source_port_declaration.port_media_type == SEQUENCE_PATH_TYPE else "image",
            _resolve_inline_text(source_port_declaration.port_title_text)
            if source_port_declaration.port_title_text
            else LocalizedTextValue(source_port_identifier, source_port_identifier),
            is_port_optional=not source_port_declaration.is_port_required,
            port_description_text=_resolve_inline_text(source_port_declaration.port_description_text)
            if source_port_declaration.port_description_text
            else None,
        )
    sequence_input_count = sum(declared_input_port.port_media_kind == "sequence" for declared_input_port in source_ports_by_identifier.values())
    if sequence_input_count > 1 or (sequence_input_count and batch_execution_policy):
        raise ValueError("A whole-sequence operation requires one sequence and no batch expansion")
    target_image_ports = []
    for target_port_identifier, target_port_declaration in declared_node_options["outputs"].items():
        if isinstance(target_port_declaration, str):
            target_port_declaration = FrameOutputDefinition(target_port_declaration)
        if target_port_declaration.port_media_type not in (IMAGE_PATH_TYPE, SEQUENCE_PATH_TYPE):
            raise ValueError("Expected an image or sequence result")
        is_sequence_result = target_port_declaration.port_media_type == SEQUENCE_PATH_TYPE
        if is_sequence_result and not sequence_input_count:
            raise ValueError("Sequence output requires a sequence input")
        target_image_ports.append(NodeOutputPort(
            target_port_identifier,
            _resolve_inline_text(target_port_declaration.port_title_text)
            if target_port_declaration.port_title_text
            else LocalizedTextValue(target_port_identifier, target_port_identifier),
            port_media_kind="sequence" if is_sequence_result else "image",
            declared_display_range=(0.0, 1.0),
            port_description_text=_resolve_inline_text(target_port_declaration.port_description_text)
            if target_port_declaration.port_description_text
            else None,
        ))
    if not target_image_ports or not source_ports_by_identifier:
        raise ValueError("Frame execution requires input and output paths")
    if batch_execution_policy:
        if batch_execution_policy.batch_source_input not in source_ports_by_identifier:
            raise ValueError("Unknown batch source")
        batch_execution_policy = replace(
            batch_execution_policy, batch_source_input=source_ports_by_identifier[batch_execution_policy.batch_source_input]
        )
    frame_preview_component = NodePreviewComponent(
        *source_ports_by_identifier.values(),
        *target_image_ports,
        default_preview_port=target_image_ports[0],
        is_linear_display_enabled=declared_node_options["preview"].preview_stretch_mode == "none",
    )
    parameter_control_components = tuple(
        PointSelectorControl(
            frame_preview_component,
            NodeParameterDescriptor.create_points_parameter(
                declared_control_component.declared_parameter_identifier,
                relative_input_port=source_ports_by_identifier[declared_control_component.input_port_identifier],
                parameter_display_label=declared_control_component.parameter_display_label,
                parameter_description_text=declared_control_component.parameter_description_text,
            ),
        ) if isinstance(declared_control_component, FramePointSelectionDefinition) else declared_control_component
        for declared_control_component in declared_node_options["parameters"]
    )
    declared_parameter_descriptors = tuple(
        declared_control_component.bound_parameter_descriptor for declared_control_component in parameter_control_components
    )
    frame_operation_callback: Callable[..., None] = declared_node_options["execute"]
    callback_names_by_identifier = _bind_operation_parameters(
        frame_operation_callback,
        {declared_node_parameter.declared_parameter_identifier for declared_node_parameter in declared_parameter_descriptors},
    )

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
                ]: (
                    node_execution_context[declared_node_parameter]
                    if declared_node_parameter.geometry_selection_kind == "points"
                    else declared_node_parameter.resolve_frame_value(node_execution_context[declared_node_parameter])
                )
                for declared_node_parameter in declared_parameter_descriptors
            },
        )

    return HostNodeDefinition(
        declared_node_options["id"],
        _resolve_inline_text(declared_node_options["title"]),
        tuple(target_image_ports),
        run_frame_operation,
        display_description_text=_resolve_inline_text(declared_node_options["description"]),
        declared_input_ports=tuple(source_ports_by_identifier.values()),
        declared_parameter_descriptors=declared_parameter_descriptors,
        category_label_text=_resolve_inline_text(declared_node_options["category"]),
        batch_execution_policy=batch_execution_policy,
        is_frame_adapter_enabled=True,
        trial_execution_policy=declared_node_options.get("trial_policy", "full_frame"),
        trial_margin_pixels=declared_node_options.get("trial_margin_pixels", 0),
        node_search_aliases=tuple(declared_node_options.get("search_aliases", ())),
        declared_component_descriptors=(frame_preview_component, *parameter_control_components),
    )
