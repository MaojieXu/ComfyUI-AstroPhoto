"""Match SDK projections to the installed bundle and generated host locales."""

import json
import sys
from pathlib import Path

import pytest

from astrophoto.host.nodes.localization import build_node_locale_entry
from astrophoto.host.nodes.views import build_view_schema
from astrophoto.nodes import (
    ChoiceSelectControl,
    HostNodeDefinition,
    NodeParameterDescriptor,
    NodePreviewComponent,
    NumberFieldControlComponent,
    RectangleSelectorControl,
    SliderControlComponent,
    ToggleControlComponent,
    register_software_bundles,
)
from astrophoto_software.basic_nodes.bundle import BASIC_NODES_BUNDLE
from astrophoto_software.basic_nodes.registry import BASIC_NODE_DEFINITIONS
from astrophoto_software.registry import collect_installed_bundles

# Stable public types, their batch source and serialized control defaults.
EXPECTED_NODE_SPECIFICATIONS = {
    "AstroPhotoImageCalibrationV2": (
        "image",
        {"calibration_type": "light", "dark_contains_bias": True},
    ),
    "AstroPhotoDebayer": ("image", {"pattern": "header"}),
    "AstroPhotoStarAlignmentV2": ("image", {}),
    "AstroPhotoImageStack": (
        None,
        {"method": "sigma_clipped_mean", "sigma": 3.0},
    ),
    "AstroPhotoCrop": ("image", {"area": None}),
    "AstroPhotoBackgroundExtractionV2": ("image", {"box_size": 128}),
    "AstroPhotoBackgroundNeutralizationV2": ("image", {"sky_region": None}),
    "AstroPhotoWhiteBalance": ("image", {"neutral_reference": None}),
    "AstroPhotoRGBGain": (
        "image",
        {"red_gain": 1.0, "green_gain": 1.0, "blue_gain": 1.0},
    ),
    "AstroPhotoGaussianDenoiseV2": ("image", {"sigma": 0.8}),
    "AstroPhotoTVDenoise": ("image", {"weight": 0.001}),
    "AstroPhotoMedianFilter": ("image", {"size": "3"}),
    "AstroPhotoUnsharpMaskV2": ("image", {"radius": 1.0, "amount": 0.5}),
    "AstroPhotoLinearStretchV2": ("image", {"black": 0.0, "white": 1.0}),
    "AstroPhotoAsinhStretchV2": ("image", {"strength": 10.0}),
    "AstroPhotoGammaStretchV2": ("image", {"gamma": 1.0}),
    "AstroPhotoLogStretchV2": ("image", {"strength": 100.0}),
    "AstroPhotoAutoStretch": ("image", {}),
    "AstroPhotoSaturationV2": ("image", {"saturation": 1.0}),
    "AstroPhotoHue": ("image", {"hue": 0.0}),
    "AstroPhotoContrastV2": ("image", {"contrast": 1.0, "pivot": 0.5}),
    "AstroPhotoSplitRGB": ("image", {}),
    "AstroPhotoMergeRGBV2": (None, {}),
    "AstroPhotoImageMath": (None, {"operation": "add"}),
    "AstroPhotoPixelMath": (
        "image",
        {"operation": "multiply", "constant": 1.0},
    ),
    "AstroPhotoClip": ("image", {"minimum": 0.0, "maximum": 1.0}),
    "AstroPhotoThresholdMask": ("image", {"threshold": 0.5, "invert": False}),
}

registered_node_entries = register_software_bundles(BASIC_NODES_BUNDLE)
localized_resource_root_path = (
    Path(__file__).resolve().parents[5] / "locales/zh"
)
localized_node_definitions = json.loads(
    (localized_resource_root_path / "nodeDefs.json").read_text(encoding="utf-8")
)


def _build_expected_node_identifiers():
    """Build expected registered and batch node identifiers from the contract.

    Returns:
        Ordered identifier list including batch variants for batch-capable nodes.
    """
    expected_node_identifiers = []
    for (
        node_type_identifier,
        node_type_specification,
    ) in EXPECTED_NODE_SPECIFICATIONS.items():
        expected_node_identifiers.append(node_type_identifier)
        if node_type_specification[0]:
            expected_node_identifiers.append(node_type_identifier + "Batch")
    return expected_node_identifiers


def _resolve_expected_control_type(
    node_parameter_definition: NodeParameterDescriptor[object],
) -> type[object]:
    """Resolve the projected control class for one parameter contract.

    Args:
        node_parameter_definition: Parameter declaration to project into a UI control.

    Returns:
        Control class matching the parameter geometry and value domain.
    """
    if node_parameter_definition.geometry_selection_kind == "rect":
        return RectangleSelectorControl
    if type(node_parameter_definition.default_parameter_value) is bool:
        return ToggleControlComponent
    if node_parameter_definition.choice_option_values:
        return ChoiceSelectControl
    if (
        node_parameter_definition.minimum_allowed_value is None
        or node_parameter_definition.maximum_allowed_value is None
    ):
        return NumberFieldControlComponent
    return SliderControlComponent


def _build_viewer_schema(
    registered_node_entry,
    node_preview_component,
):
    """Build the expected viewer schema for one registered node preview.

    Args:
        registered_node_entry: Registered node bundle entry supplying typed ports.
        node_preview_component: Preview declaration whose source ports are projected.

    Returns:
        Viewer schema mapping with ordered source slots and default selection.
    """
    registered_node_definition = registered_node_entry.declared_node_definition
    viewer_source_records = []
    for preview_source_port in node_preview_component.preview_source_ports:
        if preview_source_port in registered_node_definition.declared_input_ports:
            port_slot_index = registered_node_definition.declared_input_ports.index(
                preview_source_port
            )
            port_kind_name = registered_node_entry.registered_input_ports[
                port_slot_index
            ].port_media_kind
            source_direction_name = "input"
        else:
            port_slot_index = registered_node_definition.declared_output_ports.index(
                preview_source_port
            )
            port_kind_name = registered_node_entry.registered_output_ports[
                port_slot_index
            ].port_media_kind
            source_direction_name = "output"
        viewer_source_records.append(
            {
                "direction": source_direction_name,
                "port": preview_source_port.node_port_identifier,
                "slot": port_slot_index,
                "sequence": port_kind_name in ("sequence", "folder"),
            }
        )
    return {
        "sources": viewer_source_records,
        "default": node_preview_component.preview_source_ports.index(
            node_preview_component.default_preview_port
        ),
        **(
            {"linearDisplay": True}
            if node_preview_component.is_linear_display_enabled
            else {}
        ),
    }


def test_registry_types_batch_variants_and_categories():
    """Register all declared nodes with stable categories and backend modules."""
    assert BASIC_NODES_BUNDLE in collect_installed_bundles()
    assert sorted(
        registered_node_definition.node_type_identifier
        for registered_node_definition in BASIC_NODE_DEFINITIONS
    ) == sorted(EXPECTED_NODE_SPECIFICATIONS)
    assert sorted(
        registered_node_entry.declared_node_definition.node_type_identifier
        for registered_node_entry in registered_node_entries
    ) == sorted(_build_expected_node_identifiers())
    category_translations_by_name = json.loads(
        (localized_resource_root_path / "main.json").read_text(encoding="utf-8")
    )["nodeCategories"]
    for registered_node_definition in BASIC_NODE_DEFINITIONS:
        backend_definition_module = sys.modules[
            registered_node_definition.execution_backend_callback.__module__
        ]
        assert any(
            module_attribute_value is registered_node_definition
            for module_attribute_value in vars(
                backend_definition_module
            ).values()
            if isinstance(module_attribute_value, HostNodeDefinition)
        )
        assert registered_node_definition.execution_backend_callback is not None
        assert (
            registered_node_definition.execution_backend_callback.__module__
            == backend_definition_module.__name__
        )
        assert registered_node_definition.category_label_text is not None
        assert (
            category_translations_by_name[
                registered_node_definition.category_label_text.english_text_value
            ]
            == registered_node_definition.category_label_text.chinese_text_value
        )


@pytest.mark.parametrize(
    "registered_node_entry",
    registered_node_entries,
    ids=lambda registered_node_entry: registered_node_entry.declared_node_definition.node_type_identifier,
)
def test_registered_node_schema_matches_contract(registered_node_entry):
    """Project every registered node into the stable schema and locale contract."""
    registered_node_definition = registered_node_entry.declared_node_definition
    base_node_identifier = registered_node_definition.node_type_identifier.removesuffix(
        "Batch"
    )
    (
        batch_source_port_identifier,
        expected_parameter_defaults,
    ) = EXPECTED_NODE_SPECIFICATIONS[base_node_identifier]
    assert (
        registered_node_entry.software_bundle_definition.registered_software_identifier
        == "basic_nodes"
    )
    assert localized_node_definitions[
        registered_node_definition.node_type_identifier
    ] == build_node_locale_entry(registered_node_entry)
    expected_input_identifiers_by_node = {
        "AstroPhotoImageCalibrationV2": [
            "image",
            "master_bias",
            "master_dark",
            "master_flat",
            "master_dark_flat",
        ],
        "AstroPhotoStarAlignmentV2": ["image", "reference"],
        "AstroPhotoImageStack": ["frames"],
        "AstroPhotoMergeRGBV2": ["red", "green", "blue"],
        "AstroPhotoImageMath": ["left", "right"],
    }
    expected_output_identifiers_by_node = {
        "AstroPhotoSplitRGB": ["red", "green", "blue"],
        "AstroPhotoBackgroundExtractionV2": ["result", "background"],
    }
    assert [
        registered_input_port.node_port_identifier
        for registered_input_port in registered_node_entry.registered_input_ports
    ] == expected_input_identifiers_by_node.get(
        base_node_identifier, ["image"]
    )
    assert [
        registered_output_port.node_port_identifier
        for registered_output_port in registered_node_entry.registered_output_ports
    ] == expected_output_identifiers_by_node.get(
        base_node_identifier, ["result"]
    )
    assert [
        registered_input_port.port_media_kind
        for registered_input_port in registered_node_entry.registered_input_ports
    ] == [
        "sequence"
        if (
            registered_node_entry.is_batch_variant
            and node_port_definition.node_port_identifier == batch_source_port_identifier
        )
        or node_port_definition.node_port_identifier == "frames"
        else "image"
        for node_port_definition in registered_node_definition.declared_input_ports
    ]
    assert all(
        registered_output_port.port_media_kind
        == ("sequence" if registered_node_entry.is_batch_variant else "image")
        for registered_output_port in registered_node_entry.registered_output_ports
    )
    registered_node_parameters = registered_node_definition.declared_parameter_descriptors
    assert [
        (
            node_parameter_definition.declared_parameter_identifier,
            node_parameter_definition.default_parameter_value,
        )
        for node_parameter_definition in registered_node_parameters
    ] == list(expected_parameter_defaults.items())
    assert all(
        node_parameter_definition.parameter_display_label.english_text_value
        and node_parameter_definition.parameter_display_label.chinese_text_value
        for node_parameter_definition in registered_node_parameters
    )
    assert all(
        node_parameter_definition.parameter_description_text
        and node_parameter_definition.parameter_description_text.english_text_value
        and node_parameter_definition.parameter_description_text.chinese_text_value
        for node_parameter_definition in registered_node_parameters
    )

    node_preview_components = [
        node_component_definition
        for node_component_definition in registered_node_entry.resolved_component_descriptors
        if isinstance(node_component_definition, NodePreviewComponent)
    ]
    assert len(node_preview_components) == 1
    node_preview_component = node_preview_components[0]
    assert node_preview_component.preview_source_ports == (
        *registered_node_definition.declared_input_ports,
        *registered_node_definition.declared_output_ports,
    )
    projected_control_components = [
        node_component_definition
        for node_component_definition in registered_node_entry.resolved_component_descriptors
        if not isinstance(node_component_definition, NodePreviewComponent)
    ]
    assert [
        view_component_definition.bound_parameter_descriptor
        for view_component_definition in projected_control_components
    ] == list(registered_node_parameters)
    assert [
        type(view_component_definition)
        for view_component_definition in projected_control_components
    ] == [
        _resolve_expected_control_type(node_parameter_definition)
        for node_parameter_definition in registered_node_parameters
    ]
    if (
        registered_node_definition.category_label_text.english_text_value
        == "Stretch"
    ):
        assert node_preview_component.is_linear_display_enabled
        assert registered_node_definition.declared_output_ports[
            0
        ].declared_display_range == (0.0, 1.0)
    assert node_preview_component.default_preview_port is (
        registered_node_definition.declared_input_ports[0]
        if any(
            node_parameter_definition.geometry_selection_kind
            for node_parameter_definition in registered_node_parameters
        )
        else registered_node_definition.declared_output_ports[0]
    )

    view_layout_schema = build_view_schema(registered_node_entry)
    assert view_layout_schema["inputs"] == [
        input_field_definition.node_port_identifier
        for input_field_definition in registered_node_entry.registered_input_ports
    ]
    expected_control_records = []
    for (
        node_parameter_definition,
        view_component_definition,
    ) in zip(
        registered_node_parameters,
        projected_control_components,
        strict=True,
    ):
        control_kind_name = (
            "rect"
            if node_parameter_definition.geometry_selection_kind == "rect"
            else "toggle"
            if type(node_parameter_definition.default_parameter_value) is bool
            else "select"
            if node_parameter_definition.choice_option_values
            else "number"
            if isinstance(view_component_definition, NumberFieldControlComponent)
            else "slider"
        )
        expected_control_record = {
            "id": node_parameter_definition.declared_parameter_identifier,
            "kind": control_kind_name,
        }
        if component_group_label := getattr(
            view_component_definition, "control_group_label", None
        ):
            expected_control_record["group"] = {
                "en": component_group_label.english_text_value,
                "zh": component_group_label.chinese_text_value,
            }
        if isinstance(view_component_definition, ChoiceSelectControl):
            resolved_option_labels = (
                view_component_definition.option_display_labels
                or node_parameter_definition.option_display_labels
            )
            assert len(resolved_option_labels) == len(
                node_parameter_definition.choice_option_values
            )
            assert all(
                parameter_option_label.chinese_text_value
                and parameter_option_label.english_text_value
                for parameter_option_label in resolved_option_labels
            )
            expected_control_record["optionLabels"] = [
                {
                    "value": parameter_option_value,
                    "en": parameter_option_label.english_text_value,
                    "zh": parameter_option_label.chinese_text_value,
                }
                for parameter_option_value, parameter_option_label in zip(
                    node_parameter_definition.choice_option_values,
                    resolved_option_labels,
                    strict=True,
                )
            ]
            if view_component_definition.is_segmented_selection:
                expected_control_record["segmented"] = True
        if getattr(view_component_definition, "is_advanced_control", False):
            expected_control_record["advanced"] = True
        if visible_when_condition := getattr(
            view_component_definition, "control_visibility_condition", None
        ):
            visibility_selector_field, visible_option_values = (
                visible_when_condition
            )
            expected_control_record["visibleWhen"] = {
                "field": visibility_selector_field.declared_parameter_identifier,
                "values": list(visible_option_values),
            }
        if node_parameter_definition.relative_input_port is not None:
            expected_control_record["view"] = "0"
            expected_control_record["relativeTo"] = (
                node_parameter_definition.relative_input_port.node_port_identifier
            )
        if (
            isinstance(view_component_definition, RectangleSelectorControl)
            and view_component_definition.crop_output_port is not None
        ):
            expected_control_record["cropOutput"] = (
                view_component_definition.crop_output_port.node_port_identifier
            )
        if node_parameter_definition.parameter_summary_text:
            expected_control_record["help"] = {
                "summary": {
                    "en": node_parameter_definition.parameter_summary_text.english_text_value,
                    "zh": node_parameter_definition.parameter_summary_text.chinese_text_value,
                },
                "description": {
                    "en": node_parameter_definition.parameter_description_text.english_text_value,
                    "zh": node_parameter_definition.parameter_description_text.chinese_text_value,
                },
            }
            if node_parameter_definition.parameter_tip_texts:
                expected_control_record["help"]["tips"] = [
                    {
                        "en": translated_tip_value.english_text_value,
                        "zh": translated_tip_value.chinese_text_value,
                    }
                    for translated_tip_value in node_parameter_definition.parameter_tip_texts
                ]
        expected_control_records.append(expected_control_record)
    assert view_layout_schema["controls"] == expected_control_records
    assert view_layout_schema["viewers"] == [
        {
            "id": "0",
            **_build_viewer_schema(
                registered_node_entry, node_preview_component
            ),
        }
    ]
    assert view_layout_schema.get("batch") == (
        batch_source_port_identifier
        if registered_node_entry.is_batch_variant
        else None
    )
