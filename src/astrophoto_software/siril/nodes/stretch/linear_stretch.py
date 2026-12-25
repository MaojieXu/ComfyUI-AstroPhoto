"""Linearly stretch FITS images with Siril."""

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
    ensure_boolean_value,
    validate_choice_value,
    validate_ranged_number,
)

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
LINEAR_STRETCHED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result",
    port_display_label=node_locale_catalog.outputs.result,
    declared_display_range=(0.0, 1.0),
)

CLIP_MODE_CHOICES = ("rgbblend", "clip", "rescale", "globalrescale")
BLACKPOINT_LEVEL_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "blackpoint",
    localized_help_record=node_locale_catalog.parameters.blackpoint,
    default_parameter_value=0.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=0.99,
    parameter_step_increment=0.001,
)
SATURATION_ENABLED_PARAMETER = NodeParameterDescriptor.create_boolean_parameter(
    "saturation",
    localized_help_record=node_locale_catalog.parameters.saturation,
    is_default_parameter_value=False,
)
CLIP_MODE_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "clipmode",
    localized_help_record=node_locale_catalog.parameters.clipmode,
    default_parameter_value="rgbblend",
    choice_option_values=CLIP_MODE_CHOICES,
)


def build_linear_stretch_operation_tokens(
    blackpoint_level_value: float,
    should_enable_saturation: bool,
    selected_clip_mode: str,
) -> tuple[str, ...]:
    """Build validated Siril command tokens for a linear stretch.

    Args:
        blackpoint_level_value: Normalized black-point level.
        should_enable_saturation: Whether to enable the saturation option.
        selected_clip_mode: Selected Siril highlight clipping mode.

    Returns:
        Siril linstretch command name and validated option tokens.
    """
    validated_blackpoint_level = validate_ranged_number(
        "blackpoint",
        blackpoint_level_value,
        minimum_parameter_value=0.0,
        maximum_parameter_value=0.99,
    )
    is_saturation_enabled = ensure_boolean_value(
        "saturation", should_enable_saturation
    )
    validated_clip_mode = validate_choice_value(
        "clip mode", selected_clip_mode, CLIP_MODE_CHOICES
    )
    siril_operation_tokens = [
        "linstretch",
        f"-BP={repr(validated_blackpoint_level)}",
    ]
    if is_saturation_enabled:
        siril_operation_tokens.append("-sat")
    siril_operation_tokens.append(f"-clipmode={validated_clip_mode}")
    return tuple(siril_operation_tokens)


def run_linear_stretch_node(node_execution_context: NodeExecutionContext) -> None:
    """Run the Siril linear stretch node and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    blackpoint_level_value = node_execution_context[BLACKPOINT_LEVEL_PARAMETER]
    is_saturation_enabled = node_execution_context[SATURATION_ENABLED_PARAMETER]
    selected_clip_mode = node_execution_context[CLIP_MODE_PARAMETER]
    siril_operation_tokens = build_linear_stretch_operation_tokens(
        blackpoint_level_value, is_saturation_enabled, selected_clip_mode
    )
    if is_saturation_enabled:
        source_image_shape = node_execution_context.software_environment_context.inspect_image_shape(
            node_execution_context[SOURCE_IMAGE_INPUT]
        )
        if len(source_image_shape) != 3 or source_image_shape[0] != 3:
            raise ValueError("saturation requires a three-channel RGB image")
    node_execution_context.software_environment_context.run_image_operation(
        node_execution_context[SOURCE_IMAGE_INPUT],
        node_execution_context.get_output_path(LINEAR_STRETCHED_IMAGE_OUTPUT),
        siril_operation_tokens=siril_operation_tokens,
        operation_cancellation_callback=node_execution_context.execution_checkpoint_callback,
    )


LINEAR_STRETCH_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSirilLinearStretch",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(LINEAR_STRETCHED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(
        BLACKPOINT_LEVEL_PARAMETER,
        SATURATION_ENABLED_PARAMETER,
        CLIP_MODE_PARAMETER,
    ),
    declared_component_descriptors=(
        SliderControlComponent(BLACKPOINT_LEVEL_PARAMETER),
        ToggleControlComponent(SATURATION_ENABLED_PARAMETER),
        ChoiceSelectControl(CLIP_MODE_PARAMETER),
        NodePreviewComponent(
            SOURCE_IMAGE_INPUT,
            LINEAR_STRETCHED_IMAGE_OUTPUT,
            default_preview_port=LINEAR_STRETCHED_IMAGE_OUTPUT,
            is_linear_display_enabled=True,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_linear_stretch_node,
)
