"""Register a FITS image on a fixed reference star grid."""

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

from ...environment import Float32ImageArray, has_rgb_planes, validate_debayered_header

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
        source_image_pixels: Float32 grayscale or channel-first RGB image samples.

    Returns:
        Masked Float32 luminance image where invalid pixels are excluded.
    """
    finite_sample_mask = numpy.isfinite(source_image_pixels)
    if source_image_pixels.ndim == 3:
        invalid_luminance_mask = ~finite_sample_mask.all(axis=0)
        luminance_pixel_values = numpy.mean(
            numpy.where(finite_sample_mask, source_image_pixels, 0.0), axis=0, dtype=numpy.float64
        )
    else:
        invalid_luminance_mask = ~finite_sample_mask
        luminance_pixel_values = numpy.where(finite_sample_mask, source_image_pixels, 0.0)
    return numpy.ma.MaskedArray(
        numpy.asarray(luminance_pixel_values, dtype=numpy.float32),
        mask=invalid_luminance_mask,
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
        Float32 samples on the reference grid with uncovered pixels set to NaN.

    Raises:
        ValueError: Input channel layouts differ, are unsupported, or star matching fails.
    """
    import astroalign

    is_monochrome_pair = source_image_pixels.ndim == reference_image_pixels.ndim == 2
    if not is_monochrome_pair and not (has_rgb_planes(source_image_pixels) and has_rgb_planes(reference_image_pixels)):
        raise ValueError(
            "Star Alignment needs matching grayscale or RGB images: "
            f"{source_image_pixels.shape} vs {reference_image_pixels.shape}"
        )
    moving_luminance_pixels = _calculate_masked_luminance(source_image_pixels)
    fixed_luminance_pixels = _calculate_masked_luminance(reference_image_pixels)
    try:
        star_pixel_transform, _ = astroalign.find_transform(moving_luminance_pixels, fixed_luminance_pixels)
    except (ValueError, astroalign.MaxIterError) as star_alignment_error:
        raise ValueError(
            f"Star Alignment failed matching stars: {star_alignment_error}"
        ) from star_alignment_error

    masked_source_planes = (
        (moving_luminance_pixels,)
        if is_monochrome_pair
        else (_calculate_masked_luminance(channel_image_pixels) for channel_image_pixels in source_image_pixels)
    )
    aligned_channel_pixels: list[Float32ImageArray] = []
    for masked_channel_pixels in masked_source_planes:
        aligned_channel_plane, _ = astroalign.apply_transform(
            star_pixel_transform,
            masked_channel_pixels,
            fixed_luminance_pixels.data,
            fill_value=float("nan"),
            propagate_mask=True,
        )
        aligned_channel_pixels.append(
            numpy.asarray(aligned_channel_plane, dtype=numpy.float32)
        )

    return aligned_channel_pixels[0] if is_monochrome_pair else numpy.stack(aligned_channel_pixels, axis=0)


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
