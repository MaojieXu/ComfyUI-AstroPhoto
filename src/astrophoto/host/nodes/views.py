"""Project SDK bindings and result references into native ComfyUI metadata."""

from typing import Any

from ...nodes import (
    ChoiceSelectControl,
    NodeControlComponent,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    NodeRegistrationRecord,
    NumberFieldControlComponent,
    PointSelectorControl,
    RectangleSelectorControl,
    RegionGroupSelectorControl,
    SliderControlComponent,
)
from ...services.nodes.execution import PublishedNodeExecutionResult
from ...services.nodes.results import NodeResultStore, PublishedNodeReference
from .identifiers import convert_cache_to_execution_node_identifier

RESOURCE_CONTROL_KINDS: frozenset[str] = frozenset(
    {"matrix-source", "file-source", "folder-source", "member", "members", "image-catalog", "folder-catalog"}
)


def classify_parameter_control(
    declared_node_parameter: NodeParameterDescriptor[Any],
    bound_parameter_control: NodeControlComponent | None,
) -> str:
    """Classify one declared parameter into its native host control kind.

    Args:
        declared_node_parameter: Parameter declaration to classify.
        bound_parameter_control: Optional component control bound to the parameter.

    Returns:
        Host control kind consumed by both view projection and widget creation.
    """
    if declared_node_parameter.resource_control_kind:
        return declared_node_parameter.resource_control_kind
    if declared_node_parameter.geometry_selection_kind:
        return declared_node_parameter.geometry_selection_kind
    if declared_node_parameter.choice_option_values:
        return "select"
    if isinstance(declared_node_parameter.default_parameter_value, bool):
        return "toggle"
    if isinstance(bound_parameter_control, SliderControlComponent) or (
        not isinstance(bound_parameter_control, NumberFieldControlComponent)
        and declared_node_parameter.minimum_allowed_value is not None
        and declared_node_parameter.maximum_allowed_value is not None
    ):
        return "slider"
    return "number"


def _build_frame_catalog(node_registration_entry: NodeRegistrationRecord) -> dict[str, Any]:
    """Expose only public frame ports and parameter constraints to canvas tools.

    Args:
        node_registration_entry: Expanded single or batch definition.
    """
    declared_node_definition = node_registration_entry.declared_node_definition
    frame_catalog_record = {}
    for language_code_value, language_text_attribute in (("en", "english_text_value"), ("zh", "chinese_text_value")):
        localized_catalog_entry = {
            "title": getattr(declared_node_definition.display_title_text, language_text_attribute),
            "description": getattr(declared_node_definition.display_description_text, language_text_attribute),
            "parameters": {},
        }
        for port_direction_name, registered_node_ports in (
            ("inputs", node_registration_entry.registered_input_ports),
            ("outputs", node_registration_entry.registered_output_ports),
        ):
            localized_catalog_entry[port_direction_name] = {
                declared_node_port.node_port_identifier: {
                    "slot": declared_port_index,
                    "type": (
                        "IMAGE_PATH,FOLDER_PATH" if declared_node_port.port_media_kind == "image_or_sequence" else
                        "IMAGE" if declared_node_port.port_media_kind == "native_image" else
                        "IMAGE_PATH" if declared_node_port.port_media_kind == "image" else "FOLDER_PATH"
                    ),
                    "title": getattr(declared_node_port.port_display_label, language_text_attribute),
                    "description": getattr(declared_node_port.port_description_text, language_text_attribute, ""),
                    **(
                        {"required": False, "dynamic": True, "prefix": declared_node_port.dynamic_port_prefix}
                        if isinstance(declared_node_port, NodeInputPort) and declared_node_port.dynamic_port_prefix
                        else {"required": not declared_node_port.is_port_optional} if isinstance(declared_node_port, NodeInputPort) else {}
                    ),
                }
                for declared_port_index, declared_node_port in enumerate(registered_node_ports)
            }
        for declared_node_parameter in declared_node_definition.declared_parameter_descriptors:
            parameter_catalog_fields = {
                "type": declared_node_parameter.geometry_selection_kind or {
                    bool: "boolean",
                    int: "int",
                    float: "float",
                    str: "choice" if declared_node_parameter.choice_option_values else "string",
                }[type(declared_node_parameter.default_parameter_value)],
                "title": getattr(declared_node_parameter.parameter_display_label, language_text_attribute),
                "description": getattr(declared_node_parameter.parameter_description_text, language_text_attribute, ""),
                "default": declared_node_parameter.default_parameter_value,
                "min": declared_node_parameter.minimum_allowed_value,
                "max": declared_node_parameter.maximum_allowed_value,
                "step": declared_node_parameter.parameter_step_increment,
                "options": declared_node_parameter.choice_option_values or None,
            }
            localized_catalog_entry["parameters"][declared_node_parameter.declared_parameter_identifier] = {
                parameter_field_name: parameter_field_value for parameter_field_name, parameter_field_value in parameter_catalog_fields.items()
                if parameter_field_value is not None
            }
        localized_catalog_entry["trial_policy"] = (
            declared_node_definition.trial_execution_policy
            if declared_node_definition.is_frame_adapter_enabled and declared_node_definition.declared_parameter_descriptors
            and len(declared_node_definition.declared_output_ports) == 1
            and all(declared_input_port.port_media_kind == "image" for declared_input_port in declared_node_definition.declared_input_ports)
            and all(type(frame_parameter_descriptor.default_parameter_value) in (float, int, bool)
                    for frame_parameter_descriptor in declared_node_definition.declared_parameter_descriptors)
            else "disabled"
        )
        frame_catalog_record[language_code_value] = localized_catalog_entry
    return {"aliases": declared_node_definition.node_search_aliases, **frame_catalog_record}


def build_view_schema(node_registration_entry: NodeRegistrationRecord) -> dict[str, Any]:
    """Project one node registration into the frontend view layout.

    Args:
        node_registration_entry: Registered node declaration and bound components.

    Returns:
        Serialized viewer, control, input, and batch layout metadata.
    """
    declared_node_definition = node_registration_entry.declared_node_definition
    registered_input_ports = node_registration_entry.registered_input_ports
    registered_output_ports = node_registration_entry.registered_output_ports
    registered_component_entries = node_registration_entry.resolved_component_descriptors
    registered_preview_components = [
        registered_component_entry
        for registered_component_entry in registered_component_entries
        if isinstance(registered_component_entry, NodePreviewComponent)
    ]
    control_bindings_by_parameter = {
        registered_component_entry.bound_parameter_descriptor: registered_component_entry
        for registered_component_entry in registered_component_entries
        if not isinstance(registered_component_entry, NodePreviewComponent)
    }

    def build_source_projection(declared_node_port: NodeInputPort[Any] | NodeOutputPort) -> dict[str, Any]:
        """Project one declared port into a viewer source record.

        Args:
            declared_node_port: Declared input or output port to project.

        Returns:
            Source direction, port name, slot index, and sequence flag.
        """
        if isinstance(declared_node_port, NodeInputPort):
            declared_port_index = declared_node_definition.declared_input_ports.index(declared_node_port)
            port_kind_name = registered_input_ports[declared_port_index].port_media_kind
            port_direction_name = "input"
        else:
            declared_port_index = declared_node_definition.declared_output_ports.index(declared_node_port)
            port_kind_name = registered_output_ports[declared_port_index].port_media_kind
            port_direction_name = "output"
        return {
            "direction": port_direction_name,
            "port": declared_node_port.node_port_identifier,
            "slot": declared_port_index,
            "sequence": port_kind_name in ("sequence", "folder"),
        }

    projected_viewer_specs: list[dict[str, Any]] = []
    for viewer_ordinal_index, registered_preview_component in enumerate(registered_preview_components):
        projected_viewer_spec: dict[str, Any] = {
            "id": str(viewer_ordinal_index),
            "sources": [
                build_source_projection(declared_viewer_port) for declared_viewer_port in registered_preview_component.preview_source_ports
            ],
            "default": registered_preview_component.preview_source_ports.index(registered_preview_component.default_preview_port),
        }
        if registered_preview_component.is_linear_display_enabled:
            projected_viewer_spec["linearDisplay"] = True
        if declared_node_definition.resource_action_kind == "select":
            projected_viewer_spec["compareInputs"] = False
        projected_viewer_specs.append(projected_viewer_spec)
    projected_control_specs: list[dict[str, Any]] = []
    for declared_node_parameter in declared_node_definition.declared_parameter_descriptors:
        bound_parameter_control = control_bindings_by_parameter.get(declared_node_parameter)
        parameter_control_kind = classify_parameter_control(declared_node_parameter, bound_parameter_control)
        projected_control_spec: dict[str, Any] = {
            "id": declared_node_parameter.declared_parameter_identifier,
            "kind": parameter_control_kind,
        }
        if isinstance(bound_parameter_control, NodeControlComponent):
            if bound_parameter_control.control_group_label:
                projected_control_spec["group"] = {
                    "en": bound_parameter_control.control_group_label.english_text_value,
                    "zh": bound_parameter_control.control_group_label.chinese_text_value,
                }
            if isinstance(bound_parameter_control, ChoiceSelectControl):
                resolved_option_labels = bound_parameter_control.option_display_labels or declared_node_parameter.option_display_labels
                if resolved_option_labels:
                    projected_control_spec["optionLabels"] = [
                        {
                            "value": option_value_text,
                            "en": translated_label_record.english_text_value,
                            "zh": translated_label_record.chinese_text_value,
                        }
                        for option_value_text, translated_label_record in zip(
                            declared_node_parameter.choice_option_values,
                            resolved_option_labels,
                            strict=True,
                        )
                    ]
                if bound_parameter_control.is_segmented_selection:
                    projected_control_spec["segmented"] = True
            if bound_parameter_control.is_advanced_control:
                projected_control_spec["advanced"] = True
            if bound_parameter_control.control_visibility_condition:
                visibility_selector_parameter, visibility_option_values = bound_parameter_control.control_visibility_condition
                projected_control_spec["visibleWhen"] = {
                    "field": visibility_selector_parameter.declared_parameter_identifier,
                    "values": list(visibility_option_values),
                }
        if declared_node_parameter.resource_control_kind and declared_node_parameter.relative_input_port:
            projected_control_spec["relativeTo"] = declared_node_parameter.relative_input_port.node_port_identifier
        if (
            isinstance(
                bound_parameter_control,
                (RectangleSelectorControl, PointSelectorControl, RegionGroupSelectorControl),
            )
            and declared_node_parameter.relative_input_port
        ):
            projected_control_spec.update(
                view=str(registered_preview_components.index(bound_parameter_control.target_preview_component)),
                relativeTo=declared_node_parameter.relative_input_port.node_port_identifier,
            )
            if isinstance(bound_parameter_control, RegionGroupSelectorControl):
                projected_control_spec["regions"] = {
                    "grid": (
                        bound_parameter_control.grid_parameter_descriptor.declared_parameter_identifier
                        if bound_parameter_control.grid_parameter_descriptor
                        else None
                    ),
                    "defaultSize": list(bound_parameter_control.default_region_size),
                    "overrides": {
                        override_parameter_id: override_field_definition.declared_parameter_identifier
                        for override_parameter_id, override_field_definition in bound_parameter_control.parameter_override_records
                    },
                    "indicators": [
                        indicator_field_definition.declared_parameter_identifier
                        for indicator_field_definition in bound_parameter_control.indicator_parameter_descriptors
                    ],
                }
                if bound_parameter_control.automatic_filter_parameter:
                    projected_control_spec["regions"]["autoFilter"] = (
                        bound_parameter_control.automatic_filter_parameter.declared_parameter_identifier
                    )
            if isinstance(bound_parameter_control, RectangleSelectorControl) and bound_parameter_control.crop_output_port:
                projected_control_spec["cropOutput"] = bound_parameter_control.crop_output_port.node_port_identifier
        if declared_node_parameter.parameter_summary_text or declared_node_parameter.parameter_tip_texts:
            projected_help_record: dict[str, object] = {}
            if declared_node_parameter.parameter_summary_text:
                projected_help_record["summary"] = {
                    "en": declared_node_parameter.parameter_summary_text.english_text_value,
                    "zh": declared_node_parameter.parameter_summary_text.chinese_text_value,
                }
            if declared_node_parameter.parameter_description_text:
                projected_help_record["description"] = {
                    "en": declared_node_parameter.parameter_description_text.english_text_value,
                    "zh": declared_node_parameter.parameter_description_text.chinese_text_value,
                }
            if declared_node_parameter.parameter_tip_texts:
                projected_help_record["tips"] = [
                    {
                        "en": translated_tip_value.english_text_value,
                        "zh": translated_tip_value.chinese_text_value,
                    }
                    for translated_tip_value in declared_node_parameter.parameter_tip_texts
                ]
            projected_control_spec["help"] = projected_help_record
        projected_control_specs.append(projected_control_spec)
    view_layout_payload: dict[str, Any] = {
        "viewers": projected_viewer_specs,
        "controls": projected_control_specs,
        "inputs": [declared_input_port.node_port_identifier for declared_input_port in registered_input_ports],
    }
    if declared_node_definition.is_frame_adapter_enabled or declared_node_definition.resource_action_kind not in (None, "matrix"):
        view_layout_payload["frameCatalog"] = _build_frame_catalog(node_registration_entry)
    if declared_node_definition.resource_action_kind:
        view_layout_payload["dynamicInputs"] = [
            declared_input_port.node_port_identifier
            for declared_input_port in registered_input_ports
            if declared_input_port.dynamic_port_prefix
        ]
        view_layout_payload["importSink"] = declared_node_definition.resource_action_kind == "collect"
    if node_registration_entry.is_batch_variant and declared_node_definition.batch_execution_policy:
        view_layout_payload["batch"] = declared_node_definition.batch_execution_policy.batch_source_input.node_port_identifier
    return view_layout_payload


def resolve_node_parameter_values(
    node_registration_entry: NodeRegistrationRecord,
    supplied_parameter_values: dict[str, Any],
) -> dict[str, Any]:
    """Select declared parameters in registration order, defaulting only absent keys.

    Args:
        node_registration_entry: Registration declaring the available parameters.
        supplied_parameter_values: Host arguments including inputs and internal controls.
    """
    return {
        declared_node_parameter.declared_parameter_identifier: supplied_parameter_values.get(
            declared_node_parameter.declared_parameter_identifier,
            declared_node_parameter.default_parameter_value,
        )
        for declared_node_parameter in node_registration_entry.declared_node_definition.declared_parameter_descriptors
    }


def build_execution_receipt(
    node_registration_entry: NodeRegistrationRecord,
    result_node_store: NodeResultStore,
    published_execution_result: PublishedNodeExecutionResult,
    supplied_parameter_values: dict[str, Any],
    *,
    execution_node_identifier: str | None = None,
) -> dict[str, Any]:
    """Build one compact UI receipt for a published node execution.

    Args:
        node_registration_entry: Registered node declaration and ports.
        result_node_store: Store owning published result metadata.
        published_execution_result: Publication returned by the execution service.
        supplied_parameter_values: Parameter and input values supplied by the host.
        execution_node_identifier: ComfyUI execution node identifier for the receipt.

    Returns:
        Serialized receipt payload with execution node identity for the UI.
    """
    primary_result_reference = published_execution_result.execution_result_references[0]
    primary_result_metadata = result_node_store.read_result_metadata(primary_result_reference)
    resolved_execution_node_identifier = (
        execution_node_identifier
        if execution_node_identifier is not None
        else convert_cache_to_execution_node_identifier(primary_result_reference.canvas_node_identifier)
    )
    projected_port_records = []
    for declared_output_port in node_registration_entry.registered_output_ports:
        resolved_port_value = published_execution_result.resolve_output_port(declared_output_port)
        is_sequence_output = isinstance(resolved_port_value, tuple)
        first_port_reference = resolved_port_value[0] if is_sequence_output else resolved_port_value
        first_port_metadata = (
            primary_result_metadata
            if first_port_reference == primary_result_reference
            else result_node_store.read_result_metadata(first_port_reference)
        )
        reported_member_count = first_port_metadata.member_frame_count if is_sequence_output else 1
        projected_port_slot: dict[str, Any] = {
            "id": declared_output_port.node_port_identifier,
            "count": reported_member_count,
            "sequence": is_sequence_output,
        }
        if (first_port_metadata.display_file_name or "").lower().endswith(".ser"):
            projected_port_slot["previewable"] = False
        if is_sequence_output and len(resolved_port_value) < reported_member_count:
            projected_port_slot["frame"] = int(first_port_reference.output_port_identifier.rsplit(".", 1)[1])
        projected_port_records.append(projected_port_slot)
    projected_parent_links_by_input: dict[str, list[object]] = {}
    input_slot_values: dict[str, Any] = {}
    for declared_input_field in node_registration_entry.registered_input_ports:
        supplied_field_value = supplied_parameter_values.get(declared_input_field.node_port_identifier)
        if declared_input_field.dynamic_port_prefix and isinstance(supplied_field_value, dict):
            input_slot_values.update(
                {
                    f"{declared_input_field.node_port_identifier}.{dynamic_input_key}": dynamic_input_value
                    for dynamic_input_key, dynamic_input_value in supplied_field_value.items()
                }
            )
        else:
            input_slot_values[declared_input_field.node_port_identifier] = supplied_field_value
    for input_field_identifier, slot_field_value in input_slot_values.items():
        first_slot_member = slot_field_value[0] if isinstance(slot_field_value, tuple) else slot_field_value
        if isinstance(first_slot_member, PublishedNodeReference):
            projected_parent_links_by_input[input_field_identifier] = [
                convert_cache_to_execution_node_identifier(first_slot_member.canvas_node_identifier),
                first_slot_member.result_publication_generation,
                first_slot_member.output_port_identifier.split(".")[0],
            ]
    execution_receipt_payload: dict[str, Any] = {
        "canvas_id": primary_result_reference.target_canvas_identifier,
        "node_id": resolved_execution_node_identifier,
        "generation": primary_result_reference.result_publication_generation,
        "kind": published_execution_result.result_publication_kind,
        "trial": supplied_parameter_values.get("astrophoto_preview", False),
        "type": node_registration_entry.declared_node_definition.node_type_identifier,
        "ports": projected_port_records,
        "parents": projected_parent_links_by_input,
        "parameters": resolve_node_parameter_values(node_registration_entry, supplied_parameter_values),
    }
    if primary_result_metadata.measured_region_reports:
        execution_receipt_payload["region_report"] = list(primary_result_metadata.measured_region_reports)
    if primary_result_metadata.sampling_pixel_dimensions is not None:
        execution_receipt_payload["sampling_size"] = primary_result_metadata.sampling_pixel_dimensions
    return execution_receipt_payload
