"""Check Image Calibration V2 registration and projected controls."""

from astrophoto.host.nodes.localization import build_node_locale_entry
from astrophoto.host.nodes.views import build_view_schema
from astrophoto.nodes import (
    ChoiceSelectControl,
    NodePreviewComponent,
    ToggleControlComponent,
    register_software_bundles,
)
from astrophoto_software.basic_nodes.bundle import BASIC_NODES_BUNDLE
from astrophoto_software.basic_nodes.nodes.calibration.image_calibration import (
    CALIBRATED_IMAGE_OUTPUT,
    CALIBRATION_TYPE_PARAMETER,
    DARK_CONTAINS_BIAS_PARAMETER,
    IMAGE_CALIBRATION_NODE_DEFINITION,
    MASTER_BIAS_INPUT,
    MASTER_DARK_FLAT_INPUT,
    MASTER_DARK_INPUT,
    MASTER_FLAT_INPUT,
    SOURCE_IMAGE_INPUT,
)


def test_image_calibration_declaration():
    """Declare calibration inputs, parameters, controls, and preview in order."""
    image_calibration_node_definition = IMAGE_CALIBRATION_NODE_DEFINITION
    assert (
        image_calibration_node_definition.node_type_identifier
        == "AstroPhotoImageCalibrationV2"
    )
    assert image_calibration_node_definition.display_title_text.english_text_value == "Image Calibration"
    assert image_calibration_node_definition.display_title_text.chinese_text_value == "图像校准"
    assert image_calibration_node_definition.category_label_text is not None
    assert image_calibration_node_definition.category_label_text.english_text_value == "Calibration"
    assert image_calibration_node_definition.category_label_text.chinese_text_value == "校准"
    assert image_calibration_node_definition.declared_input_ports == (
        SOURCE_IMAGE_INPUT,
        MASTER_BIAS_INPUT,
        MASTER_DARK_INPUT,
        MASTER_FLAT_INPUT,
        MASTER_DARK_FLAT_INPUT,
    )
    assert [
        input_field_definition.node_port_identifier
        for input_field_definition in image_calibration_node_definition.declared_input_ports
    ] == [
        "image",
        "master_bias",
        "master_dark",
        "master_flat",
        "master_dark_flat",
    ]
    assert [
        input_field_definition.port_media_kind
        for input_field_definition in image_calibration_node_definition.declared_input_ports
    ] == ["image"] * 5
    assert [
        input_field_definition.is_port_optional
        for input_field_definition in image_calibration_node_definition.declared_input_ports
    ] == [False, True, True, True, True]
    assert image_calibration_node_definition.declared_output_ports == (
        CALIBRATED_IMAGE_OUTPUT,
    )
    assert [
        node_parameter_definition.declared_parameter_identifier
        for node_parameter_definition in image_calibration_node_definition.declared_parameter_descriptors
    ] == ["calibration_type", "dark_contains_bias"]
    assert [
        (
            node_parameter_definition.declared_parameter_identifier,
            node_parameter_definition.default_parameter_value,
        )
        for node_parameter_definition in image_calibration_node_definition.declared_parameter_descriptors
    ] == [("calibration_type", "light"), ("dark_contains_bias", True)]
    assert CALIBRATION_TYPE_PARAMETER.choice_option_values == ("light", "flat")
    assert DARK_CONTAINS_BIAS_PARAMETER.default_parameter_value is True

    tracked_control_components = [
        calibration_node_component
        for calibration_node_component in image_calibration_node_definition.declared_component_descriptors
        if not isinstance(calibration_node_component, NodePreviewComponent)
    ]
    assert [
        type(calibration_node_component)
        for calibration_node_component in tracked_control_components
    ] == [
        ChoiceSelectControl,
        ToggleControlComponent,
    ]
    assert [
        calibration_node_component.bound_parameter_descriptor
        for calibration_node_component in tracked_control_components
    ] == list(image_calibration_node_definition.declared_parameter_descriptors)
    assert tracked_control_components[1].control_visibility_condition == (
        CALIBRATION_TYPE_PARAMETER,
        ("light",),
    )
    (node_preview_component,) = [
        calibration_node_component
        for calibration_node_component in image_calibration_node_definition.declared_component_descriptors
        if isinstance(calibration_node_component, NodePreviewComponent)
    ]
    assert node_preview_component.preview_source_ports == (
        *image_calibration_node_definition.declared_input_ports,
        CALIBRATED_IMAGE_OUTPUT,
    )
    assert node_preview_component.default_preview_port is CALIBRATED_IMAGE_OUTPUT


def test_image_calibration_single_and_batch_registration():
    """Register single and batch variants with the projected view schema."""
    image_calibration_node_definition = IMAGE_CALIBRATION_NODE_DEFINITION
    registered_node_entries_by_identifier = {
        registered_node_entry.declared_node_definition.node_type_identifier: registered_node_entry
        for registered_node_entry in register_software_bundles(BASIC_NODES_BUNDLE)
    }
    single_node_registration = registered_node_entries_by_identifier[
        "AstroPhotoImageCalibrationV2"
    ]
    batch_node_registration = registered_node_entries_by_identifier[
        "AstroPhotoImageCalibrationV2Batch"
    ]
    assert (
        not single_node_registration.is_batch_variant
        and batch_node_registration.is_batch_variant
    )
    assert single_node_registration.software_bundle_definition is BASIC_NODES_BUNDLE
    assert [
        input_field_definition.node_port_identifier
        for input_field_definition in single_node_registration.registered_input_ports
    ] == [
        input_field_definition.node_port_identifier
        for input_field_definition in image_calibration_node_definition.declared_input_ports
    ]
    assert [
        input_field_definition.port_media_kind
        for input_field_definition in single_node_registration.registered_input_ports
    ] == ["image"] * 5
    assert [
        input_field_definition.port_media_kind
        for input_field_definition in batch_node_registration.registered_input_ports
    ] == ["sequence", "image", "image", "image", "image"]
    assert [
        node_output_port.port_media_kind
        for node_output_port in single_node_registration.registered_output_ports
    ] == ["image"]
    assert [
        node_output_port.port_media_kind
        for node_output_port in batch_node_registration.registered_output_ports
    ] == ["sequence"]

    view_layout_schema = build_view_schema(single_node_registration)
    assert view_layout_schema["inputs"] == [
        input_field_definition.node_port_identifier
        for input_field_definition in image_calibration_node_definition.declared_input_ports
    ]
    assert "batch" not in view_layout_schema
    assert build_view_schema(batch_node_registration)["batch"] == "image"
    assert view_layout_schema["controls"] == [
        {
            "id": "calibration_type",
            "kind": "select",
            "segmented": True,
            "optionLabels": [
                {"value": "light", "en": "Light", "zh": "亮场"},
                {"value": "flat", "en": "Flat", "zh": "平场"},
            ],
            "help": {
                "summary": {
                    "en": CALIBRATION_TYPE_PARAMETER.parameter_summary_text.english_text_value,
                    "zh": CALIBRATION_TYPE_PARAMETER.parameter_summary_text.chinese_text_value,
                },
                "description": {
                    "en": CALIBRATION_TYPE_PARAMETER.parameter_description_text.english_text_value,
                    "zh": CALIBRATION_TYPE_PARAMETER.parameter_description_text.chinese_text_value,
                },
            },
        },
        {
            "id": "dark_contains_bias",
            "kind": "toggle",
            "visibleWhen": {
                "field": "calibration_type",
                "values": ["light"],
            },
            "help": {
                "summary": {
                    "en": DARK_CONTAINS_BIAS_PARAMETER.parameter_summary_text.english_text_value,
                    "zh": DARK_CONTAINS_BIAS_PARAMETER.parameter_summary_text.chinese_text_value,
                },
                "description": {
                    "en": DARK_CONTAINS_BIAS_PARAMETER.parameter_description_text.english_text_value,
                    "zh": DARK_CONTAINS_BIAS_PARAMETER.parameter_description_text.chinese_text_value,
                },
            },
        },
    ]
    assert view_layout_schema["viewers"] == [
        {
            "id": "0",
            "sources": [
                {
                    "direction": "input",
                    "port": "image",
                    "slot": 0,
                    "sequence": False,
                },
                {
                    "direction": "input",
                    "port": "master_bias",
                    "slot": 1,
                    "sequence": False,
                },
                {
                    "direction": "input",
                    "port": "master_dark",
                    "slot": 2,
                    "sequence": False,
                },
                {
                    "direction": "input",
                    "port": "master_flat",
                    "slot": 3,
                    "sequence": False,
                },
                {
                    "direction": "input",
                    "port": "master_dark_flat",
                    "slot": 4,
                    "sequence": False,
                },
                {
                    "direction": "output",
                    "port": "result",
                    "slot": 0,
                    "sequence": False,
                },
            ],
            "default": 5,
        }
    ]


def test_image_calibration_bilingual_resources():
    """Project bilingual labels and descriptions for the calibration node."""
    image_calibration_node_definition = IMAGE_CALIBRATION_NODE_DEFINITION
    node_locale_entry = build_node_locale_entry(
        next(
            registered_node_entry
            for registered_node_entry in register_software_bundles(BASIC_NODES_BUNDLE)
            if registered_node_entry.declared_node_definition.node_type_identifier
            == "AstroPhotoImageCalibrationV2"
        )
    )
    assert node_locale_entry["display_name"] == "图像校准"
    assert node_locale_entry["description"]
    assert set(node_locale_entry["inputs"]) == {
        "image",
        "master_bias",
        "master_dark",
        "master_flat",
        "master_dark_flat",
        "calibration_type",
        "dark_contains_bias",
    }
    assert all(
        localized_input_record["name"]
        for localized_input_record in node_locale_entry["inputs"].values()
    )
    assert node_locale_entry["outputs"] == {"0": {"name": "结果"}}
    assert all(
        node_parameter_definition.parameter_display_label.english_text_value
        and node_parameter_definition.parameter_display_label.chinese_text_value
        for node_parameter_definition in image_calibration_node_definition.declared_parameter_descriptors
    )
    assert all(
        node_parameter_definition.parameter_description_text
        and node_parameter_definition.parameter_description_text.english_text_value
        and node_parameter_definition.parameter_description_text.chinese_text_value
        for node_parameter_definition in image_calibration_node_definition.declared_parameter_descriptors
    )
