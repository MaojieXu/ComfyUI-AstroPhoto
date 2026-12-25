"""Crop FITS images using a display-oriented rectangle."""

import numpy

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    RectangleSelectorControl,
    load_localized_node_catalog,
)

from ...environment import (
    Float32ImageArray,
    translate_display_rectangle,
    validate_debayered_header,
)

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
CROP_RECTANGLE_PARAMETER = NodeParameterDescriptor.create_rectangle_parameter(
    "area",
    localized_help_record=node_locale_catalog.parameters.area,
    relative_input_port=SOURCE_IMAGE_INPUT,
)
CROPPED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)
CROP_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    CROPPED_IMAGE_OUTPUT,
    default_preview_port=SOURCE_IMAGE_INPUT,
)


def crop_image_rectangle(
    source_image_pixels: Float32ImageArray,
    crop_rectangle_bounds: tuple[int, int, int, int] | None,
) -> Float32ImageArray:
    """Crop an image to a display-oriented pixel rectangle.

    Args:
        source_image_pixels: Float32 image samples to crop.
        crop_rectangle_bounds: Rectangle as left, top, width, and height in pixels, or None to keep the image.

    Returns:
        Float32 cropped image samples, or the original samples when no rectangle is supplied.

    Raises:
        ValueError: The rectangle extends beyond the image bounds.
    """
    if crop_rectangle_bounds is None:
        return source_image_pixels
    (
        crop_left_pixels,
        crop_top_pixels,
        crop_width_pixels,
        crop_height_pixels,
    ) = crop_rectangle_bounds
    if (
        crop_left_pixels + crop_width_pixels > source_image_pixels.shape[-1]
        or crop_top_pixels + crop_height_pixels > source_image_pixels.shape[-2]
    ):
        raise ValueError(
            f"Rectangle {crop_rectangle_bounds} exceeds image shape {source_image_pixels.shape}"
        )
    return numpy.asarray(
        source_image_pixels[
            ...,
            crop_top_pixels : crop_top_pixels + crop_height_pixels,
            crop_left_pixels : crop_left_pixels + crop_width_pixels,
        ],
        dtype=numpy.float32,
    )


def run_crop_node(node_execution_context: NodeExecutionContext) -> None:
    """Run image cropping and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    display_crop_rectangle = translate_display_rectangle(
        node_execution_context[CROP_RECTANGLE_PARAMETER],
        source_image_pixels.shape[-2],
        source_fits_header,
    )
    cropped_image_pixels = crop_image_rectangle(
        source_image_pixels, display_crop_rectangle
    )
    output_fits_header = source_fits_header
    if cropped_image_pixels.shape != source_image_pixels.shape:
        output_fits_header = node_execution_context.software_environment_context.create_grid_header(
            source_fits_header
        )
    node_execution_context.software_environment_context.save_float32_result(
        cropped_image_pixels,
        output_fits_header,
        node_execution_context.get_output_path(CROPPED_IMAGE_OUTPUT),
    )


CROP_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoCrop",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(CROPPED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(CROP_RECTANGLE_PARAMETER,),
    declared_component_descriptors=(
        CROP_NODE_PREVIEW_COMPONENT,
        RectangleSelectorControl(
            CROP_NODE_PREVIEW_COMPONENT,
            CROP_RECTANGLE_PARAMETER,
            crop_output_port=CROPPED_IMAGE_OUTPUT,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(
        SOURCE_IMAGE_INPUT, has_size_matching_requirement=True
    ),
    execution_backend_callback=run_crop_node,
)
