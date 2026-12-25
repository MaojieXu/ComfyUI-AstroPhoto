"""Sharpen FITS image detail with Siril's unsharp mask."""

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    NumberFieldControlComponent,
    SliderControlComponent,
    load_localized_node_catalog,
)

from ...adapter.arguments import validate_ranged_number

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
UNSHARP_MASKED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

MINIMUM_UNSHARP_SIGMA_PIXELS = 0.01
UNSHARP_SIGMA_PIXELS_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "sigma",
    localized_help_record=node_locale_catalog.parameters.sigma,
    default_parameter_value=1.0,
    minimum_allowed_value=MINIMUM_UNSHARP_SIGMA_PIXELS,
    parameter_step_increment=0.1,
)
UNSHARP_AMOUNT_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "amount",
    localized_help_record=node_locale_catalog.parameters.amount,
    default_parameter_value=0.5,
    minimum_allowed_value=0.0,
    maximum_allowed_value=5.0,
    parameter_step_increment=0.05,
)


def build_unsharp_mask_operation_tokens(
    unsharp_sigma_pixels: float,
    unsharp_mask_amount: float,
) -> tuple[str, ...]:
    """Build validated Siril command tokens for unsharp masking.

    Args:
        unsharp_sigma_pixels: Gaussian sigma in pixels for the unsharp mask.
        unsharp_mask_amount: Unsharp mask strength in the supported range.

    Returns:
        Siril unsharp command name and validated argument tokens.
    """
    validated_sigma_pixels = validate_ranged_number(
        "sigma",
        unsharp_sigma_pixels,
        minimum_parameter_value=MINIMUM_UNSHARP_SIGMA_PIXELS,
    )
    validated_unsharp_amount = validate_ranged_number(
        "amount",
        unsharp_mask_amount,
        minimum_parameter_value=0.0,
        maximum_parameter_value=5.0,
    )
    return (
        "unsharp",
        repr(validated_sigma_pixels),
        repr(validated_unsharp_amount),
    )


def run_unsharp_mask_node(node_execution_context: NodeExecutionContext) -> None:
    """Run Siril unsharp masking and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    siril_operation_tokens = build_unsharp_mask_operation_tokens(
        node_execution_context[UNSHARP_SIGMA_PIXELS_PARAMETER],
        node_execution_context[UNSHARP_AMOUNT_PARAMETER],
    )
    node_execution_context.software_environment_context.run_image_operation(
        node_execution_context[SOURCE_IMAGE_INPUT],
        node_execution_context.get_output_path(UNSHARP_MASKED_IMAGE_OUTPUT),
        siril_operation_tokens=siril_operation_tokens,
        operation_cancellation_callback=node_execution_context.execution_checkpoint_callback,
    )


UNSHARP_MASK_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSirilUnsharpMask",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(UNSHARP_MASKED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(UNSHARP_SIGMA_PIXELS_PARAMETER, UNSHARP_AMOUNT_PARAMETER),
    declared_component_descriptors=(
        NumberFieldControlComponent(UNSHARP_SIGMA_PIXELS_PARAMETER),
        SliderControlComponent(UNSHARP_AMOUNT_PARAMETER),
        NodePreviewComponent(
            SOURCE_IMAGE_INPUT,
            UNSHARP_MASKED_IMAGE_OUTPUT,
            default_preview_port=UNSHARP_MASKED_IMAGE_OUTPUT,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_unsharp_mask_node,
)
