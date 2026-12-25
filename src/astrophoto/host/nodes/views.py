"""Project SDK bindings and result references into native ComfyUI metadata."""

from typing import Any

from ...nodes import Input, NumberField, Output, Parameter, PointsSelector, Preview, RectSelector, RegionsSelector, Registration, Slider
from ...nodes.declarations.components import Control, Select
from ...services.nodes.execution import PublishedNodeExecutionResult
from ...services.nodes.results import NodeResultStore, PublishedNodeReference
from .identifiers import convert_cache_to_execution_node_identifier

RESOURCE_CONTROL_KINDS: frozenset[str] = frozenset(
    {"matrix-source", "file-source", "folder-source", "member", "members", "image-catalog", "folder-catalog"}
)


def classify_parameter_control(
    declared_node_parameter: Parameter[Any],
    bound_parameter_control: Control | None,
) -> str:
    """Classify one declared parameter into its native host control kind.

    Args:
        declared_node_parameter: Parameter declaration to classify.
        bound_parameter_control: Optional component control bound to the parameter.

    Returns:
        Host control kind consumed by both view projection and widget creation.
    """
    if declared_node_parameter.resource:
        return declared_node_parameter.resource
    if declared_node_parameter.geometry:
        return declared_node_parameter.geometry
    if declared_node_parameter.options:
        return "select"
    if isinstance(declared_node_parameter.default, bool):
        return "toggle"
    if isinstance(bound_parameter_control, Slider) or (
        not isinstance(bound_parameter_control, NumberField)
        and declared_node_parameter.min is not None
        and declared_node_parameter.max is not None
    ):
        return "slider"
    return "number"


def build_view_schema(node_registration_entry: Registration) -> dict[str, Any]:
    """Project one node registration into the frontend view layout.

    Args:
        node_registration_entry: Registered node declaration and bound components.

    Returns:
        Serialized viewer, control, input, and batch layout metadata.
    """
    declared_node_definition = node_registration_entry.node
    registered_input_ports = node_registration_entry.inputs
    registered_output_ports = node_registration_entry.outputs
    registered_component_entries = node_registration_entry.components
    registered_preview_components = [
        registered_component_entry
        for registered_component_entry in registered_component_entries
        if isinstance(registered_component_entry, Preview)
    ]
    control_bindings_by_parameter = {
        registered_component_entry.bind: registered_component_entry
        for registered_component_entry in registered_component_entries
        if not isinstance(registered_component_entry, Preview)
    }

    def build_source_projection(declared_node_port: Input[Any] | Output) -> dict[str, Any]:
        """Project one declared port into a viewer source record.

        Args:
            declared_node_port: Declared input or output port to project.

        Returns:
            Source direction, port name, slot index, and sequence flag.
        """
        if isinstance(declared_node_port, Input):
            declared_port_index = declared_node_definition.inputs.index(declared_node_port)
            port_kind_name = registered_input_ports[declared_port_index].kind
            port_direction_name = "input"
        else:
            declared_port_index = declared_node_definition.outputs.index(declared_node_port)
            port_kind_name = registered_output_ports[declared_port_index].kind
            port_direction_name = "output"
        return {
            "direction": port_direction_name,
            "port": declared_node_port.id,
            "slot": declared_port_index,
            "sequence": port_kind_name in ("sequence", "folder"),
        }

    projected_viewer_specs = [
        {
            "id": str(viewer_ordinal_index),
            "sources": [build_source_projection(declared_viewer_port) for declared_viewer_port in registered_preview_component.sources],
            "default": registered_preview_component.sources.index(registered_preview_component.default),
        }
        for viewer_ordinal_index, registered_preview_component in enumerate(registered_preview_components)
    ]
    for registered_preview_component, projected_viewer_spec in zip(
        registered_preview_components,
        projected_viewer_specs,
        strict=True,
    ):
        if registered_preview_component.linear_display:
            projected_viewer_spec["linearDisplay"] = True
    if declared_node_definition.resource == "select":
        for projected_viewer_spec in projected_viewer_specs:
            projected_viewer_spec["compareInputs"] = False
    projected_control_specs: list[dict[str, Any]] = []
    for declared_node_parameter in declared_node_definition.parameters:
        bound_parameter_control = control_bindings_by_parameter.get(declared_node_parameter)
        parameter_control_kind = classify_parameter_control(declared_node_parameter, bound_parameter_control)
        projected_control_spec: dict[str, Any] = {
            "id": declared_node_parameter.id,
            "kind": parameter_control_kind,
        }
        if isinstance(bound_parameter_control, Control):
            if bound_parameter_control.group:
                projected_control_spec["group"] = {
                    "en": bound_parameter_control.group.en,
                    "zh": bound_parameter_control.group.zh,
                }
            if isinstance(bound_parameter_control, Select):
                resolved_option_labels = bound_parameter_control.labels or declared_node_parameter.option_labels
                if resolved_option_labels:
                    projected_control_spec["optionLabels"] = [
                        {
                            "value": option_value_text,
                            "en": translated_label_record.en,
                            "zh": translated_label_record.zh,
                        }
                        for option_value_text, translated_label_record in zip(
                            declared_node_parameter.options,
                            resolved_option_labels,
                            strict=True,
                        )
                    ]
                if bound_parameter_control.segmented:
                    projected_control_spec["segmented"] = True
            if bound_parameter_control.advanced:
                projected_control_spec["advanced"] = True
            if bound_parameter_control.visible_when:
                visibility_selector_parameter, visibility_option_values = bound_parameter_control.visible_when
                projected_control_spec["visibleWhen"] = {
                    "field": visibility_selector_parameter.id,
                    "values": list(visibility_option_values),
                }
        if declared_node_parameter.resource and declared_node_parameter.relative_to:
            projected_control_spec["relativeTo"] = declared_node_parameter.relative_to.id
        if isinstance(bound_parameter_control, (RectSelector, PointsSelector, RegionsSelector)) and declared_node_parameter.relative_to:
            projected_control_spec.update(
                view=str(registered_preview_components.index(bound_parameter_control.view)),
                relativeTo=declared_node_parameter.relative_to.id,
            )
            if isinstance(bound_parameter_control, RegionsSelector):
                projected_control_spec["regions"] = {
                    "grid": bound_parameter_control.grid.id if bound_parameter_control.grid else None,
                    "defaultSize": list(bound_parameter_control.default_size),
                    "overrides": {
                        override_parameter_id: override_field_definition.id
                        for override_parameter_id, override_field_definition in bound_parameter_control.overrides
                    },
                    "indicators": [indicator_field_definition.id for indicator_field_definition in bound_parameter_control.indicators],
                }
                if bound_parameter_control.auto_filter:
                    projected_control_spec["regions"]["autoFilter"] = bound_parameter_control.auto_filter.id
            if isinstance(bound_parameter_control, RectSelector) and bound_parameter_control.crop_output:
                projected_control_spec["cropOutput"] = bound_parameter_control.crop_output.id
        if declared_node_parameter.summary or declared_node_parameter.tips:
            projected_help_record: dict[str, object] = {}
            if declared_node_parameter.summary:
                projected_help_record["summary"] = {
                    "en": declared_node_parameter.summary.en,
                    "zh": declared_node_parameter.summary.zh,
                }
            if declared_node_parameter.description:
                projected_help_record["description"] = {
                    "en": declared_node_parameter.description.en,
                    "zh": declared_node_parameter.description.zh,
                }
            if declared_node_parameter.tips:
                projected_help_record["tips"] = [
                    {"en": translated_tip_value.en, "zh": translated_tip_value.zh} for translated_tip_value in declared_node_parameter.tips
                ]
            projected_control_spec["help"] = projected_help_record
        projected_control_specs.append(projected_control_spec)
    view_layout_payload: dict[str, Any] = {
        "viewers": projected_viewer_specs,
        "controls": projected_control_specs,
        "inputs": [declared_input_port.id for declared_input_port in registered_input_ports],
    }
    if declared_node_definition.resource:
        view_layout_payload["dynamicInputs"] = [
            declared_input_port.id for declared_input_port in registered_input_ports if declared_input_port.prefix
        ]
        view_layout_payload["importSink"] = declared_node_definition.resource in ("collect_image", "collect_folder")
    if node_registration_entry.batch and declared_node_definition.execution:
        view_layout_payload["batch"] = declared_node_definition.execution.source.id
    return view_layout_payload


def build_execution_receipt(
    node_registration_entry: Registration,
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
    for declared_output_port in node_registration_entry.outputs:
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
            "id": declared_output_port.id,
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
    for declared_input_field in node_registration_entry.inputs:
        supplied_field_value = supplied_parameter_values.get(declared_input_field.id)
        if declared_input_field.prefix and isinstance(supplied_field_value, dict):
            input_slot_values.update(
                {
                    f"{declared_input_field.id}.{dynamic_input_key}": dynamic_input_value
                    for dynamic_input_key, dynamic_input_value in supplied_field_value.items()
                }
            )
        else:
            input_slot_values[declared_input_field.id] = supplied_field_value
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
        "type": node_registration_entry.node.node_id,
        "ports": projected_port_records,
        "parents": projected_parent_links_by_input,
        "parameters": {
            declared_node_parameter.id: supplied_parameter_values.get(
                declared_node_parameter.id,
                declared_node_parameter.default,
            )
            for declared_node_parameter in node_registration_entry.node.parameters
        },
    }
    if primary_result_metadata.measured_region_reports:
        execution_receipt_payload["region_report"] = list(primary_result_metadata.measured_region_reports)
    if primary_result_metadata.sampling_pixel_dimensions is not None:
        execution_receipt_payload["sampling_size"] = primary_result_metadata.sampling_pixel_dimensions
    return execution_receipt_payload
