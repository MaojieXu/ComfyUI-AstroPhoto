"""Verify SDK component inference and declaration identity."""

from dataclasses import FrozenInstanceError, replace

import pytest
from tests.support.nodes.examples import SDK_EXAMPLE_BUNDLE, SDK_TRANSFORM_DEFINITION

from astrophoto.host.nodes.views import build_view_schema, classify_parameter_control
from astrophoto.nodes import (
    Batch,
    NodeContext,
    NumberField,
    Output,
    Parameter,
    PointsSelector,
    Preview,
    RectSelector,
    Region,
    RegionsSelector,
    Select,
    Slider,
    Text,
    Toggle,
    register,
    resolve_components,
)

SAMPLE_CONTROL_LABEL = Text("Sample", "采样")
AUTO_MODE_CHOICE_PARAMETER = Parameter.choice(
    "mode",
    label=SAMPLE_CONTROL_LABEL,
    default="auto",
    options=("auto", "manual"),
)
LOW_NUMERIC_PARAMETER = Parameter.float("low", label=SAMPLE_CONTROL_LABEL, default=0.0)
RECTANGLE_SELECTION_PARAMETER = Parameter.rect(
    "area",
    label=SAMPLE_CONTROL_LABEL,
    relative_to=SDK_TRANSFORM_DEFINITION.inputs[0],
)
POINTS_SELECTION_PARAMETER = Parameter.points(
    "points",
    label=SAMPLE_CONTROL_LABEL,
    relative_to=SDK_TRANSFORM_DEFINITION.inputs[0],
)
REGIONS_SELECTION_PARAMETER = Parameter.regions(
    "regions",
    label=SAMPLE_CONTROL_LABEL,
    relative_to=SDK_TRANSFORM_DEFINITION.inputs[0],
)
AMOUNT_NUMERIC_PARAMETER = Parameter.float(
    "amount",
    label=SAMPLE_CONTROL_LABEL,
    default=0.5,
    min=0.0,
    max=1.0,
)
FREE_NUMERIC_PARAMETER = Parameter.float("free", label=SAMPLE_CONTROL_LABEL, default=0.5)
COUNT_INTEGER_PARAMETER = Parameter.integer("count", label=SAMPLE_CONTROL_LABEL, default=1)
ACTIVE_TOGGLE_PARAMETER = Parameter.boolean("active", label=SAMPLE_CONTROL_LABEL, default=False)
ALPHA_MODE_CHOICE_PARAMETER = Parameter.choice(
    "mode",
    label=SAMPLE_CONTROL_LABEL,
    default="a",
    options=("a", "b"),
)
ENABLED_TOGGLE_PARAMETER = Parameter.boolean("flag", label=SAMPLE_CONTROL_LABEL, default=False)
FRAME_INTEGER_PARAMETER = Parameter.integer(
    "astrophoto_frame",
    label=SAMPLE_CONTROL_LABEL,
    default=0,
)
RESOURCE_SELECTION_PARAMETER = Parameter(
    "source",
    SAMPLE_CONTROL_LABEL,
    "",
    resource="folder-source",
)


def test_advanced_controls_follow_the_declared_choice() -> None:
    declared_control_entries = (
        Select(AUTO_MODE_CHOICE_PARAMETER, advanced=True),
        NumberField(
            LOW_NUMERIC_PARAMETER,
            advanced=True,
            visible_when=(AUTO_MODE_CHOICE_PARAMETER, ("manual",)),
        ),
    )
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        parameters=(AUTO_MODE_CHOICE_PARAMETER, LOW_NUMERIC_PARAMETER),
        components=declared_control_entries,
    )
    for registered_node_entry in register(replace(SDK_EXAMPLE_BUNDLE, nodes=(declared_node_definition,))):
        assert build_view_schema(registered_node_entry)["controls"] == [
            {"kind": "select", "id": "mode", "advanced": True},
            {"kind": "number", "id": "low", "advanced": True, "visibleWhen": {"field": "mode", "values": ["manual"]}},
        ]
    with pytest.raises(ValueError, match="visibility"):
        replace(
            declared_node_definition,
            components=(
                NumberField(
                    LOW_NUMERIC_PARAMETER,
                    visible_when=(AUTO_MODE_CHOICE_PARAMETER, ("missing",)),
                ),
            ),
        )


def test_inferred_view_and_opt_out() -> None:
    inferred_node_definition = replace(SDK_TRANSFORM_DEFINITION, components=None)
    (resolved_preview_component,) = resolve_components(inferred_node_definition)
    assert isinstance(resolved_preview_component, Preview)
    assert resolved_preview_component.sources == (
        *inferred_node_definition.inputs,
        *inferred_node_definition.outputs,
    )
    assert resolved_preview_component.default is inferred_node_definition.outputs[0]
    assert resolve_components(replace(inferred_node_definition, components=())) == ()


def test_batch_components_reference_original_fields() -> None:
    image_input_port = SDK_TRANSFORM_DEFINITION.inputs[0]
    result_output_port = SDK_TRANSFORM_DEFINITION.outputs[0]
    assert (
        RECTANGLE_SELECTION_PARAMETER.geometry,
        POINTS_SELECTION_PARAMETER.geometry,
    ) == ("rect", "points")
    assert RECTANGLE_SELECTION_PARAMETER.default is None
    assert POINTS_SELECTION_PARAMETER.default is None

    declared_preview_component = Preview(image_input_port, result_output_port)
    declared_component_entries = (
        declared_preview_component,
        RectSelector(
            declared_preview_component,
            RECTANGLE_SELECTION_PARAMETER,
            crop_output=result_output_port,
        ),
        PointsSelector(declared_preview_component, POINTS_SELECTION_PARAMETER),
    )
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        parameters=(RECTANGLE_SELECTION_PARAMETER, POINTS_SELECTION_PARAMETER),
        components=declared_component_entries,
        execution=Batch(image_input_port, require_same_size=True),
    )
    single_node_registration, batch_node_registration = register(replace(SDK_EXAMPLE_BUNDLE, nodes=(declared_node_definition,)))

    assert single_node_registration.components is batch_node_registration.components is declared_component_entries
    assert declared_preview_component.default is image_input_port
    assert batch_node_registration.inputs[0] is not image_input_port and batch_node_registration.outputs[0] is not result_output_port
    assert batch_node_registration.inputs[0].kind == batch_node_registration.outputs[0].kind == "sequence"
    assert RECTANGLE_SELECTION_PARAMETER.relative_to is POINTS_SELECTION_PARAMETER.relative_to is image_input_port
    assert batch_node_registration.node.execution is not None and batch_node_registration.node.execution.require_same_size
    assert not Batch(image_input_port).require_same_size


def test_regions_declaration_selector_and_projection() -> None:
    image_input_port = SDK_TRANSFORM_DEFINITION.inputs[0]
    result_output_port = SDK_TRANSFORM_DEFINITION.outputs[0]
    assert REGIONS_SELECTION_PARAMETER.geometry == "regions"
    assert REGIONS_SELECTION_PARAMETER.default is None
    assert REGIONS_SELECTION_PARAMETER.relative_to is image_input_port

    first_region_record = Region(2, 1, 3, 2, override={"sigma_high": 1.8})
    assert (
        first_region_record.x,
        first_region_record.y,
        first_region_record.width,
        first_region_record.height,
        first_region_record.enabled,
    ) == (2, 1, 3, 2, True)
    assert first_region_record.override == {"sigma_high": 1.8}
    assert Region(2, 1, 3, 2) == Region(x=2, y=1, width=3, height=2, enabled=True, override=None)
    with pytest.raises(FrozenInstanceError):
        first_region_record.x = 4

    declared_preview_component = Preview(image_input_port, result_output_port)
    regions_selector_control = RegionsSelector(
        declared_preview_component,
        REGIONS_SELECTION_PARAMETER,
    )
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        parameters=(REGIONS_SELECTION_PARAMETER,),
        components=(declared_preview_component, regions_selector_control),
    )
    for registered_node_entry in register(replace(SDK_EXAMPLE_BUNDLE, nodes=(declared_node_definition,))):
        assert resolve_components(registered_node_entry.node) == (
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
            components=(
                declared_preview_component,
                replace(
                    regions_selector_control,
                    overrides=(("alias", REGIONS_SELECTION_PARAMETER),),
                ),
            ),
        )

    with pytest.raises(ValueError, match="geometry selector"):
        replace(
            SDK_TRANSFORM_DEFINITION,
            parameters=(REGIONS_SELECTION_PARAMETER,),
            components=(
                declared_preview_component,
                RectSelector(declared_preview_component, REGIONS_SELECTION_PARAMETER),
            ),
        )


def test_input_sizes_are_local_to_the_context() -> None:
    first_node_context = NodeContext({}, {}, None, lambda: None)
    first_node_context.input_sizes[SDK_TRANSFORM_DEFINITION.inputs[0]] = (32, 20)
    empty_node_context = NodeContext({}, {}, None, lambda: None)
    assert empty_node_context.input_sizes == {}
    assert empty_node_context.region_report == []
    assert empty_node_context.sampling_size is None


def test_style_controls_and_identity_validation() -> None:
    bound_control_entries = (
        Slider(AMOUNT_NUMERIC_PARAMETER),
        NumberField(COUNT_INTEGER_PARAMETER),
        Toggle(ACTIVE_TOGGLE_PARAMETER),
        Select(ALPHA_MODE_CHOICE_PARAMETER),
    )
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        parameters=(
            AMOUNT_NUMERIC_PARAMETER,
            COUNT_INTEGER_PARAMETER,
            ACTIVE_TOGGLE_PARAMETER,
            ALPHA_MODE_CHOICE_PARAMETER,
        ),
        components=bound_control_entries,
    )
    assert resolve_components(declared_node_definition) is bound_control_entries

    with pytest.raises(ValueError, match="binding"):
        replace(
            declared_node_definition,
            components=(Slider(replace(AMOUNT_NUMERIC_PARAMETER)),),
        )
    with pytest.raises(ValueError, match="duplicate"):
        replace(
            declared_node_definition,
            components=(
                Slider(AMOUNT_NUMERIC_PARAMETER),
                NumberField(AMOUNT_NUMERIC_PARAMETER),
            ),
        )


def test_invalid_preview_and_geometry_references() -> None:
    image_input_port = SDK_TRANSFORM_DEFINITION.inputs[0]
    result_output_port = SDK_TRANSFORM_DEFINITION.outputs[0]
    declared_preview_component = Preview(image_input_port, result_output_port)
    with pytest.raises(ValueError, match="preview source"):
        replace(SDK_TRANSFORM_DEFINITION, components=(Preview(replace(image_input_port)),))
    with pytest.raises(ValueError, match="geometry reference"):
        replace(
            SDK_TRANSFORM_DEFINITION,
            components=(),
            parameters=(
                replace(
                    RECTANGLE_SELECTION_PARAMETER,
                    relative_to=replace(image_input_port),
                ),
            ),
        )
    with pytest.raises(ValueError, match="geometry selector"):
        replace(
            SDK_TRANSFORM_DEFINITION,
            parameters=(RECTANGLE_SELECTION_PARAMETER,),
            components=(
                declared_preview_component,
                RectSelector(
                    Preview(image_input_port, result_output_port),
                    RECTANGLE_SELECTION_PARAMETER,
                ),
            ),
        )
    with pytest.raises(ValueError, match="crop output"):
        replace(
            SDK_TRANSFORM_DEFINITION,
            parameters=(RECTANGLE_SELECTION_PARAMETER,),
            components=(
                declared_preview_component,
                RectSelector(
                    declared_preview_component,
                    RECTANGLE_SELECTION_PARAMETER,
                    crop_output=replace(result_output_port),
                ),
            ),
        )


def test_output_display_range() -> None:
    assert Output.image("result", label=SAMPLE_CONTROL_LABEL).display_range is None
    assert Output.sequence(
        "frames",
        label=SAMPLE_CONTROL_LABEL,
        members=2,
        display_range=(0.0, 1.0),
    ).display_range == (0.0, 1.0)
    with pytest.raises(ValueError, match="display range"):
        Output.image("result", label=SAMPLE_CONTROL_LABEL, display_range=(1.0, 1.0))


def test_internal_frame_id_is_reserved() -> None:
    with pytest.raises(ValueError, match="astrophoto_frame"):
        replace(SDK_TRANSFORM_DEFINITION, parameters=(FRAME_INTEGER_PARAMETER,), components=())


def test_grouped_select_and_toggle_dependency() -> None:
    select_component_control = Select(
        ALPHA_MODE_CHOICE_PARAMETER,
        labels=(Text("A", "甲"), Text("B", "乙")),
        group=SAMPLE_CONTROL_LABEL,
        segmented=True,
        visible_when=(ENABLED_TOGGLE_PARAMETER, (True,)),
    )
    declared_node_definition = replace(
        SDK_TRANSFORM_DEFINITION,
        parameters=(ALPHA_MODE_CHOICE_PARAMETER, ENABLED_TOGGLE_PARAMETER),
        components=(select_component_control, Toggle(ENABLED_TOGGLE_PARAMETER)),
    )
    for registered_node_entry in register(replace(SDK_EXAMPLE_BUNDLE, nodes=(declared_node_definition,))):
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
            components=(replace(select_component_control, labels=(SAMPLE_CONTROL_LABEL,)),),
        )


def test_parameter_control_classification_uses_shared_rule() -> None:
    parameter_classification_cases = (
        (ALPHA_MODE_CHOICE_PARAMETER, Select(ALPHA_MODE_CHOICE_PARAMETER), "select"),
        (AMOUNT_NUMERIC_PARAMETER, Slider(AMOUNT_NUMERIC_PARAMETER), "slider"),
        (AMOUNT_NUMERIC_PARAMETER, None, "slider"),
        (AMOUNT_NUMERIC_PARAMETER, NumberField(AMOUNT_NUMERIC_PARAMETER), "number"),
        (FREE_NUMERIC_PARAMETER, None, "number"),
        (COUNT_INTEGER_PARAMETER, NumberField(COUNT_INTEGER_PARAMETER), "number"),
        (ACTIVE_TOGGLE_PARAMETER, Toggle(ACTIVE_TOGGLE_PARAMETER), "toggle"),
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
        parameters=(AMOUNT_NUMERIC_PARAMETER, ACTIVE_TOGGLE_PARAMETER),
        components=(
            Slider(AMOUNT_NUMERIC_PARAMETER),
            Toggle(ACTIVE_TOGGLE_PARAMETER),
        ),
    )
    for registered_node_entry in register(replace(SDK_EXAMPLE_BUNDLE, nodes=(declared_node_definition,))):
        assert [projected_control_record["kind"] for projected_control_record in build_view_schema(registered_node_entry)["controls"]] == [
            "slider",
            "toggle",
        ]
