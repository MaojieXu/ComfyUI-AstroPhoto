"""Remove green tint from RGB FITS images with Siril."""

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
REMOVE_GREEN_NOISE_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

PROTECTION_METHOD_CHOICES = (
    "average_neutral",
    "maximum_neutral",
    "maximum_mask",
    "additive_mask",
)
MASK_PROTECTION_METHOD_CHOICES = ("maximum_mask", "additive_mask")
PROTECTION_METHOD_NUMERIC_CODES = {
    "average_neutral": 0,
    "maximum_neutral": 1,
    "maximum_mask": 2,
    "additive_mask": 3,
}

PRESERVE_LIGHTNESS_PARAMETER = NodeParameterDescriptor.create_boolean_parameter(
    "preserve_lightness",
    localized_help_record=node_locale_catalog.parameters.preserve_lightness,
    is_default_parameter_value=True,
)
PROTECTION_METHOD_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "protection",
    localized_help_record=node_locale_catalog.parameters.protection,
    default_parameter_value="average_neutral",
    choice_option_values=PROTECTION_METHOD_CHOICES,
)
MASK_AMOUNT_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "amount",
    localized_help_record=node_locale_catalog.parameters.amount,
    default_parameter_value=1.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=1.0,
    parameter_step_increment=0.01,
)


def build_remove_green_noise_operation_tokens(
    should_preserve_lightness: bool,
    protection_method_value: str,
    mask_amount_value: float,
) -> tuple[str, ...]:
    """Build validated Siril command tokens for green-noise removal.

    Args:
        should_preserve_lightness: Whether Siril preserves image lightness.
        protection_method_value: Selected protection method identifier.
        mask_amount_value: Mask amount used by mask-based protection methods.

    Returns:
        Siril rmgreen command name and validated option tokens.
    """
    validated_preserve_lightness = ensure_boolean_value(
        "preserve lightness", should_preserve_lightness
    )
    validated_protection_method = validate_choice_value(
        "protection method",
        protection_method_value,
        PROTECTION_METHOD_CHOICES,
    )
    validated_mask_amount = validate_ranged_number(
        "amount",
        mask_amount_value,
        minimum_parameter_value=0.0,
        maximum_parameter_value=1.0,
    )
    siril_operation_tokens = ["rmgreen"]
    if not validated_preserve_lightness:
        siril_operation_tokens.append("-nopreserve")
    siril_operation_tokens.append(
        str(PROTECTION_METHOD_NUMERIC_CODES[validated_protection_method])
    )
    if validated_protection_method in MASK_PROTECTION_METHOD_CHOICES:
        siril_operation_tokens.append(repr(validated_mask_amount))
    return tuple(siril_operation_tokens)


def run_remove_green_noise_node(node_execution_context: NodeExecutionContext) -> None:
    """Run Siril green-noise removal and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    siril_operation_tokens = build_remove_green_noise_operation_tokens(
        node_execution_context[PRESERVE_LIGHTNESS_PARAMETER],
        node_execution_context[PROTECTION_METHOD_PARAMETER],
        node_execution_context[MASK_AMOUNT_PARAMETER],
    )
    source_image_shape = node_execution_context.software_environment_context.inspect_image_shape(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    if len(source_image_shape) != 3 or source_image_shape[0] != 3:
        raise ValueError("Remove Green Noise requires a three-channel RGB FITS image")
    node_execution_context.software_environment_context.run_image_operation(
        node_execution_context[SOURCE_IMAGE_INPUT],
        node_execution_context.get_output_path(REMOVE_GREEN_NOISE_IMAGE_OUTPUT),
        siril_operation_tokens=siril_operation_tokens,
        operation_cancellation_callback=node_execution_context.execution_checkpoint_callback,
    )


REMOVE_GREEN_NOISE_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSirilRemoveGreenNoise",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(REMOVE_GREEN_NOISE_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(
        PRESERVE_LIGHTNESS_PARAMETER,
        PROTECTION_METHOD_PARAMETER,
        MASK_AMOUNT_PARAMETER,
    ),
    declared_component_descriptors=(
        ToggleControlComponent(PRESERVE_LIGHTNESS_PARAMETER),
        ChoiceSelectControl(PROTECTION_METHOD_PARAMETER),
        SliderControlComponent(
            MASK_AMOUNT_PARAMETER,
            control_visibility_condition=(
                PROTECTION_METHOD_PARAMETER,
                MASK_PROTECTION_METHOD_CHOICES,
            ),
        ),
        NodePreviewComponent(
            SOURCE_IMAGE_INPUT,
            REMOVE_GREEN_NOISE_IMAGE_OUTPUT,
            default_preview_port=REMOVE_GREEN_NOISE_IMAGE_OUTPUT,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_remove_green_noise_node,
)
