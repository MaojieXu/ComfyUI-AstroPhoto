"""Estimate and subtract a per-plane photutils background model."""

import numpy
from photutils.background import Background2D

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

from ...environment import Float32ImageArray, validate_debayered_header

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
BACKGROUND_BOX_SIZE_PIXEL_PARAMETER = NodeParameterDescriptor.create_integer_parameter(
    "box_size",
    localized_help_record=node_locale_catalog.parameters.box_size,
    default_parameter_value=128,
    minimum_allowed_value=16,
    maximum_allowed_value=512,
    parameter_step_increment=16,
)
BACKGROUND_SUBTRACTED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)
ESTIMATED_BACKGROUND_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "background", port_display_label=node_locale_catalog.outputs.background
)
NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    BACKGROUND_SUBTRACTED_IMAGE_OUTPUT,
    ESTIMATED_BACKGROUND_IMAGE_OUTPUT,
    default_preview_port=BACKGROUND_SUBTRACTED_IMAGE_OUTPUT,
)


def _estimate_background_plane(source_image_plane: Float32ImageArray, pixel_box_dimensions: tuple[int, int]) -> Float32ImageArray:
    """Estimate one background plane while ignoring non-finite samples.

    Args:
        source_image_plane: Float32 two-dimensional image plane to analyze.
        pixel_box_dimensions: Background analysis box height and width in pixels.

    Returns:
        Estimated background samples matching the source plane shape.
    """
    estimated_background_model = Background2D(
        source_image_plane,
        box_size=pixel_box_dimensions,
        mask=~numpy.isfinite(source_image_plane),
    )
    return numpy.asarray(estimated_background_model.background, dtype=numpy.float32)


def compute_background_subtraction(
    source_image_pixels: Float32ImageArray,
    pixel_box_limit_pixels: int = 128,
) -> tuple[Float32ImageArray, Float32ImageArray]:
    """Estimate and subtract a per-plane background model from an image.

    Args:
        source_image_pixels: Float32 grayscale or RGB image samples.
        pixel_box_limit_pixels: Maximum background analysis box dimension in pixels.

    Returns:
        Background-subtracted image and estimated background image as float32 arrays.

    Raises:
        ValueError: The image is neither grayscale nor RGB, or the box limit is not positive.
    """
    if source_image_pixels.ndim == 2:
        source_image_planes = source_image_pixels[None, ...]
    elif source_image_pixels.ndim == 3 and source_image_pixels.shape[0] == 3:
        source_image_planes = source_image_pixels
    else:
        raise ValueError(f"Background Extraction requires a grayscale or RGB image, received {source_image_pixels.shape}")
    if pixel_box_limit_pixels < 1:
        raise ValueError("Background Extraction box size must be positive")
    image_height_pixels, image_width_pixels = source_image_pixels.shape[-2:]
    background_box_dimensions = (
        min(image_height_pixels, pixel_box_limit_pixels),
        min(image_width_pixels, pixel_box_limit_pixels),
    )
    estimated_background_image = numpy.empty_like(source_image_pixels, dtype=numpy.float32)
    background_model_planes = (
        estimated_background_image[None, ...] if source_image_pixels.ndim == 2 else estimated_background_image
    )
    for source_image_plane, background_model_plane in zip(
        source_image_planes,
        background_model_planes,
        strict=True,
    ):
        background_model_plane[...] = _estimate_background_plane(source_image_plane, background_box_dimensions)
    background_subtracted_image = numpy.asarray(
        source_image_pixels - estimated_background_image,
        dtype=numpy.float32,
    )
    return background_subtracted_image, estimated_background_image


def run_background_extraction_node(node_execution_context: NodeExecutionContext) -> None:
    """Execute background extraction and publish both generated image outputs.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    background_subtracted_image, estimated_background_image = compute_background_subtraction(
        source_image_pixels,
        node_execution_context[BACKGROUND_BOX_SIZE_PIXEL_PARAMETER],
    )
    node_execution_context.execution_checkpoint_callback()
    node_execution_context.software_environment_context.save_float32_result(
        background_subtracted_image,
        source_fits_header.copy(),
        node_execution_context.get_output_path(BACKGROUND_SUBTRACTED_IMAGE_OUTPUT),
    )
    node_execution_context.software_environment_context.save_float32_result(
        estimated_background_image,
        source_fits_header.copy(),
        node_execution_context.get_output_path(ESTIMATED_BACKGROUND_IMAGE_OUTPUT),
    )


BACKGROUND_EXTRACTION_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoBackgroundExtractionV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(BACKGROUND_SUBTRACTED_IMAGE_OUTPUT, ESTIMATED_BACKGROUND_IMAGE_OUTPUT),
    declared_parameter_descriptors=(BACKGROUND_BOX_SIZE_PIXEL_PARAMETER,),
    declared_component_descriptors=(
        SliderControlComponent(BACKGROUND_BOX_SIZE_PIXEL_PARAMETER),
        NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(
        SOURCE_IMAGE_INPUT, has_size_matching_requirement=True
    ),
    execution_backend_callback=run_background_extraction_node,
)
