"""Balance RGB channels to positive reference medians relative to green."""

import numpy
from photutils.background import MedianBackground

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
    neutral_reference_rectangle: tuple[int, int, int, int] | None,
) -> Float32ImageArray:
    """Scale RGB channels to balance positive reference medians relative to green.

    Args:
        source_image_pixels: Float32 RGB image samples to balance.
        neutral_reference_rectangle: Neutral reference in display coordinates as left, top, width, and height.

    Returns:
        Float32 RGB image samples with channel balance applied.

    Raises:
        ValueError: The input is not RGB, the reference is missing or outside the image, or reference medians are unusable.
    """
    if source_image_pixels.ndim != 3 or source_image_pixels.shape[0] != 3:
        raise ValueError(f"White Balance requires an RGB image, received {source_image_pixels.shape}")
    if neutral_reference_rectangle is None:
        raise ValueError("White Balance requires a neutral reference region")
    (
        reference_left_pixels,
        reference_top_pixels,
        reference_width_pixels,
        reference_height_pixels,
    ) = neutral_reference_rectangle
    image_height_pixels, image_width_pixels = source_image_pixels.shape[-2:]
    if (
        reference_left_pixels < 0
        or reference_top_pixels < 0
        or reference_width_pixels <= 0
        or reference_height_pixels <= 0
        or reference_left_pixels + reference_width_pixels > image_width_pixels
        or reference_top_pixels + reference_height_pixels > image_height_pixels
    ):
        raise ValueError(
            f"White Balance neutral reference {neutral_reference_rectangle} is outside the image"
        )
    reference_channel_pixels = source_image_pixels[
        :,
        reference_top_pixels : reference_top_pixels + reference_height_pixels,
        reference_left_pixels : reference_left_pixels + reference_width_pixels,
    ]
    median_background_estimator = MedianBackground()
    channel_reference_medians = numpy.asarray(
        [
            median_background_estimator(
                numpy.ma.masked_invalid(reference_channel_plane)
            )
            for reference_channel_plane in reference_channel_pixels
        ],
        dtype=numpy.float64,
    )
    if not numpy.isfinite(channel_reference_medians).all() or numpy.any(
        channel_reference_medians <= 0
    ):
        raise ValueError("White Balance requires positive robust medians for every reference channel")
    channel_balance_factors = numpy.asarray(
        (
            channel_reference_medians[1] / channel_reference_medians[0],
            1.0,
            channel_reference_medians[1] / channel_reference_medians[2],
        ),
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
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    display_reference_region = translate_display_rectangle(
        node_execution_context[NEUTRAL_REFERENCE_REGION_PARAMETER],
        source_image_pixels.shape[-2],
        source_fits_header,
    )
    balanced_image_pixels = normalize_rgb_channel_levels(
        source_image_pixels, display_reference_region
    )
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
