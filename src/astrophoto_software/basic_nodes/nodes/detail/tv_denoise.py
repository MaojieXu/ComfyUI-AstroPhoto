"""Reduce FITS image noise with Chambolle total variation denoising."""

import numpy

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

from ...environment import (
    Float32ImageArray,
    validate_debayered_header,
    validate_finite_pixels,
)

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
TV_DENOISED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

TV_DENOISE_WEIGHT_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "weight",
    localized_help_record=node_locale_catalog.parameters.weight,
    default_parameter_value=0.001,
    minimum_allowed_value=0.0001,
    parameter_step_increment=0.0001,
)


def denoise_tv_image(
    source_image_pixels: Float32ImageArray,
    tv_denoise_weight: float,
) -> Float32ImageArray:
    """Reduce image noise with Chambolle total variation denoising.

    Args:
        source_image_pixels: Float32 image samples to denoise.
        tv_denoise_weight: Chambolle total variation regularization weight.

    Returns:
        Float32 image samples after total variation denoising.
    """
    from skimage.restoration import denoise_tv_chambolle

    denoised_image_pixels = denoise_tv_chambolle(  # type: ignore[no-untyped-call]
        source_image_pixels,
        weight=tv_denoise_weight,
        channel_axis=0 if source_image_pixels.ndim == 3 else None,
    )
    return numpy.asarray(denoised_image_pixels, dtype=numpy.float32)


def run_tv_denoise_node(node_execution_context: NodeExecutionContext) -> None:
    """Run total variation denoising and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    validate_finite_pixels(source_image_pixels)
    denoised_image_pixels = denoise_tv_image(
        source_image_pixels,
        node_execution_context[TV_DENOISE_WEIGHT_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        denoised_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(TV_DENOISED_IMAGE_OUTPUT),
    )


TV_DENOISE_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    TV_DENOISED_IMAGE_OUTPUT,
    default_preview_port=TV_DENOISED_IMAGE_OUTPUT,
)


TV_DENOISE_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoTVDenoise",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(TV_DENOISED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(TV_DENOISE_WEIGHT_PARAMETER,),
    declared_component_descriptors=(
        NumberFieldControlComponent(TV_DENOISE_WEIGHT_PARAMETER),
        TV_DENOISE_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_tv_denoise_node,
)
