"""Merge three monochrome FITS images into RGB."""

import numpy

from astrophoto.nodes import (
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodePreviewComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray, validate_debayered_header

node_locale_catalog = load_localized_node_catalog(__file__)

RED_CHANNEL_INPUT = NodeInputPort.create_image_input(
    "red", port_display_label=node_locale_catalog.inputs.red
)
GREEN_CHANNEL_INPUT = NodeInputPort.create_image_input(
    "green", port_display_label=node_locale_catalog.inputs.green
)
BLUE_CHANNEL_INPUT = NodeInputPort.create_image_input(
    "blue", port_display_label=node_locale_catalog.inputs.blue
)
MERGED_RGB_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)


def merge_rgb_channel_arrays(
    red_channel_pixels: Float32ImageArray,
    green_channel_pixels: Float32ImageArray,
    blue_channel_pixels: Float32ImageArray,
) -> Float32ImageArray:
    """Stack three monochrome channel arrays into an RGB image.

    Args:
        red_channel_pixels: Float32 monochrome red channel samples.
        green_channel_pixels: Float32 monochrome green channel samples.
        blue_channel_pixels: Float32 monochrome blue channel samples.

    Returns:
        Float32 RGB image samples with channel axis first.

    Raises:
        ValueError: A channel is not monochrome or does not match the red shape.
    """
    input_channel_pixels = (
        red_channel_pixels,
        green_channel_pixels,
        blue_channel_pixels,
    )
    for input_channel_name, channel_pixel_array in zip(
        ("red", "green", "blue"), input_channel_pixels, strict=True
    ):
        if channel_pixel_array.ndim != 2:
            raise ValueError(
                "Merge RGB requires monochrome channels; "
                f"{input_channel_name} has shape {channel_pixel_array.shape}"
            )
        if channel_pixel_array.shape != red_channel_pixels.shape:
            raise ValueError(
                f"Merge RGB {input_channel_name} shape {channel_pixel_array.shape} "
                f"differs from red {red_channel_pixels.shape}"
            )
    return numpy.asarray(numpy.stack(input_channel_pixels, axis=0), dtype=numpy.float32)


def run_merge_rgb_node(node_execution_context: NodeExecutionContext) -> None:
    """Run RGB channel merging and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    red_channel_pixels, red_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[RED_CHANNEL_INPUT]
    )
    green_channel_pixels, green_fits_header = (
        node_execution_context.software_environment_context.load_working_image(
            node_execution_context[GREEN_CHANNEL_INPUT]
        )
    )
    blue_channel_pixels, blue_fits_header = (
        node_execution_context.software_environment_context.load_working_image(
            node_execution_context[BLUE_CHANNEL_INPUT]
        )
    )
    for input_fits_header in (red_fits_header, green_fits_header, blue_fits_header):
        validate_debayered_header(input_fits_header)
    merged_rgb_pixels = merge_rgb_channel_arrays(
        red_channel_pixels, green_channel_pixels, blue_channel_pixels
    )
    for removed_header_keyword in ("FILTER", "BAYERPAT", "XBAYROFF", "YBAYROFF"):
        red_fits_header.pop(removed_header_keyword, None)
    red_fits_header["CTYPE3"] = "RGB"
    node_execution_context.software_environment_context.save_float32_result(
        merged_rgb_pixels,
        red_fits_header,
        node_execution_context.get_output_path(MERGED_RGB_IMAGE_OUTPUT),
    )


MERGE_RGB_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    RED_CHANNEL_INPUT,
    GREEN_CHANNEL_INPUT,
    BLUE_CHANNEL_INPUT,
    MERGED_RGB_IMAGE_OUTPUT,
    default_preview_port=MERGED_RGB_IMAGE_OUTPUT,
)


MERGE_RGB_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoMergeRGBV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(RED_CHANNEL_INPUT, GREEN_CHANNEL_INPUT, BLUE_CHANNEL_INPUT),
    declared_output_ports=(MERGED_RGB_IMAGE_OUTPUT,),
    declared_component_descriptors=(MERGE_RGB_NODE_PREVIEW_COMPONENT,),
    execution_backend_callback=run_merge_rgb_node,
)
