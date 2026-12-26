"""Display-only 8-bit frames. Never use this lossy path for scientific pixels."""

from typing import BinaryIO

import numpy
from astropy.io import fits
from numpy.typing import NDArray

from ...core.config.preferences import RuntimePreviewSettings
from .pixels import PixelFrameBuffer

_MAX_SAMPLES_PER_AXIS = 2
_MAX_DISPLAY_LEVEL = numpy.iinfo(numpy.uint8).max


def _compute_sample_indices(source_length_pixels: int, axis_sample_count: int) -> NDArray[numpy.intp]:
    """Return centered source indices for one preview sampling axis."""
    return ((numpy.arange(axis_sample_count) + 0.5) * (source_length_pixels / axis_sample_count)).astype(numpy.intp)


def _collect_preview_pixels(
    source_pixel_array: NDArray[numpy.generic],
    preview_edge_limit_pixels: int,
) -> NDArray[numpy.float64]:
    """Sample a grayscale or channel-first image and average finite values per block.

    Args:
        source_pixel_array: Raw image planes. Keep RGB when available or the first plane otherwise.
        preview_edge_limit_pixels: Maximum sampled edge length in pixels, or zero for full size.

    Returns:
        A writable float64 copy in HW or HWC order, independent of the input file.
    """
    if source_pixel_array.ndim == 3:
        source_pixel_array = source_pixel_array[:3] if source_pixel_array.shape[0] >= 3 else source_pixel_array[0]
    if source_pixel_array.ndim not in (2, 3) or not source_pixel_array.size:
        raise ValueError("Unsupported primary image")
    image_height_pixels, image_width_pixels = source_pixel_array.shape[-2:]
    longest_edge_pixels = max(image_height_pixels, image_width_pixels)
    if preview_edge_limit_pixels == 0 or preview_edge_limit_pixels >= longest_edge_pixels:
        full_preview_pixels = source_pixel_array.astype(numpy.float64)
        return numpy.moveaxis(full_preview_pixels, 0, -1) if full_preview_pixels.ndim == 3 else full_preview_pixels
    preview_scale_factor = preview_edge_limit_pixels / longest_edge_pixels
    output_height_pixels = max(1, round(image_height_pixels * preview_scale_factor))
    output_width_pixels = max(1, round(image_width_pixels * preview_scale_factor))
    # Bound the number of sensor samples converted to float64 per output pixel.
    vertical_sample_count = min(_MAX_SAMPLES_PER_AXIS, image_height_pixels // output_height_pixels)
    horizontal_sample_count = min(_MAX_SAMPLES_PER_AXIS, image_width_pixels // output_width_pixels)
    row_sample_indices = _compute_sample_indices(
        image_height_pixels,
        output_height_pixels * vertical_sample_count,
    )
    column_sample_indices = _compute_sample_indices(
        image_width_pixels,
        output_width_pixels * horizontal_sample_count,
    )
    sampled_pixel_blocks = source_pixel_array[
        ...,
        row_sample_indices[:, None],
        column_sample_indices,
    ].astype(numpy.float64)
    if vertical_sample_count * horizontal_sample_count > 1:
        sampled_pixel_blocks = sampled_pixel_blocks.reshape(
            *sampled_pixel_blocks.shape[:-2],
            output_height_pixels,
            vertical_sample_count,
            output_width_pixels,
            horizontal_sample_count,
        )
        block_sample_axes = (-1, -3)
        finite_sample_mask = numpy.isfinite(sampled_pixel_blocks)
        finite_sample_counts = finite_sample_mask.sum(axis=block_sample_axes)
        finite_sample_sums = sampled_pixel_blocks.sum(
            axis=block_sample_axes,
            where=finite_sample_mask,
        )
        sampled_pixel_blocks = numpy.divide(
            finite_sample_sums,
            finite_sample_counts,
            out=numpy.full_like(finite_sample_sums, numpy.nan),
            where=finite_sample_counts > 0,
        )
    if sampled_pixel_blocks.ndim == 3:
        return numpy.moveaxis(sampled_pixel_blocks, 0, -1)
    return sampled_pixel_blocks


def _stretch_preview_pixels(
    preview_pixel_array: NDArray[numpy.float64],
    runtime_preview_settings: RuntimePreviewSettings,
) -> NDArray[numpy.uint8]:
    """Apply a lossy display-only percentile and inverse-hyperbolic stretch.

    Args:
        preview_pixel_array: Private working samples that may be stretched in place.
        runtime_preview_settings: Current percentile and stretch preferences.

    Returns:
        Unsigned eight-bit display pixels.
    """
    finite_pixel_mask = numpy.isfinite(preview_pixel_array)
    finite_pixel_values = preview_pixel_array[finite_pixel_mask]
    if not finite_pixel_values.size:
        raise ValueError("No finite pixels")
    display_black_level, display_white_level = numpy.percentile(
        finite_pixel_values,
        runtime_preview_settings.preview_intensity_percentiles,
    )
    if display_white_level <= display_black_level:
        display_black_level = finite_pixel_values.min()
        display_white_level = finite_pixel_values.max()
        if display_white_level <= display_black_level:
            return numpy.zeros(preview_pixel_array.shape, dtype=numpy.uint8)
    preview_pixel_array[~finite_pixel_mask] = display_black_level
    preview_pixel_array -= display_black_level
    preview_pixel_array /= display_white_level - display_black_level
    numpy.clip(preview_pixel_array, 0, 1, out=preview_pixel_array)
    display_stretch_factor = runtime_preview_settings.preview_asinh_stretch_factor
    preview_pixel_array *= display_stretch_factor
    numpy.arcsinh(preview_pixel_array, out=preview_pixel_array)
    preview_pixel_array *= _MAX_DISPLAY_LEVEL / numpy.arcsinh(display_stretch_factor)
    return numpy.rint(preview_pixel_array).astype(numpy.uint8)


def _render_preview_frame(
    preview_pixel_array: NDArray[numpy.float64], runtime_preview_settings: RuntimePreviewSettings
) -> PixelFrameBuffer:
    """Stretch the private sample buffer and pack its grayscale or RGB rows.

    Args:
        preview_pixel_array: Writable samples independent of the source stream.
        runtime_preview_settings: Current display stretch parameters.
    """
    stretched_preview_pixels = _stretch_preview_pixels(preview_pixel_array, runtime_preview_settings)
    image_height_pixels, image_width_pixels = stretched_preview_pixels.shape[:2]
    return PixelFrameBuffer(
        image_width_pixels,
        image_height_pixels,
        3 if stretched_preview_pixels.ndim == 3 else 1,
        stretched_preview_pixels.tobytes(),
    )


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

    preview_pixel_array = _collect_preview_pixels(
        load_image_matrix(source_stream_handle)[0].transpose(2, 0, 1),
        runtime_preview_settings.preview_edge_limit_pixels,
    )
    return _render_preview_frame(preview_pixel_array, runtime_preview_settings)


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
        preview_pixel_array = _collect_preview_pixels(
            primary_fits_hdu.data,
            runtime_preview_settings.preview_edge_limit_pixels,
        )
        if primary_fits_hdu.header.get("BSCALE", 1) < 0:
            preview_pixel_array *= -1
        del primary_fits_hdu.data
    finally:
        fits_hdu_list.close(closed=False)
    return _render_preview_frame(preview_pixel_array, runtime_preview_settings)
