"""Verify the installed core resource bundle and its control declarations."""


import pytest

from astrophoto.host.nodes.localization import build_node_locale_entry
from astrophoto.host.nodes.views import build_view_schema
from astrophoto.nodes import register_software_bundles
from astrophoto_software.basic_nodes.nodes.resources.bundle import (
    CORE_RESOURCE_BUNDLE,
)
from astrophoto_software.registry import collect_installed_bundles

core_resource_entries = register_software_bundles(CORE_RESOURCE_BUNDLE)
registered_entries_by_type = {
    registered_resource_entry.declared_node_definition.node_type_identifier: registered_resource_entry
    for registered_resource_entry in core_resource_entries
}


def test_core_resource_registration_contract():
    """Register core resource node IDs, ports, parameters, and localized labels."""
    expected_node_contract_rows = (
        ("AstroPhotoFileSource", (), ("source",), ("file_path",), False),
        ("AstroPhotoFolderSource", (), ("source",), ("folder_path",), False),
        ("AstroPhotoCollectResult", ("source",), ("catalog",), (), True),
        (
            "AstroPhotoAggregate",
            ("files", "folders"),
            (),
            ("folder_path",),
            True,
        ),
        (
            "AstroPhotoExtractFile",
            ("folder_path",),
            ("selection",),
            ("file_path",),
            False,
        ),
        (
            "AstroPhotoExtractFiles",
            ("folder_path",),
            ("selection",),
            ("folder_path",),
            True,
        ),
        ("AstroPhotoToComfyImage", ("image",), (), ("image",), False),
        ("AstroPhotoFromComfyImage", ("image",), (), ("image",), False),
    )
    assert (
        tuple(
            (
                registered_resource_entry.declared_node_definition.node_type_identifier,
                tuple(
                    input_field_definition.node_port_identifier
                    for input_field_definition in registered_resource_entry.registered_input_ports
                ),
                tuple(
                    node_parameter_definition.declared_parameter_identifier
                    for node_parameter_definition in registered_resource_entry.declared_node_definition.declared_parameter_descriptors
                ),
                tuple(
                    output_port_definition.node_port_identifier
                    for output_port_definition in registered_resource_entry.registered_output_ports
                ),
                registered_resource_entry.declared_node_definition.is_terminal_node,
            )
            for registered_resource_entry in core_resource_entries
        )
        == expected_node_contract_rows
    )
    assert build_view_schema(registered_entries_by_type["AstroPhotoAggregate"])["dynamicInputs"] == [
        "files",
        "folders",
    ]
    selection_view_schema = build_view_schema(registered_entries_by_type["AstroPhotoExtractFiles"])
    selection_control_record = selection_view_schema["controls"][0]
    assert {
        control_field_name: control_field_value
        for control_field_name, control_field_value in selection_control_record.items()
        if control_field_name != "help"
    } == {
        "id": "selection",
        "kind": "members",
        "relativeTo": "folder_path",
    }
    assert selection_control_record["help"]["summary"] == {
        "en": "Frames",
        "zh": "选择帧",
    }
    assert selection_view_schema["viewers"][0]["compareInputs"] is False
    assert [
        build_node_locale_entry(registered_resource_entry)["display_name"]
        for registered_resource_entry in core_resource_entries
    ] == [
        "图像来源",
        "序列来源",
        "保存至素材库",
        "合并序列",
        "提取图像",
        "筛选序列",
        "转为 ComfyUI IMAGE",
        "转为 AstroPhoto 图像",
    ]
    assert CORE_RESOURCE_BUNDLE.registered_software_identifier not in {
        installed_software_bundle.registered_software_identifier
        for installed_software_bundle in collect_installed_bundles()
    }


@pytest.mark.parametrize(
    ("node_type_identifier", "expected_control_kind", "expected_default_text", "expected_relative_port"),
    [
        ("AstroPhotoFileSource", "file-source", "", None),
        ("AstroPhotoFolderSource", "folder-source", "", None),
        ("AstroPhotoExtractFile", "member", "", "folder_path"),
        ("AstroPhotoExtractFiles", "members", "[]", "folder_path"),
        ("AstroPhotoCollectResult", "image-catalog", "", None),
    ],
)
def test_resource_controls_preserve_serialized_defaults_and_relative_inputs(
    node_type_identifier, expected_control_kind, expected_default_text, expected_relative_port
):
    """Check each control against the workflow value and port that the host consumes."""
    registered_node_entry = registered_entries_by_type[node_type_identifier]
    (declared_control_parameter,) = registered_node_entry.declared_node_definition.declared_parameter_descriptors
    assert declared_control_parameter.default_parameter_value == expected_default_text
    (projected_resource_control,) = build_view_schema(registered_node_entry)["controls"]
    assert projected_resource_control["kind"] == expected_control_kind
    assert projected_resource_control.get("relativeTo") == expected_relative_port
    for localized_help_key in ("summary", "description"):
        assert set(projected_resource_control["help"][localized_help_key]) == {"en", "zh"}
