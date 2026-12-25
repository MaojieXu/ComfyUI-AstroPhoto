"""Split an RGB FITS image into three monochrome outputs."""

import numpy

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodePreviewComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray, validate_debayered_header

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
RED_CHANNEL_OUTPUT = NodeOutputPort.create_image_output(
    "red", port_display_label=node_locale_catalog.outputs.red
)
GREEN_CHANNEL_OUTPUT = NodeOutputPort.create_image_output(
    "green", port_display_label=node_locale_catalog.outputs.green
)
BLUE_CHANNEL_OUTPUT = NodeOutputPort.create_image_output(
    "blue", port_display_label=node_locale_catalog.outputs.blue
)
SPLIT_RGB_OUTPUTS = (RED_CHANNEL_OUTPUT, GREEN_CHANNEL_OUTPUT, BLUE_CHANNEL_OUTPUT)


def split_rgb_channel_arrays(
    source_image_pixels: Float32ImageArray,
) -> tuple[Float32ImageArray, Float32ImageArray, Float32ImageArray]:
    """Split a channel-first RGB image into three monochrome arrays.

    Args:
        source_image_pixels: Float32 RGB image samples with shape (3, height, width).

    Returns:
        Red, green, and blue Float32 channel arrays.

    Raises:
        ValueError: The input does not have three channel-first RGB planes.
    """
    if source_image_pixels.ndim != 3 or source_image_pixels.shape[0] != 3:
        raise ValueError(
            "Split RGB requires an RGB image with shape (3, H, W), "
            f"received {source_image_pixels.shape}"
        )
    return (
        numpy.asarray(source_image_pixels[0], dtype=numpy.float32),
        numpy.asarray(source_image_pixels[1], dtype=numpy.float32),
        numpy.asarray(source_image_pixels[2], dtype=numpy.float32),
    )


def run_split_rgb_node(node_execution_context: NodeExecutionContext) -> None:
    """Run RGB channel splitting and publish all three generated images.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    source_fits_header.pop("CTYPE3", None)
    split_channel_pixels = split_rgb_channel_arrays(source_image_pixels)
    for output_channel_port, channel_plane_pixels in zip(
        SPLIT_RGB_OUTPUTS, split_channel_pixels, strict=True
    ):
        node_execution_context.execution_checkpoint_callback()
        node_execution_context.software_environment_context.save_float32_result(
            channel_plane_pixels,
            source_fits_header.copy(),
            node_execution_context.get_output_path(output_channel_port),
        )


SPLIT_RGB_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    *SPLIT_RGB_OUTPUTS,
    default_preview_port=RED_CHANNEL_OUTPUT,
)


SPLIT_RGB_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSplitRGB",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=SPLIT_RGB_OUTPUTS,
    declared_component_descriptors=(SPLIT_RGB_NODE_PREVIEW_COMPONENT,),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_split_rgb_node,
)
