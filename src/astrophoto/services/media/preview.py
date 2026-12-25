"""Display-only 8-bit frames. Never use this lossy path for scientific pixels."""

from typing import BinaryIO

import numpy
from astropy.io import fits

from ...core.config.preferences import RuntimePreviewSettings
from .pixels import PixelFrameBuffer


def _collect_pixel_indices(source_length_pixels: int, target_length_pixels: int) -> numpy.ndarray:
    """Return centered source indices for one preview sampling axis."""
    return ((numpy.arange(target_length_pixels) + 0.5) * (source_length_pixels / target_length_pixels)).astype(numpy.intp)


def _collect_preview_pixels(
    source_pixel_array: numpy.ndarray,
    preview_edge_limit_pixels: int,
) -> numpy.ndarray:
    """Downsample one image with bounded finite-pixel area averaging.

    Args:
        source_pixel_array: Channel-first image samples to preview.
        preview_edge_limit_pixels: Maximum sampled edge length in pixels.

    Returns:
        A float64 preview array with channels in the final axis.
    """
    if source_pixel_array.ndim == 3:
        source_pixel_array = source_pixel_array[:3] if source_pixel_array.shape[0] >= 3 else source_pixel_array[0]
    if source_pixel_array.ndim not in (2, 3) or not source_pixel_array.size:
        raise ValueError("Unsupported primary image")
    image_height_pixels, image_width_pixels = source_pixel_array.shape[-2:]
    if preview_edge_limit_pixels == 0 or preview_edge_limit_pixels >= max(image_height_pixels, image_width_pixels):
        full_preview_pixels = source_pixel_array.astype(numpy.float64)
        return numpy.moveaxis(full_preview_pixels, 0, -1) if full_preview_pixels.ndim == 3 else full_preview_pixels
    preview_scale_factor = min(
        1.0,
        preview_edge_limit_pixels / max(image_height_pixels, image_width_pixels),
    )
    output_height_pixels = max(1, round(image_height_pixels * preview_scale_factor))
    output_width_pixels = max(1, round(image_width_pixels * preview_scale_factor))
    # Sample up to four locations per output pixel; never cast the entire sensor buffer.
    sample_vertical_count = min(2, image_height_pixels // output_height_pixels)
    sample_horizontal_count = min(2, image_width_pixels // output_width_pixels)
    row_sample_indices = _collect_pixel_indices(
        image_height_pixels,
        output_height_pixels * sample_vertical_count,
    )
    column_sample_indices = _collect_pixel_indices(
        image_width_pixels,
        output_width_pixels * sample_horizontal_count,
    )
    sampled_pixel_blocks = source_pixel_array[
        ...,
        row_sample_indices[:, None],
        column_sample_indices,
    ].astype(numpy.float64)
    if sample_vertical_count * sample_horizontal_count > 1:
        sampled_pixel_blocks = sampled_pixel_blocks.reshape(
            *sampled_pixel_blocks.shape[:-2],
            output_height_pixels,
            sample_vertical_count,
            output_width_pixels,
            sample_horizontal_count,
        )
        valid_pixel_mask = numpy.isfinite(sampled_pixel_blocks)
        valid_pixel_counts = valid_pixel_mask.sum(axis=(-1, -3))
        finite_value_sum = sampled_pixel_blocks.sum(
            axis=(-1, -3),
            where=valid_pixel_mask,
        )
        sampled_pixel_blocks = numpy.divide(
            finite_value_sum,
            valid_pixel_counts,
            out=numpy.full_like(finite_value_sum, numpy.nan),
            where=valid_pixel_counts > 0,
        )
    if sampled_pixel_blocks.ndim == 3:
        return numpy.moveaxis(sampled_pixel_blocks, 0, -1)
    return sampled_pixel_blocks


def _stretch_preview_pixels(
    image_pixel_array: numpy.ndarray,
    runtime_preview_settings: RuntimePreviewSettings,
) -> numpy.ndarray:
    """Apply a lossy display-only percentile and inverse-hyperbolic stretch.

    Args:
        image_pixel_array: Float preview image to stretch in place.
        runtime_preview_settings: Current percentile and stretch preferences.

    Returns:
        Unsigned eight-bit display pixels.
    """
    finite_pixel_mask = numpy.isfinite(image_pixel_array)
    finite_pixel_values = image_pixel_array[finite_pixel_mask]
    if not finite_pixel_values.size:
        raise ValueError("No finite pixels")
    lower_percentile_value, upper_percentile_value = numpy.percentile(
        finite_pixel_values,
        runtime_preview_settings.preview_intensity_percentiles,
    )
    if upper_percentile_value <= lower_percentile_value:
        lower_percentile_value = finite_pixel_values.min()
        upper_percentile_value = finite_pixel_values.max()
    if upper_percentile_value <= lower_percentile_value:
        return numpy.zeros(image_pixel_array.shape, dtype=numpy.uint8)
    image_pixel_array[~finite_pixel_mask] = lower_percentile_value
    image_pixel_array -= lower_percentile_value
    image_pixel_array /= upper_percentile_value - lower_percentile_value
    numpy.clip(image_pixel_array, 0, 1, out=image_pixel_array)
    image_pixel_array *= runtime_preview_settings.preview_asinh_stretch_factor
    numpy.arcsinh(image_pixel_array, out=image_pixel_array)
    image_pixel_array *= 255 / numpy.arcsinh(runtime_preview_settings.preview_asinh_stretch_factor)
    return numpy.rint(image_pixel_array).astype(numpy.uint8)


def render_matrix_preview(
    source_stream_handle: BinaryIO,
    runtime_preview_settings: RuntimePreviewSettings,
) -> PixelFrameBuffer:
    """Render one stored native matrix into a compact display frame.

    Args:
        source_stream_handle: Binary stream containing one validated matrix.
        runtime_preview_settings: Current preview size and stretch settings.

    Returns:
        Packed eight-bit display pixels.
    """
    from .decoding.matrix import load_image_matrix

    image_pixel_array = _collect_preview_pixels(
        load_image_matrix(source_stream_handle)[0].transpose(2, 0, 1),
        runtime_preview_settings.preview_edge_limit_pixels,
    )
    stretched_preview_pixels = _stretch_preview_pixels(
        image_pixel_array,
        runtime_preview_settings,
    )
    image_height_pixels, image_width_pixels = stretched_preview_pixels.shape[:2]
    image_channel_count = 3 if stretched_preview_pixels.ndim == 3 else 1
    return PixelFrameBuffer(
        image_width_pixels,
        image_height_pixels,
        image_channel_count,
        stretched_preview_pixels.tobytes(),
    )


def render_asset_preview(
    source_stream_handle: BinaryIO,
    runtime_preview_settings: RuntimePreviewSettings,
) -> PixelFrameBuffer:
    """Render one managed FITS stream into a packed display frame.

    Args:
        source_stream_handle: Caller-owned FITS stream positioned at the primary HDU.
        runtime_preview_settings: Current preview size and stretch settings.

    Returns:
        Packed eight-bit display pixels without modifying the caller's stream.
    """
    # A common positive linear scale and offset cancel in percentile normalization.
    # Read raw values to avoid materializing unsigned or scaled FITS arrays.
    fits_hdu_list = fits.open(source_stream_handle, memmap=True, do_not_scale_image_data=True)
    try:
        primary_fits_hdu = fits_hdu_list[0]
        image_pixel_array = _collect_preview_pixels(
            primary_fits_hdu.data,
            runtime_preview_settings.preview_edge_limit_pixels,
        )
        if primary_fits_hdu.header.get("BSCALE", 1) < 0:
            image_pixel_array *= -1
        del primary_fits_hdu.data
    finally:
        fits_hdu_list.close(closed=False)
    stretched_preview_pixels = _stretch_preview_pixels(
        image_pixel_array,
        runtime_preview_settings,
    )
    image_height_pixels, image_width_pixels = stretched_preview_pixels.shape[:2]
    image_channel_count = 3 if stretched_preview_pixels.ndim == 3 else 1
    return PixelFrameBuffer(
        image_width_pixels,
        image_height_pixels,
        image_channel_count,
        stretched_preview_pixels.tobytes(),
    )
