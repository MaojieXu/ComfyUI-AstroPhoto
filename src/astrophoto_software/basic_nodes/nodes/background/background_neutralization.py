"""Neutralize RGB sky levels to the median of their channel medians."""

import numpy

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    RectangleGeometryValue,
    RectangleSelectorControl,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray, has_rgb_planes, load_non_mosaic_image, translate_display_rectangle
from ..color_calibration.regions import measure_rgb_region_medians

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
SKY_REGION_PARAMETER = NodeParameterDescriptor.create_rectangle_parameter(
    "sky_region",
    localized_help_record=node_locale_catalog.parameters.sky_region,
    relative_input_port=SOURCE_IMAGE_INPUT,
)
NEUTRALIZED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)
NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    NEUTRALIZED_IMAGE_OUTPUT,
    default_preview_port=SOURCE_IMAGE_INPUT,
)


def normalize_rgb_background_levels(
    source_image_pixels: Float32ImageArray,
    storage_sky_rectangle: RectangleGeometryValue | None,
) -> Float32ImageArray:
    """Move the median of RGB channel sky levels to their middle channel value.

    Args:
        source_image_pixels: Float32 RGB image samples.
        storage_sky_rectangle: Sky selection in stored pixels as left, top, width, and height.

    Returns:
        Neutralized RGB image samples as a float32 array.

    Raises:
        ValueError: The image is not RGB, the sky selection is missing or outside the image, or a channel median is non-finite.
    """
    if not has_rgb_planes(source_image_pixels):
        raise ValueError(f"Background Neutralization requires an RGB image, received {source_image_pixels.shape}")
    if storage_sky_rectangle is None:
        raise ValueError("Background Neutralization requires a sky region")
    channel_median_levels = measure_rgb_region_medians(
        source_image_pixels, storage_sky_rectangle, region_error_label="Background Neutralization sky region"
    )
    if not numpy.isfinite(channel_median_levels).all():
        raise ValueError("Background Neutralization requires a finite median in every channel")
    target_median_level = numpy.median(channel_median_levels)
    channel_median_offsets = numpy.asarray(target_median_level - channel_median_levels, dtype=numpy.float32)
    return numpy.asarray(
        source_image_pixels + channel_median_offsets[:, None, None],
        dtype=numpy.float32,
    )


def run_background_neutralization_node(node_execution_context: NodeExecutionContext) -> None:
    """Execute background neutralization and publish the corrected RGB image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = load_non_mosaic_image(node_execution_context, SOURCE_IMAGE_INPUT)
    storage_sky_rectangle = translate_display_rectangle(
        node_execution_context[SKY_REGION_PARAMETER],
        source_image_pixels.shape[-2],
        source_fits_header,
    )
    neutralized_result_image = normalize_rgb_background_levels(source_image_pixels, storage_sky_rectangle)
    node_execution_context.execution_checkpoint_callback()
    node_execution_context.software_environment_context.save_float32_result(
        neutralized_result_image,
        source_fits_header,
        node_execution_context.get_output_path(NEUTRALIZED_IMAGE_OUTPUT),
    )


BACKGROUND_NEUTRALIZATION_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoBackgroundNeutralizationV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(NEUTRALIZED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(SKY_REGION_PARAMETER,),
    declared_component_descriptors=(
        NODE_PREVIEW_COMPONENT,
        RectangleSelectorControl(NODE_PREVIEW_COMPONENT, SKY_REGION_PARAMETER),
    ),
    batch_execution_policy=BatchExecutionPolicy(
        SOURCE_IMAGE_INPUT, has_size_matching_requirement=True
    ),
    execution_backend_callback=run_background_neutralization_node,
)
