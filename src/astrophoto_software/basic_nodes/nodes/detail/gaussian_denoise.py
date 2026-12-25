"""Smooth FITS image detail with a Gaussian filter."""

import numpy

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    SliderControlComponent,
    load_localized_node_catalog,
)

from ...environment import (
    Float32ImageArray,
    validate_debayered_header,
    validate_finite_pixels,
)

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
GAUSSIAN_DENOISED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

GAUSSIAN_SIGMA_PIXELS_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "sigma",
    localized_help_record=node_locale_catalog.parameters.sigma,
    default_parameter_value=0.8,
    minimum_allowed_value=0.1,
    maximum_allowed_value=10.0,
    parameter_step_increment=0.1,
)


def denoise_gaussian_image(
    source_image_pixels: Float32ImageArray,
    gaussian_sigma_pixels: float,
) -> Float32ImageArray:
    """Smooth image detail with a spatial Gaussian filter.

    Args:
        source_image_pixels: Float32 image samples to filter.
        gaussian_sigma_pixels: Gaussian standard deviation in pixels for spatial axes.

    Returns:
        Float32 image samples after Gaussian smoothing.
    """
    from scipy.ndimage import gaussian_filter

    filtered_image_pixels = gaussian_filter(
        source_image_pixels,
        sigma=gaussian_sigma_pixels,
        axes=(-2, -1),
    )
    return numpy.asarray(filtered_image_pixels, dtype=numpy.float32)


def run_gaussian_denoise_node(node_execution_context: NodeExecutionContext) -> None:
    """Run Gaussian denoising and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    validate_finite_pixels(source_image_pixels)
    denoised_image_pixels = denoise_gaussian_image(
        source_image_pixels,
        node_execution_context[GAUSSIAN_SIGMA_PIXELS_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        denoised_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(GAUSSIAN_DENOISED_IMAGE_OUTPUT),
    )


GAUSSIAN_DENOISE_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    GAUSSIAN_DENOISED_IMAGE_OUTPUT,
    default_preview_port=GAUSSIAN_DENOISED_IMAGE_OUTPUT,
)


GAUSSIAN_DENOISE_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoGaussianDenoiseV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(GAUSSIAN_DENOISED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(GAUSSIAN_SIGMA_PIXELS_PARAMETER,),
    declared_component_descriptors=(
        SliderControlComponent(GAUSSIAN_SIGMA_PIXELS_PARAMETER),
        GAUSSIAN_DENOISE_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_gaussian_denoise_node,
)
