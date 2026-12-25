"""Sharpen FITS image detail with an unsharp mask."""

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
UNSHARP_MASKED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

UNSHARP_RADIUS_PIXELS_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "radius",
    localized_help_record=node_locale_catalog.parameters.radius,
    default_parameter_value=1.0,
    minimum_allowed_value=0.1,
    maximum_allowed_value=10.0,
    parameter_step_increment=0.1,
)
UNSHARP_AMOUNT_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "amount",
    localized_help_record=node_locale_catalog.parameters.amount,
    default_parameter_value=0.5,
    minimum_allowed_value=0.0,
    maximum_allowed_value=4.0,
    parameter_step_increment=0.05,
)


def filter_unsharp_image(
    source_image_pixels: Float32ImageArray,
    unsharp_radius_pixels: float,
    unsharp_mask_amount: float,
) -> Float32ImageArray:
    """Sharpen image detail with an unsharp mask.

    Args:
        source_image_pixels: Float32 image samples to sharpen.
        unsharp_radius_pixels: Gaussian blur radius in pixels used by the mask.
        unsharp_mask_amount: Strength of detail added back to the source.

    Returns:
        Float32 image samples after unsharp masking.
    """
    from skimage.filters import unsharp_mask

    sharpened_image_pixels = unsharp_mask(  # type: ignore[no-untyped-call]
        source_image_pixels,
        radius=unsharp_radius_pixels,
        amount=unsharp_mask_amount,
        preserve_range=True,
        channel_axis=0 if source_image_pixels.ndim == 3 else None,
    )
    return numpy.asarray(sharpened_image_pixels, dtype=numpy.float32)


def run_unsharp_mask_node(node_execution_context: NodeExecutionContext) -> None:
    """Run unsharp masking and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    validate_finite_pixels(source_image_pixels)
    sharpened_image_pixels = filter_unsharp_image(
        source_image_pixels,
        node_execution_context[UNSHARP_RADIUS_PIXELS_PARAMETER],
        node_execution_context[UNSHARP_AMOUNT_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        sharpened_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(UNSHARP_MASKED_IMAGE_OUTPUT),
    )


UNSHARP_MASK_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    UNSHARP_MASKED_IMAGE_OUTPUT,
    default_preview_port=UNSHARP_MASKED_IMAGE_OUTPUT,
)


UNSHARP_MASK_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoUnsharpMaskV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(UNSHARP_MASKED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(UNSHARP_RADIUS_PIXELS_PARAMETER, UNSHARP_AMOUNT_PARAMETER),
    declared_component_descriptors=(
        SliderControlComponent(UNSHARP_RADIUS_PIXELS_PARAMETER),
        SliderControlComponent(UNSHARP_AMOUNT_PARAMETER),
        UNSHARP_MASK_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_unsharp_mask_node,
)
