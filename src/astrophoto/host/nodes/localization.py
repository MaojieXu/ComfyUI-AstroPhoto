"""Project public node declarations into ComfyUI translation resources."""

import json
from pathlib import Path

from ...nodes import NodeInputPort, NodeRegistrationRecord, SoftwareBundleDefinition, register_software_bundles


def build_node_locale_entry(node_registration_entry: NodeRegistrationRecord) -> dict[str, object]:
    """Build one Chinese ComfyUI translation entry from a registered node.

    Args:
        node_registration_entry: Registered node declaration and component bindings.

    Returns:
        ComfyUI node definition fields for display name, description and fields.
    """
    declared_node_definition = node_registration_entry.declared_node_definition
    declared_node_fields = (
        *declared_node_definition.declared_input_ports,
        *declared_node_definition.declared_parameter_descriptors,
    )
    projected_input_fields: dict[str, object] = {}
    for declared_node_field in declared_node_fields:
        declared_field_label = (
            declared_node_field.port_display_label
            if isinstance(declared_node_field, NodeInputPort)
            else declared_node_field.parameter_display_label
        )
        projected_field_record: dict[str, object] = {"name": declared_field_label.chinese_text_value}
        projected_tooltip_text = getattr(declared_node_field, "parameter_summary_text", None) or getattr(
            declared_node_field,
            "parameter_description_text",
            None,
        )
        if isinstance(declared_node_field, NodeInputPort):
            projected_tooltip_text = declared_node_field.port_description_text
        if projected_tooltip_text is not None and (
            projected_tooltip_text.english_text_value != declared_field_label.english_text_value
            or projected_tooltip_text.chinese_text_value != declared_field_label.chinese_text_value
        ):
            projected_field_record["tooltip"] = projected_tooltip_text.chinese_text_value
        declared_field_identifier = (
            declared_node_field.node_port_identifier
            if isinstance(declared_node_field, NodeInputPort)
            else declared_node_field.declared_parameter_identifier
        )
        projected_input_fields[declared_field_identifier] = projected_field_record
    return {
        "display_name": declared_node_definition.display_title_text.chinese_text_value,
        "description": declared_node_definition.display_description_text.chinese_text_value,
        "inputs": projected_input_fields,
        "outputs": {
            str(output_ordinal_index): {"name": declared_output_port.port_display_label.chinese_text_value}
            for output_ordinal_index, declared_output_port in enumerate(node_registration_entry.registered_output_ports)
        },
    }


def export_node_locales(
    target_filesystem_path: Path,
    *declared_software_bundles: SoftwareBundleDefinition,
) -> None:
    """Merge generated host node translations while preserving unrelated entries.

    Args:
        target_filesystem_path: Existing or new ComfyUI node definition translation file.
        declared_software_bundles: Installed Software declarations included in this projection.
    """
    existing_locale_entries = json.loads(target_filesystem_path.read_text(encoding="utf-8")) if target_filesystem_path.exists() else {}
    generated_locale_entries_by_node_id = {
        registered_node_entry.declared_node_definition.node_type_identifier: build_node_locale_entry(
            registered_node_entry
        )
        for registered_node_entry in register_software_bundles(*declared_software_bundles)
    }
    if any(
        existing_locale_entries.get(registered_node_identifier) != projected_locale_entry
        for registered_node_identifier, projected_locale_entry in generated_locale_entries_by_node_id.items()
    ):
        existing_locale_entries.update(generated_locale_entries_by_node_id)
        target_filesystem_path.write_text(
            json.dumps(existing_locale_entries, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
