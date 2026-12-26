"""Balance RGB channels to positive reference medians relative to green."""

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
from .regions import measure_rgb_region_medians

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
NEUTRAL_REFERENCE_REGION_PARAMETER = NodeParameterDescriptor.create_rectangle_parameter(
    "neutral_reference",
    localized_help_record=node_locale_catalog.parameters.neutral_reference,
    relative_input_port=SOURCE_IMAGE_INPUT,
)
WHITE_BALANCED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)
WHITE_BALANCE_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    WHITE_BALANCED_IMAGE_OUTPUT,
    default_preview_port=SOURCE_IMAGE_INPUT,
)


def normalize_rgb_channel_levels(
    source_image_pixels: Float32ImageArray,
    storage_reference_rectangle: RectangleGeometryValue | None,
) -> Float32ImageArray:
    """Scale RGB channels to balance positive reference medians relative to green.

    Args:
        source_image_pixels: Float32 RGB image samples to balance.
        storage_reference_rectangle: Neutral reference in stored pixels as left, top, width, and height.

    Returns:
        Float32 RGB image samples with channel balance applied.

    Raises:
        ValueError: The input is not RGB, the reference is missing or outside the image, or reference medians are unusable.
    """
    if not has_rgb_planes(source_image_pixels):
        raise ValueError(f"White Balance requires an RGB image, received {source_image_pixels.shape}")
    if storage_reference_rectangle is None:
        raise ValueError("White Balance requires a neutral reference region")
    channel_reference_medians = measure_rgb_region_medians(
        source_image_pixels, storage_reference_rectangle, region_error_label="White Balance neutral reference"
    )
    if not numpy.isfinite(channel_reference_medians).all() or numpy.any(channel_reference_medians <= 0):
        raise ValueError("White Balance requires positive robust medians for every reference channel")
    red_reference_median, green_reference_median, blue_reference_median = channel_reference_medians
    channel_balance_factors = numpy.asarray(
        (green_reference_median / red_reference_median, 1.0, green_reference_median / blue_reference_median),
        dtype=numpy.float32,
    )
    return numpy.asarray(
        source_image_pixels * channel_balance_factors[:, None, None],
        dtype=numpy.float32,
    )


def run_white_balance_node(node_execution_context: NodeExecutionContext) -> None:
    """Run white balance and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = load_non_mosaic_image(node_execution_context, SOURCE_IMAGE_INPUT)
    storage_reference_rectangle = translate_display_rectangle(
        node_execution_context[NEUTRAL_REFERENCE_REGION_PARAMETER],
        source_image_pixels.shape[-2],
        source_fits_header,
    )
    balanced_image_pixels = normalize_rgb_channel_levels(source_image_pixels, storage_reference_rectangle)
    node_execution_context.execution_checkpoint_callback()
    node_execution_context.software_environment_context.save_float32_result(
        balanced_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(WHITE_BALANCED_IMAGE_OUTPUT),
    )


WHITE_BALANCE_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoWhiteBalance",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(WHITE_BALANCED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(NEUTRAL_REFERENCE_REGION_PARAMETER,),
    declared_component_descriptors=(
        WHITE_BALANCE_NODE_PREVIEW_COMPONENT,
        RectangleSelectorControl(
            WHITE_BALANCE_NODE_PREVIEW_COMPONENT,
            NEUTRAL_REFERENCE_REGION_PARAMETER,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(
        SOURCE_IMAGE_INPUT, has_size_matching_requirement=True
    ),
    execution_backend_callback=run_white_balance_node,
)
