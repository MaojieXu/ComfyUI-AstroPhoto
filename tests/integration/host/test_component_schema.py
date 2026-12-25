"""Verify SDK component inference and declaration identity."""

from dataclasses import FrozenInstanceError, replace

import pytest
from tests.support.nodes.examples import SDK_EXAMPLE_BUNDLE, SDK_TRANSFORM_DEFINITION

from astrophoto.host.nodes.views import build_view_schema, classify_parameter_control
from astrophoto.nodes import (
    BatchExecutionPolicy,
    ChoiceSelectControl,
    LocalizedTextValue,
    NodeExecutionContext,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    NumberFieldControlComponent,
    PointSelectorControl,
    RectangleSelectorControl,
    RegionGroupSelectorControl,
    SampleRegionRecord,
    SliderControlComponent,
    ToggleControlComponent,
    register_software_bundles,
    resolve_node_components,
)

SAMPLE_CONTROL_LABEL = LocalizedTextValue("Sample", "采样")
AUTO_MODE_CHOICE_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "mode",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    default_parameter_value="auto",
    choice_option_values=("auto", "manual"),
)
LOW_NUMERIC_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "low",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    default_parameter_value=0.0,
)
RECTANGLE_SELECTION_PARAMETER = NodeParameterDescriptor.create_rectangle_parameter(
    "area",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    relative_input_port=SDK_TRANSFORM_DEFINITION.declared_input_ports[0],
)
POINTS_SELECTION_PARAMETER = NodeParameterDescriptor.create_points_parameter(
    "points",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    relative_input_port=SDK_TRANSFORM_DEFINITION.declared_input_ports[0],
)
REGIONS_SELECTION_PARAMETER = NodeParameterDescriptor.create_regions_parameter(
    "regions",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    relative_input_port=SDK_TRANSFORM_DEFINITION.declared_input_ports[0],
)
AMOUNT_NUMERIC_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "amount",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    default_parameter_value=0.5,
    minimum_allowed_value=0.0,
    maximum_allowed_value=1.0,
)
FREE_NUMERIC_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "free",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    default_parameter_value=0.5,
)
COUNT_INTEGER_PARAMETER = NodeParameterDescriptor.create_integer_parameter(
    "count",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    default_parameter_value=1,
)
ACTIVE_TOGGLE_PARAMETER = NodeParameterDescriptor.create_boolean_parameter(
    "active",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    is_default_parameter_value=False,
)
ALPHA_MODE_CHOICE_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "mode",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    default_parameter_value="a",
    choice_option_values=("a", "b"),
)
ENABLED_TOGGLE_PARAMETER = NodeParameterDescriptor.create_boolean_parameter(
    "flag",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    is_default_parameter_value=False,
)
FRAME_INTEGER_PARAMETER = NodeParameterDescriptor.create_integer_parameter(
    "astrophoto_frame",
    parameter_display_label=SAMPLE_CONTROL_LABEL,
    default_parameter_value=0,
)
RESOURCE_SELECTION_PARAMETER = NodeParameterDescriptor(
    "source",
    SAMPLE_CONTROL_LABEL,
    "",
    resource_control_kind="folder-source",
)


def test_advanced_controls_follow_the_declared_choice() -> None:
    declared_control_entries = (
        ChoiceSelectControl(AUTO_MODE_CHOICE_PARAMETER, is_advanced_control=True),
        NumberFieldControlComponent(
            LOW_NUMERIC_PARAMETER,
            is_advanced_control=True,
            control_visibility_condition=(AUTO_MODE_CHOICE_PARAMETER, ("manual",)),
        ),
    )
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        declared_parameter_descriptors=(AUTO_MODE_CHOICE_PARAMETER, LOW_NUMERIC_PARAMETER),
        declared_component_descriptors=declared_control_entries,
    )
    for registered_node_entry in register_software_bundles(
        replace(
            SDK_EXAMPLE_BUNDLE,
            declared_node_definitions=(declared_node_definition,),
        )
    ):
        assert build_view_schema(registered_node_entry)["controls"] == [
            {"kind": "select", "id": "mode", "advanced": True},
            {"kind": "number", "id": "low", "advanced": True, "visibleWhen": {"field": "mode", "values": ["manual"]}},
        ]
    with pytest.raises(ValueError, match="visibility"):
        replace(
            declared_node_definition,
            declared_component_descriptors=(
                NumberFieldControlComponent(
                    LOW_NUMERIC_PARAMETER,
                    control_visibility_condition=(
                        AUTO_MODE_CHOICE_PARAMETER,
                        ("missing",),
                    ),
                ),
            ),
        )


def test_inferred_view_and_opt_out() -> None:
    inferred_node_definition = replace(SDK_TRANSFORM_DEFINITION, declared_component_descriptors=None)
    (resolved_preview_component,) = resolve_node_components(inferred_node_definition)
    assert isinstance(resolved_preview_component, NodePreviewComponent)
    assert resolved_preview_component.preview_source_ports == (
        *inferred_node_definition.declared_input_ports,
        *inferred_node_definition.declared_output_ports,
    )
    assert resolved_preview_component.default_preview_port is inferred_node_definition.declared_output_ports[0]
    assert (
        resolve_node_components(
            replace(inferred_node_definition, declared_component_descriptors=())
        )
        == ()
    )


def test_batch_components_reference_original_fields() -> None:
    image_input_port = SDK_TRANSFORM_DEFINITION.declared_input_ports[0]
    result_output_port = SDK_TRANSFORM_DEFINITION.declared_output_ports[0]
    assert (
        RECTANGLE_SELECTION_PARAMETER.geometry_selection_kind,
        POINTS_SELECTION_PARAMETER.geometry_selection_kind,
    ) == ("rect", "points")
    assert RECTANGLE_SELECTION_PARAMETER.default_parameter_value is None
    assert POINTS_SELECTION_PARAMETER.default_parameter_value is None

    declared_preview_component = NodePreviewComponent(image_input_port, result_output_port)
    declared_component_entries = (
        declared_preview_component,
        RectangleSelectorControl(
            declared_preview_component,
            RECTANGLE_SELECTION_PARAMETER,
            crop_output_port=result_output_port,
        ),
        PointSelectorControl(declared_preview_component, POINTS_SELECTION_PARAMETER),
    )
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        declared_parameter_descriptors=(RECTANGLE_SELECTION_PARAMETER, POINTS_SELECTION_PARAMETER),
        declared_component_descriptors=declared_component_entries,
        batch_execution_policy=BatchExecutionPolicy(
            image_input_port, has_size_matching_requirement=True
        ),
    )
    single_node_registration, batch_node_registration = register_software_bundles(
        replace(
            SDK_EXAMPLE_BUNDLE,
            declared_node_definitions=(declared_node_definition,),
        )
    )

    assert (
        single_node_registration.resolved_component_descriptors
        is batch_node_registration.resolved_component_descriptors
        is declared_component_entries
    )
    assert declared_preview_component.default_preview_port is image_input_port
    assert (
        batch_node_registration.registered_input_ports[0] is not image_input_port
        and batch_node_registration.registered_output_ports[0] is not result_output_port
    )
    assert (
        batch_node_registration.registered_input_ports[0].port_media_kind
        == batch_node_registration.registered_output_ports[0].port_media_kind
        == "sequence"
    )
    assert (
        RECTANGLE_SELECTION_PARAMETER.relative_input_port
        is POINTS_SELECTION_PARAMETER.relative_input_port
        is image_input_port
    )
    declared_batch_policy = batch_node_registration.declared_node_definition.batch_execution_policy
    assert (
        declared_batch_policy is not None
        and declared_batch_policy.has_size_matching_requirement
    )
    assert not BatchExecutionPolicy(image_input_port).has_size_matching_requirement


def test_regions_declaration_selector_and_projection() -> None:
    image_input_port = SDK_TRANSFORM_DEFINITION.declared_input_ports[0]
    result_output_port = SDK_TRANSFORM_DEFINITION.declared_output_ports[0]
    assert REGIONS_SELECTION_PARAMETER.geometry_selection_kind == "regions"
    assert REGIONS_SELECTION_PARAMETER.default_parameter_value is None
    assert REGIONS_SELECTION_PARAMETER.relative_input_port is image_input_port

    first_region_record = SampleRegionRecord(
        2, 1, 3, 2, parameter_override_map={"sigma_high": 1.8}
    )
    assert (
        first_region_record.pixel_left_position,
        first_region_record.pixel_top_position,
        first_region_record.pixel_width_count,
        first_region_record.pixel_height_count,
        first_region_record.is_region_enabled,
    ) == (2, 1, 3, 2, True)
    assert first_region_record.parameter_override_map == {"sigma_high": 1.8}
    assert SampleRegionRecord(2, 1, 3, 2) == SampleRegionRecord(
        pixel_left_position=2,
        pixel_top_position=1,
        pixel_width_count=3,
        pixel_height_count=2,
        is_region_enabled=True,
        parameter_override_map=None,
    )
    with pytest.raises(FrozenInstanceError):
        first_region_record.pixel_left_position = 4

    declared_preview_component = NodePreviewComponent(image_input_port, result_output_port)
    regions_selector_control = RegionGroupSelectorControl(
        declared_preview_component,
        REGIONS_SELECTION_PARAMETER,
    )
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        declared_parameter_descriptors=(REGIONS_SELECTION_PARAMETER,),
        declared_component_descriptors=(declared_preview_component, regions_selector_control),
    )
    for registered_node_entry in register_software_bundles(
        replace(
            SDK_EXAMPLE_BUNDLE,
            declared_node_definitions=(declared_node_definition,),
        )
    ):
        assert resolve_node_components(registered_node_entry.declared_node_definition) == (
            declared_preview_component,
            regions_selector_control,
        )
        assert build_view_schema(registered_node_entry)["controls"] == [
            {
                "id": "regions",
                "kind": "regions",
                "view": "0",
                "relativeTo": "image",
                "regions": {"grid": None, "defaultSize": [32, 32], "overrides": {}, "indicators": []},
            }
        ]
    with pytest.raises(ValueError, match="region control"):
        replace(
            declared_node_definition,
            declared_component_descriptors=(
                declared_preview_component,
                replace(
                    regions_selector_control,
                    parameter_override_records=(("alias", REGIONS_SELECTION_PARAMETER),),
                ),
            ),
        )

    with pytest.raises(ValueError, match="geometry selector"):
        replace(
            SDK_TRANSFORM_DEFINITION,
            declared_parameter_descriptors=(REGIONS_SELECTION_PARAMETER,),
            declared_component_descriptors=(
                declared_preview_component,
                RectangleSelectorControl(
                    declared_preview_component, REGIONS_SELECTION_PARAMETER
                ),
            ),
        )


def test_input_sizes_are_local_to_the_context() -> None:
    first_node_context = NodeExecutionContext({}, {}, None, lambda: None)
    first_node_context.input_sizes_by_port[
        SDK_TRANSFORM_DEFINITION.declared_input_ports[0]
    ] = (32, 20)
    empty_node_context = NodeExecutionContext({}, {}, None, lambda: None)
    assert empty_node_context.input_sizes_by_port == {}
    assert empty_node_context.region_statistics_records == []
    assert empty_node_context.sampling_dimension_size is None


def test_style_controls_and_identity_validation() -> None:
    bound_control_entries = (
        SliderControlComponent(AMOUNT_NUMERIC_PARAMETER),
        NumberFieldControlComponent(COUNT_INTEGER_PARAMETER),
        ToggleControlComponent(ACTIVE_TOGGLE_PARAMETER),
        ChoiceSelectControl(ALPHA_MODE_CHOICE_PARAMETER),
    )
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        declared_parameter_descriptors=(
            AMOUNT_NUMERIC_PARAMETER,
            COUNT_INTEGER_PARAMETER,
            ACTIVE_TOGGLE_PARAMETER,
            ALPHA_MODE_CHOICE_PARAMETER,
        ),
        declared_component_descriptors=bound_control_entries,
    )
    assert resolve_node_components(declared_node_definition) is bound_control_entries

    with pytest.raises(ValueError, match="binding"):
        replace(
            declared_node_definition,
            declared_component_descriptors=(
                SliderControlComponent(replace(AMOUNT_NUMERIC_PARAMETER)),
            ),
        )
    with pytest.raises(ValueError, match="duplicate"):
        replace(
            declared_node_definition,
            declared_component_descriptors=(
                SliderControlComponent(AMOUNT_NUMERIC_PARAMETER),
                NumberFieldControlComponent(AMOUNT_NUMERIC_PARAMETER),
            ),
        )


def test_invalid_preview_and_geometry_references() -> None:
    image_input_port = SDK_TRANSFORM_DEFINITION.declared_input_ports[0]
    result_output_port = SDK_TRANSFORM_DEFINITION.declared_output_ports[0]
    declared_preview_component = NodePreviewComponent(image_input_port, result_output_port)
    with pytest.raises(ValueError, match="preview source"):
        replace(
            SDK_TRANSFORM_DEFINITION,
            declared_component_descriptors=(
                NodePreviewComponent(replace(image_input_port)),
            ),
        )
    with pytest.raises(ValueError, match="geometry reference"):
        replace(
            SDK_TRANSFORM_DEFINITION,
            declared_component_descriptors=(),
            declared_parameter_descriptors=(
                replace(
                    RECTANGLE_SELECTION_PARAMETER,
                    relative_input_port=replace(image_input_port),
                ),
            ),
        )
    with pytest.raises(ValueError, match="geometry selector"):
        replace(
            SDK_TRANSFORM_DEFINITION,
            declared_parameter_descriptors=(RECTANGLE_SELECTION_PARAMETER,),
            declared_component_descriptors=(
                declared_preview_component,
                RectangleSelectorControl(
                    NodePreviewComponent(image_input_port, result_output_port),
                    RECTANGLE_SELECTION_PARAMETER,
                ),
            ),
        )
    with pytest.raises(ValueError, match="crop output"):
        replace(
            SDK_TRANSFORM_DEFINITION,
            declared_parameter_descriptors=(RECTANGLE_SELECTION_PARAMETER,),
            declared_component_descriptors=(
                declared_preview_component,
                RectangleSelectorControl(
                    declared_preview_component,
                    RECTANGLE_SELECTION_PARAMETER,
                    crop_output_port=replace(result_output_port),
                ),
            ),
        )


def test_output_display_range() -> None:
    assert (
        NodeOutputPort.create_image_output(
            "result", port_display_label=SAMPLE_CONTROL_LABEL
        ).declared_display_range
        is None
    )
    assert NodeOutputPort.create_sequence_output(
        "frames",
        port_display_label=SAMPLE_CONTROL_LABEL,
        sequence_member_count=2,
        declared_display_range=(0.0, 1.0),
    ).declared_display_range == (0.0, 1.0)
    with pytest.raises(ValueError, match="display range"):
        NodeOutputPort.create_image_output(
            "result",
            port_display_label=SAMPLE_CONTROL_LABEL,
            declared_display_range=(1.0, 1.0),
        )


def test_internal_frame_id_is_reserved() -> None:
    with pytest.raises(ValueError, match="astrophoto_frame"):
        replace(
            SDK_TRANSFORM_DEFINITION,
            declared_parameter_descriptors=(FRAME_INTEGER_PARAMETER,),
            declared_component_descriptors=(),
        )


def test_grouped_select_and_toggle_dependency() -> None:
    select_component_control = ChoiceSelectControl(
        ALPHA_MODE_CHOICE_PARAMETER,
        option_display_labels=(
            LocalizedTextValue("A", "甲"),
            LocalizedTextValue("B", "乙"),
        ),
        control_group_label=SAMPLE_CONTROL_LABEL,
        is_segmented_selection=True,
        control_visibility_condition=(ENABLED_TOGGLE_PARAMETER, (True,)),
    )
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        declared_parameter_descriptors=(
            ALPHA_MODE_CHOICE_PARAMETER,
            ENABLED_TOGGLE_PARAMETER,
        ),
        declared_component_descriptors=(
            select_component_control,
            ToggleControlComponent(ENABLED_TOGGLE_PARAMETER),
        ),
    )
    for registered_node_entry in register_software_bundles(
        replace(
            SDK_EXAMPLE_BUNDLE,
            declared_node_definitions=(declared_node_definition,),
        )
    ):
        assert build_view_schema(registered_node_entry)["controls"][0] == {
            "kind": "select",
            "id": "mode",
            "group": {"en": "Sample", "zh": "采样"},
            "optionLabels": [{"value": "a", "en": "A", "zh": "甲"}, {"value": "b", "en": "B", "zh": "乙"}],
            "segmented": True,
            "visibleWhen": {"field": "flag", "values": [True]},
        }
    with pytest.raises(ValueError, match="Option labels"):
        replace(
            declared_node_definition,
            declared_component_descriptors=(
                replace(
                    select_component_control,
                    option_display_labels=(SAMPLE_CONTROL_LABEL,),
                ),
            ),
        )


def test_parameter_control_classification_uses_shared_rule() -> None:
    parameter_classification_cases = (
        (ALPHA_MODE_CHOICE_PARAMETER, ChoiceSelectControl(ALPHA_MODE_CHOICE_PARAMETER), "select"),
        (AMOUNT_NUMERIC_PARAMETER, SliderControlComponent(AMOUNT_NUMERIC_PARAMETER), "slider"),
        (AMOUNT_NUMERIC_PARAMETER, None, "slider"),
        (AMOUNT_NUMERIC_PARAMETER, NumberFieldControlComponent(AMOUNT_NUMERIC_PARAMETER), "number"),
        (FREE_NUMERIC_PARAMETER, None, "number"),
        (COUNT_INTEGER_PARAMETER, NumberFieldControlComponent(COUNT_INTEGER_PARAMETER), "number"),
        (ACTIVE_TOGGLE_PARAMETER, ToggleControlComponent(ACTIVE_TOGGLE_PARAMETER), "toggle"),
        (RECTANGLE_SELECTION_PARAMETER, None, "rect"),
        (RESOURCE_SELECTION_PARAMETER, None, "folder-source"),
    )
    for (
        declared_node_parameter,
        bound_parameter_control,
        expected_control_kind,
    ) in parameter_classification_cases:
        assert classify_parameter_control(declared_node_parameter, bound_parameter_control) == expected_control_kind
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        declared_parameter_descriptors=(AMOUNT_NUMERIC_PARAMETER, ACTIVE_TOGGLE_PARAMETER),
        declared_component_descriptors=(
            SliderControlComponent(AMOUNT_NUMERIC_PARAMETER),
            ToggleControlComponent(ACTIVE_TOGGLE_PARAMETER),
        ),
    )
    for registered_node_entry in register_software_bundles(
        replace(
            SDK_EXAMPLE_BUNDLE,
            declared_node_definitions=(declared_node_definition,),
        )
    ):
        assert [projected_control_record["kind"] for projected_control_record in build_view_schema(registered_node_entry)["controls"]] == [
            "slider",
            "toggle",
        ]
