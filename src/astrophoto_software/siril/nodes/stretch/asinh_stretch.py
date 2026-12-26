"""Asinh stretch FITS images with Siril."""

from astrophoto.nodes import (
    BatchExecutionPolicy,
    ChoiceSelectControl,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    SliderControlComponent,
    ToggleControlComponent,
    load_localized_node_catalog,
)

from ...adapter.arguments import (
    STRETCH_CLIP_MODES,
    ensure_boolean_value,
    validate_choice_value,
    validate_ranged_number,
)

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
ASINH_STRETCHED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result",
    port_display_label=node_locale_catalog.outputs.result,
    declared_display_range=(0.0, 1.0),
)

ASINH_STRENGTH_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "stretch",
    localized_help_record=node_locale_catalog.parameters.stretch,
    default_parameter_value=10.0,
    minimum_allowed_value=1.0,
    maximum_allowed_value=1000.0,
    parameter_step_increment=0.1,
)
BLACK_POINT_OFFSET_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "offset",
    localized_help_record=node_locale_catalog.parameters.offset,
    default_parameter_value=0.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=1.0,
    parameter_step_increment=0.01,
)
USE_HUMAN_TONE_PARAMETER = NodeParameterDescriptor.create_boolean_parameter(
    "human",
    localized_help_record=node_locale_catalog.parameters.human,
    is_default_parameter_value=False,
)
CLIP_MODE_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "clipmode",
    localized_help_record=node_locale_catalog.parameters.clipmode,
    default_parameter_value="rgbblend",
    choice_option_values=STRETCH_CLIP_MODES,
)


def build_asinh_stretch_operation_tokens(
    asinh_stretch_strength: float,
    black_point_offset: float,
    should_use_human_tone: bool,
    selected_clip_mode: str,
) -> tuple[str, ...]:
    """Build validated Siril command tokens for an asinh stretch.

    Args:
        asinh_stretch_strength: Stretch strength within the node parameter range.
        black_point_offset: Normalized black-point offset.
        should_use_human_tone: Whether Siril applies the human-tone option.
        selected_clip_mode: Selected Siril highlight clipping mode.

    Returns:
        Siril asinh command name and validated argument tokens.
    """
    validated_stretch_strength = validate_ranged_number(ASINH_STRENGTH_PARAMETER, asinh_stretch_strength)
    validated_black_point_offset = validate_ranged_number(BLACK_POINT_OFFSET_PARAMETER, black_point_offset)
    is_human_tone_enabled = ensure_boolean_value(
        "human", should_use_human_tone
    )
    validated_clip_mode = validate_choice_value(
        "clip mode", selected_clip_mode, STRETCH_CLIP_MODES
    )
    siril_operation_tokens = ["asinh"]
    if is_human_tone_enabled:
        siril_operation_tokens.append("-human")
    siril_operation_tokens.extend(
        (
            repr(validated_stretch_strength),
            repr(validated_black_point_offset),
            f"-clipmode={validated_clip_mode}",
        )
    )
    return tuple(siril_operation_tokens)


def run_asinh_stretch_node(node_execution_context: NodeExecutionContext) -> None:
    """Run the Siril asinh stretch node and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    siril_operation_tokens = build_asinh_stretch_operation_tokens(
        node_execution_context[ASINH_STRENGTH_PARAMETER],
        node_execution_context[BLACK_POINT_OFFSET_PARAMETER],
        node_execution_context[USE_HUMAN_TONE_PARAMETER],
        node_execution_context[CLIP_MODE_PARAMETER],
    )
    node_execution_context.software_environment_context.run_image_operation(
        node_execution_context[SOURCE_IMAGE_INPUT],
        node_execution_context.get_output_path(ASINH_STRETCHED_IMAGE_OUTPUT),
        siril_operation_tokens=siril_operation_tokens,
        operation_cancellation_callback=node_execution_context.execution_checkpoint_callback,
    )


ASINH_STRETCH_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSirilAsinhStretch",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(ASINH_STRETCHED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(
        ASINH_STRENGTH_PARAMETER,
        BLACK_POINT_OFFSET_PARAMETER,
        USE_HUMAN_TONE_PARAMETER,
        CLIP_MODE_PARAMETER,
    ),
    declared_component_descriptors=(
        SliderControlComponent(ASINH_STRENGTH_PARAMETER),
        SliderControlComponent(BLACK_POINT_OFFSET_PARAMETER),
        ToggleControlComponent(USE_HUMAN_TONE_PARAMETER),
        ChoiceSelectControl(CLIP_MODE_PARAMETER),
        NodePreviewComponent(
            SOURCE_IMAGE_INPUT,
            ASINH_STRETCHED_IMAGE_OUTPUT,
            default_preview_port=ASINH_STRETCHED_IMAGE_OUTPUT,
            is_linear_display_enabled=True,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_asinh_stretch_node,
)
