"""Project public node declarations into ComfyUI translation resources."""

import json
from pathlib import Path

from ...nodes import Registration, SoftwareBundle, register


def build_node_locale_entry(node_registration_entry: Registration) -> dict[str, object]:
    """Build one Chinese ComfyUI translation entry from a registered node.

    Args:
        node_registration_entry: Registered node declaration and component bindings.

    Returns:
        ComfyUI node definition fields for display name, description and fields.
    """
    declared_node_definition = node_registration_entry.node
    declared_node_fields = (
        *declared_node_definition.inputs,
        *declared_node_definition.parameters,
    )
    projected_input_fields: dict[str, object] = {}
    for declared_node_field in declared_node_fields:
        projected_field_record: dict[str, object] = {"name": declared_node_field.label.zh}
        projected_tooltip_text = getattr(declared_node_field, "summary", None) or getattr(
            declared_node_field,
            "description",
            None,
        )
        if projected_tooltip_text is not None and (
            projected_tooltip_text.en != declared_node_field.label.en
            or projected_tooltip_text.zh != declared_node_field.label.zh
        ):
            projected_field_record["tooltip"] = projected_tooltip_text.zh
        projected_input_fields[declared_node_field.id] = projected_field_record
    return {
        "display_name": declared_node_definition.title.zh,
        "description": declared_node_definition.description.zh,
        "inputs": projected_input_fields,
        "outputs": {
            str(output_ordinal_index): {"name": declared_output_port.label.zh}
            for output_ordinal_index, declared_output_port in enumerate(node_registration_entry.outputs)
        },
    }


def export_node_locales(
    target_filesystem_path: Path,
    *declared_software_bundles: SoftwareBundle,
) -> None:
    """Merge generated host node translations while preserving unrelated entries.

    Args:
        target_filesystem_path: Existing or new ComfyUI node definition translation file.
        declared_software_bundles: Installed Software declarations included in this projection.
    """
    existing_locale_entries = json.loads(target_filesystem_path.read_text(encoding="utf-8")) if target_filesystem_path.exists() else {}
    generated_locale_entries_by_node_id = {
        registered_node_entry.node.node_id: build_node_locale_entry(registered_node_entry)
        for registered_node_entry in register(*declared_software_bundles)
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
