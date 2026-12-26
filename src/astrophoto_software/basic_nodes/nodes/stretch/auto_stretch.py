"""Automatic ZScale and asinh stretch for FITS images."""

import numpy
from astropy.visualization import AsinhStretch, ManualInterval, ZScaleInterval

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodePreviewComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray, load_non_mosaic_image

node_locale_catalog = load_localized_node_catalog(__file__)

_ASINH_TRANSITION_LEVEL = 0.1

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
AUTO_STRETCHED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result",
    port_display_label=node_locale_catalog.outputs.result,
    declared_display_range=(0.0, 1.0),
)
AUTO_STRETCH_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    AUTO_STRETCHED_IMAGE_OUTPUT,
    default_preview_port=AUTO_STRETCHED_IMAGE_OUTPUT,
    is_linear_display_enabled=True,
)


def stretch_auto_image(
    source_image_pixels: Float32ImageArray,
) -> Float32ImageArray:
    """Apply automatic ZScale interval normalization and asinh stretching.

    Args:
        source_image_pixels: Float32 image samples to stretch.

    Returns:
        Float32 stretched image samples normalized to the display range.

    Raises:
        ValueError: No finite sample exists or ZScale cannot map a valid interval.
    """
    try:
        zscale_minimum_value, zscale_maximum_value = ZScaleInterval().get_limits(source_image_pixels)
    except (IndexError, ValueError):
        # Astropy 7 indexes the first sample after filtering. Diagnose an empty interval only on failure.
        if not numpy.isfinite(source_image_pixels).any():
            raise ValueError("Auto Stretch requires at least one finite pixel") from None
        raise
    if not (
        numpy.isfinite(zscale_minimum_value)
        and numpy.isfinite(zscale_maximum_value)
        and zscale_maximum_value > zscale_minimum_value
    ):
        raise ValueError("Auto Stretch cannot map a constant or invalid ZScale interval")
    stretched_image_pixels = numpy.empty_like(
        source_image_pixels, dtype=numpy.float32
    )
    ManualInterval(
        float(zscale_minimum_value), float(zscale_maximum_value)
    )(source_image_pixels, clip=True, out=stretched_image_pixels)
    AsinhStretch(a=_ASINH_TRANSITION_LEVEL)(
        stretched_image_pixels, clip=False, out=stretched_image_pixels
    )
    return stretched_image_pixels


def run_auto_stretch_node(node_execution_context: NodeExecutionContext) -> None:
    """Run automatic stretching and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = load_non_mosaic_image(node_execution_context, SOURCE_IMAGE_INPUT)
    stretched_image_pixels = stretch_auto_image(source_image_pixels)
    node_execution_context.software_environment_context.save_float32_result(
        stretched_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(AUTO_STRETCHED_IMAGE_OUTPUT),
    )


AUTO_STRETCH_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoAutoStretch",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(AUTO_STRETCHED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(),
    declared_component_descriptors=(AUTO_STRETCH_NODE_PREVIEW_COMPONENT,),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_auto_stretch_node,
)
