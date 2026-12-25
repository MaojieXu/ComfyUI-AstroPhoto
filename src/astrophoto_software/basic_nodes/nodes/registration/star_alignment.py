"""Register a FITS image on a fixed reference star grid."""

from collections.abc import Callable
from typing import Any, cast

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
REFERENCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "reference", port_display_label=node_locale_catalog.inputs.reference
)
ALIGNED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)
STAR_ALIGNMENT_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    REFERENCE_IMAGE_INPUT,
    ALIGNED_IMAGE_OUTPUT,
    default_preview_port=ALIGNED_IMAGE_OUTPUT,
)


def _calculate_masked_luminance(
    source_image_pixels: Float32ImageArray,
) -> numpy.ma.MaskedArray:
    """Calculate luminance while masking samples that contain missing values.

    Args:
        source_image_pixels: Float32 grayscale or channel-last RGB image samples.

    Returns:
        Masked Float32 luminance image where invalid pixels are excluded.
    """
    is_pixel_finite = numpy.isfinite(source_image_pixels)
    if source_image_pixels.ndim == 3:
        is_luminance_invalid = ~is_pixel_finite.all(axis=-1)
        luminance_pixel_values = numpy.mean(
            numpy.where(is_pixel_finite, source_image_pixels, 0.0),
            axis=-1,
            dtype=numpy.float64,
        )
    else:
        is_luminance_invalid = ~is_pixel_finite
        luminance_pixel_values = numpy.where(
            is_pixel_finite, source_image_pixels, 0.0
        )
    return numpy.ma.MaskedArray(
        numpy.asarray(luminance_pixel_values, dtype=numpy.float32),
        mask=is_luminance_invalid,
        copy=False,
    )


def register_image_to_reference(
    source_image_pixels: Float32ImageArray,
    reference_image_pixels: Float32ImageArray,
) -> Float32ImageArray:
    """Register a grayscale or RGB image on a reference star grid.

    Args:
        source_image_pixels: Float32 channel-first grayscale or RGB image to align.
        reference_image_pixels: Float32 channel-first grayscale or RGB reference image.

    Returns:
        Float32 aligned image samples matching the source shape.

    Raises:
        ValueError: Input dimensions do not match or star matching fails.
    """
    import astroalign

    if (
        source_image_pixels.ndim != reference_image_pixels.ndim
        or source_image_pixels.ndim not in (2, 3)
        or (
            source_image_pixels.ndim == 3
            and (
                source_image_pixels.shape[0] != 3
                or reference_image_pixels.shape[0] != 3
            )
        )
    ):
        raise ValueError(
            "Star Alignment needs matching grayscale or RGB images: "
            f"{source_image_pixels.shape} vs {reference_image_pixels.shape}"
        )
    moving_image_pixels = (
        numpy.moveaxis(source_image_pixels, 0, -1)
        if source_image_pixels.ndim == 3
        else source_image_pixels
    )
    fixed_image_pixels = (
        numpy.moveaxis(reference_image_pixels, 0, -1)
        if reference_image_pixels.ndim == 3
        else reference_image_pixels
    )
    moving_luminance_pixels = _calculate_masked_luminance(moving_image_pixels)
    fixed_luminance_pixels = _calculate_masked_luminance(fixed_image_pixels)
    find_transform_callback: Callable[..., tuple[Any, Any]] = cast(
        Callable[..., tuple[Any, Any]], astroalign.find_transform
    )
    apply_transform_callback: Callable[..., tuple[Any, Any]] = cast(
        Callable[..., tuple[Any, Any]], astroalign.apply_transform
    )
    try:
        star_pixel_transform, _ = find_transform_callback(
            moving_luminance_pixels, fixed_luminance_pixels
        )
    except (ValueError, astroalign.MaxIterError) as star_alignment_error:
        raise ValueError(
            f"Star Alignment failed matching stars: {star_alignment_error}"
        ) from star_alignment_error

    reference_luminance_pixels = fixed_luminance_pixels.data
    moving_channel_pixels = (
        (moving_image_pixels,)
        if source_image_pixels.ndim == 2
        else tuple(
            moving_image_pixels[..., rgb_channel_index]
            for rgb_channel_index in range(3)
        )
    )
    aligned_channel_pixels: list[Float32ImageArray] = []
    for source_channel_pixels in moving_channel_pixels:
        is_channel_finite = numpy.isfinite(source_channel_pixels)
        finite_channel_pixels = numpy.where(
            is_channel_finite, source_channel_pixels, 0.0
        ).astype(numpy.float32, copy=False)
        masked_channel_pixels = numpy.ma.MaskedArray(
            finite_channel_pixels,
            mask=~is_channel_finite,
            copy=False,
        )
        aligned_channel_plane, _ = apply_transform_callback(
            star_pixel_transform,
            masked_channel_pixels,
            reference_luminance_pixels,
            fill_value=float("nan"),
            propagate_mask=True,
        )
        aligned_channel_pixels.append(
            numpy.asarray(aligned_channel_plane, dtype=numpy.float32)
        )

    aligned_image_pixels = (
        numpy.stack(aligned_channel_pixels, axis=0)
        if source_image_pixels.ndim == 3
        else aligned_channel_pixels[0]
    )
    return aligned_image_pixels


def run_star_alignment_node(node_execution_context: NodeExecutionContext) -> None:
    """Run star alignment and publish the aligned image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    reference_image_pixels, reference_fits_header = (
        node_execution_context.software_environment_context.load_working_image(
            node_execution_context[REFERENCE_IMAGE_INPUT]
        )
    )
    validate_debayered_header(source_fits_header)
    validate_debayered_header(reference_fits_header)
    aligned_image_pixels = register_image_to_reference(
        source_image_pixels, reference_image_pixels
    )
    output_fits_header = node_execution_context.software_environment_context.create_grid_header(
        source_fits_header, reference_fits_header=reference_fits_header
    )
    node_execution_context.execution_checkpoint_callback()
    node_execution_context.software_environment_context.save_float32_result(
        aligned_image_pixels,
        output_fits_header,
        node_execution_context.get_output_path(ALIGNED_IMAGE_OUTPUT),
    )


STAR_ALIGNMENT_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoStarAlignmentV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT, REFERENCE_IMAGE_INPUT),
    declared_output_ports=(ALIGNED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(),
    declared_component_descriptors=(STAR_ALIGNMENT_NODE_PREVIEW_COMPONENT,),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_star_alignment_node,
)
