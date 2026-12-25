"""Apply a Gaussian blur to FITS images with Siril."""

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    NumberFieldControlComponent,
    load_localized_node_catalog,
)

from ...adapter.arguments import validate_ranged_number

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
GAUSSIAN_BLURRED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

MINIMUM_GAUSSIAN_SIGMA_PIXELS = 0.01
GAUSSIAN_SIGMA_PIXELS_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "sigma",
    localized_help_record=node_locale_catalog.parameters.sigma,
    default_parameter_value=1.0,
    minimum_allowed_value=MINIMUM_GAUSSIAN_SIGMA_PIXELS,
    parameter_step_increment=0.1,
)


def build_gaussian_blur_operation_tokens(
    gaussian_sigma_pixels: float,
) -> tuple[str, ...]:
    """Build validated Siril command tokens for Gaussian blur.

    Args:
        gaussian_sigma_pixels: Gaussian standard deviation in pixels.

    Returns:
        Siril gauss command name and validated sigma token.
    """
    validated_sigma_pixels = validate_ranged_number(
        "sigma",
        gaussian_sigma_pixels,
        minimum_parameter_value=MINIMUM_GAUSSIAN_SIGMA_PIXELS,
    )
    return ("gauss", repr(validated_sigma_pixels))


def run_gaussian_blur_node(node_execution_context: NodeExecutionContext) -> None:
    """Run Siril Gaussian blur and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    siril_operation_tokens = build_gaussian_blur_operation_tokens(
        node_execution_context[GAUSSIAN_SIGMA_PIXELS_PARAMETER]
    )
    node_execution_context.software_environment_context.run_image_operation(
        node_execution_context[SOURCE_IMAGE_INPUT],
        node_execution_context.get_output_path(GAUSSIAN_BLURRED_IMAGE_OUTPUT),
        siril_operation_tokens=siril_operation_tokens,
        operation_cancellation_callback=node_execution_context.execution_checkpoint_callback,
    )


GAUSSIAN_BLUR_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSirilGaussianBlur",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(GAUSSIAN_BLURRED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(GAUSSIAN_SIGMA_PIXELS_PARAMETER,),
    declared_component_descriptors=(
        NumberFieldControlComponent(GAUSSIAN_SIGMA_PIXELS_PARAMETER),
        NodePreviewComponent(
            SOURCE_IMAGE_INPUT,
            GAUSSIAN_BLURRED_IMAGE_OUTPUT,
            default_preview_port=GAUSSIAN_BLURRED_IMAGE_OUTPUT,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_gaussian_blur_node,
)
