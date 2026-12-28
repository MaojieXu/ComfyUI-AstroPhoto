"""Render globally aligned byte overviews and tiles of a leased result."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from math import isfinite
from pathlib import Path

import numpy
from PIL import Image

from ...media.pixels import PixelFrameBuffer
from ..working_fits import FitsHeaderAlias, FitsSampleScaleProcessor, build_fits_sample_scale
from .frames import (
    OpenedPreviewImageAlias,
    PublishedMatrixFrameRecord,
    open_display_frame,
    resolve_default_display_bounds,
)
from .stretch import (
    LINEAR_CHANNEL_STRETCH,
    STRONG_STRETCH_TARGET,
    ChannelStretchParameters,
    PixelArrayAlias,
    calculate_channel_statistics,
    render_preview_panel,
)

PREVIEW_STRETCH_TARGETS = {"normal": 0.25, "strong": STRONG_STRETCH_TARGET}
_OVERVIEW_PARALLEL_MIN_SAMPLES = 8_000_000
_OVERVIEW_BAND_ROWS = 256


def _read_image_shape(opened_preview_image: OpenedPreviewImageAlias) -> tuple[int, ...]:
    """Return the pixel-grid shape of an opened FITS image or borrowed matrix.

    Args:
        opened_preview_image: Opened FITS image or borrowed matrix frame.

    Returns:
        Shape tuple for the image grid and optional channel axis.
    """
    if isinstance(opened_preview_image, PublishedMatrixFrameRecord):
        return opened_preview_image.matrix_pixel_shape
    return opened_preview_image.shape


def _read_fits_header(opened_preview_image: OpenedPreviewImageAlias) -> FitsHeaderAlias:
    """Return header values from an opened FITS image or borrowed matrix.

    Args:
        opened_preview_image: Opened FITS image or borrowed matrix frame.

    Returns:
        FITS header mapping used for scaling and orientation.
    """
    if isinstance(opened_preview_image, PublishedMatrixFrameRecord):
        return opened_preview_image.fits_header_values
    return opened_preview_image.header


def _resolve_display_sample_scale(
    fits_header_values: FitsHeaderAlias,
    display_value_bounds: tuple[float, float] | None,
) -> FitsSampleScaleProcessor:
    """Resolve the conversion from stored samples to preview display values.

    Args:
        fits_header_values: FITS header carrying stored integer scaling metadata.
        display_value_bounds: Optional explicit black and white display values.

    Returns:
        Sample scale mapping stored values to the display domain.
    """
    minimum_display_value, maximum_display_value = display_value_bounds or resolve_default_display_bounds(fits_header_values)
    display_bound_span = maximum_display_value - minimum_display_value
    if not isfinite(display_bound_span) or display_bound_span <= 0:
        raise ValueError("Preview display range must have a finite positive span")
    return build_fits_sample_scale(
        fits_header_values,
        minimum_display_value=minimum_display_value,
        sample_value_divisor=display_bound_span,
    )


def _resolve_image_channel_count(source_pixel_shape: tuple[int, ...]) -> int:
    """Return the number of channels encoded by an opened image shape."""
    return 3 if len(source_pixel_shape) == 3 else 1


def _read_pixel_planes(opened_preview_image: OpenedPreviewImageAlias) -> PixelArrayAlias:
    """Read opened image data as channel-first pixel planes.

    Args:
        opened_preview_image: Opened FITS image or borrowed matrix frame.

    Returns:
        Channel-first view over the image pixels.
    """
    source_pixel_planes = (
        opened_preview_image.published_matrix_pixels
        if isinstance(opened_preview_image, PublishedMatrixFrameRecord)
        else opened_preview_image.data
    )
    return source_pixel_planes if source_pixel_planes.ndim == 3 else source_pixel_planes[None, ...]


def _resolve_channel_curves(
    opened_preview_image: OpenedPreviewImageAlias,
    display_sample_scale: FitsSampleScaleProcessor,
    is_channel_linked: bool,
    target_midtone_level: float | None,
    *,
    source_pixel_planes: PixelArrayAlias | None = None,
) -> tuple[ChannelStretchParameters, ...]:
    """Resolve shared or per-channel display curves for one image.

    Args:
        opened_preview_image: Opened FITS image or borrowed matrix frame.
        display_sample_scale: Conversion from stored samples to display values.
        is_channel_linked: Whether all channels share one curve.
        target_midtone_level: Requested nonlinear midpoint level.
        source_pixel_planes: Already borrowed full-resolution planes, if the caller needs them for rendering.

    Returns:
        Cached or newly calculated channel curves.
    """
    if target_midtone_level is None:
        return (LINEAR_CHANNEL_STRETCH,)

    def calculate_display_curves() -> tuple[ChannelStretchParameters, ...]:
        """Sample the full image on a curve cache miss, even for a cropped view."""
        return calculate_channel_statistics(
            source_pixel_planes if source_pixel_planes is not None else _read_pixel_planes(opened_preview_image),
            display_sample_scale,
            is_channel_linked,
            target_midtone_level,
        )

    if isinstance(opened_preview_image, PublishedMatrixFrameRecord) and opened_preview_image.display_pixel_cache:
        return opened_preview_image.display_pixel_cache.get_or_compute_curve(
            (
                opened_preview_image.result_publication_generation,
                opened_preview_image.output_port_identifier,
                display_sample_scale,
                is_channel_linked,
                target_midtone_level,
            ),
            calculate_display_curves,
        )
    return calculate_display_curves()


def _resolve_baseline_stretches(
    baseline_frame_or_path: Path | PublishedMatrixFrameRecord,
    image_channel_count: int,
    display_value_bounds: tuple[float, float] | None,
    is_channel_linked: bool,
    target_midtone_level: float | None,
) -> tuple[tuple[ChannelStretchParameters, ...] | None, bool]:
    """Resolve baseline display curves and detect an independent channel layout.

    Args:
        baseline_frame_or_path: Borrowed matrix frame or baseline FITS path.
        image_channel_count: Channel count of the current image.
        display_value_bounds: Optional explicit baseline display bounds.
        is_channel_linked: Whether all channels share one curve.
        target_midtone_level: Requested nonlinear midpoint level.

    Returns:
        Optional baseline curves and whether the baseline channels differ.
    """
    with open_display_frame(baseline_frame_or_path) as opened_baseline_image:
        if _resolve_image_channel_count(_read_image_shape(opened_baseline_image)) != image_channel_count:
            return None, True
        if target_midtone_level is None:
            return (LINEAR_CHANNEL_STRETCH,), False
        baseline_sample_scale = _resolve_display_sample_scale(_read_fits_header(opened_baseline_image), display_value_bounds)
        return (
            _resolve_channel_curves(opened_baseline_image, baseline_sample_scale, is_channel_linked, target_midtone_level),
            False,
        )


def _render_box_overview(
    source_pixel_values: PixelArrayAlias,
    target_width_pixels: int,
    target_height_pixels: int,
    *,
    resize_worker_count: int,
) -> PixelArrayAlias:
    """Keep BOX's horizontal then vertical rounding, with no vertical strip seams.

    Args:
        source_pixel_values: Byte pixels in top-down row order.
        target_width_pixels: Requested overview width in pixels.
        target_height_pixels: Requested overview height in pixels.
        resize_worker_count: Maximum parallel workers for a large overview.

    Returns:
        Downsampled byte pixel array.
    """
    if (
        resize_worker_count == 1
        or source_pixel_values.size < _OVERVIEW_PARALLEL_MIN_SAMPLES
        or target_width_pixels * 2 > source_pixel_values.shape[1]
    ):
        return numpy.asarray(Image.fromarray(source_pixel_values).resize((target_width_pixels, target_height_pixels), Image.Resampling.BOX))
    reduced_pixel_values = numpy.empty((len(source_pixel_values), target_width_pixels, *source_pixel_values.shape[2:]), dtype=numpy.uint8)

    def render_horizontal_band(row_start_index: int) -> None:
        """Resize one horizontal pixel band without creating vertical strip seams.

        Args:
            row_start_index: First source row index in the horizontal band.
        """
        band_row_slice = slice(row_start_index, row_start_index + _OVERVIEW_BAND_ROWS)
        pixel_band_values = source_pixel_values[band_row_slice]
        reduced_pixel_values[band_row_slice] = numpy.asarray(
            Image.fromarray(pixel_band_values).resize((target_width_pixels, len(pixel_band_values)), Image.Resampling.BOX)
        )

    with ThreadPoolExecutor(max_workers=resize_worker_count) as overview_resize_executor:
        list(overview_resize_executor.map(render_horizontal_band, range(0, len(source_pixel_values), _OVERVIEW_BAND_ROWS)))
    return numpy.asarray(Image.fromarray(reduced_pixel_values).resize((target_width_pixels, target_height_pixels), Image.Resampling.BOX))


def _calculate_box_intervals(
    source_axis_pixels: int, level_axis_pixels: int, start_pixel_index: int, output_pixel_count: int
) -> numpy.ndarray:
    """Compute half-open sample intervals in whole-image coordinates.

    Args:
        source_axis_pixels: Source length in pixels.
        level_axis_pixels: Total pixels at this level.
        start_pixel_index: First output coordinate.
        output_pixel_count: Number of output coordinates.

    Returns:
        Start and end indices matching Pillow's BOX kernel, including half-pixel ties.
    """
    source_scale_ratio = source_axis_pixels / level_axis_pixels
    kernel_radius_pixels = source_scale_ratio / 2
    level_pixel_centers = (numpy.arange(start_pixel_index, start_pixel_index + output_pixel_count) + 0.5) * source_scale_ratio
    first_sample_indices = (level_pixel_centers - kernel_radius_pixels + 0.5).astype(numpy.intp)
    last_sample_indices = (level_pixel_centers + kernel_radius_pixels + 0.5).astype(numpy.intp)
    # Evaluate both ends independently: odd sizes can land exactly on a kernel boundary.
    inverse_scale_ratio = 1 / source_scale_ratio
    first_sample_indices += (first_sample_indices - level_pixel_centers + 0.5) * inverse_scale_ratio <= -0.5
    last_sample_indices -= (last_sample_indices - 1 - level_pixel_centers + 0.5) * inverse_scale_ratio > 0.5
    return numpy.column_stack((first_sample_indices, last_sample_indices))


def _apply_box_filter(
    source_pixel_values: PixelArrayAlias, sample_interval_indices: numpy.ndarray, reduction_axis_index: int
) -> PixelArrayAlias:
    """Average byte samples with horizontal and vertical rounding matching Pillow BOX.

    Args:
        source_pixel_values: Encoded source band bounded by the outer intervals.
        sample_interval_indices: Global indices for one output region.
        reduction_axis_index: Horizontal or vertical reduction axis.

    Returns:
        The band resampled along one axis.
    """
    sample_start_indices, sample_stop_indices = sample_interval_indices.T
    box_sample_counts = sample_stop_indices - sample_start_indices
    if numpy.array_equal(sample_start_indices[1:], sample_stop_indices[:-1]):
        if numpy.all(box_sample_counts == box_sample_counts[0]):
            if box_sample_counts[0] == 1:
                return source_pixel_values
            # For regular spans the local grid matches the global grid exactly.
            target_pixel_dimensions = list(source_pixel_values.shape[:2])
            target_pixel_dimensions[reduction_axis_index] = len(sample_start_indices)
            return numpy.asarray(
                Image.fromarray(source_pixel_values).resize(tuple(reversed(target_pixel_dimensions)), Image.Resampling.BOX)
            )
        box_sum_indices = sample_start_indices
        result_axis_step = 1
    else:
        box_sum_indices = sample_interval_indices.ravel()[:-1]
        result_axis_step = 2
    box_sample_totals = numpy.add.reduceat(
        source_pixel_values, box_sum_indices - sample_start_indices[0], axis=reduction_axis_index, dtype=numpy.int64
    )
    if result_axis_step == 2:
        box_sample_totals = box_sample_totals[::2] if reduction_axis_index == 0 else box_sample_totals[:, ::2]
    # Pillow's eight-bit separable resampler uses 22 fractional bits per coefficient.
    box_coefficient_scale = 1 << 22
    axis_coefficient_shape = [1] * source_pixel_values.ndim
    axis_coefficient_shape[reduction_axis_index] = -1
    box_sample_weights = ((box_coefficient_scale + box_sample_counts // 2) // box_sample_counts).reshape(axis_coefficient_shape)
    box_sample_totals *= box_sample_weights
    box_sample_totals += box_coefficient_scale // 2
    box_sample_totals //= box_coefficient_scale
    return numpy.minimum(box_sample_totals, 255, out=box_sample_totals).astype(numpy.uint8)


def _render_display_region(
    source_pixel_planes: PixelArrayAlias,
    display_channel_stretches: tuple[ChannelStretchParameters, ...],
    display_sample_scale: FitsSampleScaleProcessor,
    level_pixel_dimensions: tuple[int, int],
    viewport_pixel_bounds: tuple[int, int, int, int],
) -> PixelArrayAlias:
    """Encode only the source footprint of a viewport, reducing bounded bands after stretching.

    Args:
        source_pixel_planes: Borrowed top-down channel planes.
        display_channel_stretches: Full-image curves shared across tiles.
        display_sample_scale: Conversion from stored samples to display units.
        level_pixel_dimensions: Whole level width and height.
        viewport_pixel_bounds: Left, top, width and height in level pixels.

    Returns:
        Contiguous grayscale or interleaved RGB display bytes.
    """
    image_channel_count, source_height_pixels, source_width_pixels = source_pixel_planes.shape
    level_width_pixels, level_height_pixels = level_pixel_dimensions
    viewport_left_pixels, viewport_top_pixels, viewport_width_pixels, viewport_height_pixels = viewport_pixel_bounds

    def encode_display_band(pixel_band_values: PixelArrayAlias) -> PixelArrayAlias:
        """Apply the full-image curve before resampling this block.

        Args:
            pixel_band_values: Channel-first portion of the source.

        Returns:
            Display-encoded band in top-down order.
        """
        return render_preview_panel(
            pixel_band_values,
            display_channel_stretches,
            True,
            display_sample_scale,
            (pixel_band_values.shape[2], pixel_band_values.shape[1]),
            is_byte_output=True,
        )

    if level_pixel_dimensions == (source_width_pixels, source_height_pixels):
        return encode_display_band(
            source_pixel_planes[
                :,
                viewport_top_pixels : viewport_top_pixels + viewport_height_pixels,
                viewport_left_pixels : viewport_left_pixels + viewport_width_pixels,
            ]
        )
    column_intervals_pixels = _calculate_box_intervals(source_width_pixels, level_width_pixels, viewport_left_pixels, viewport_width_pixels)
    row_intervals_pixels = _calculate_box_intervals(source_height_pixels, level_height_pixels, viewport_top_pixels, viewport_height_pixels)
    source_column_slice = slice(column_intervals_pixels[0, 0], column_intervals_pixels[-1, 1])
    output_pixel_shape = (viewport_height_pixels, viewport_width_pixels) + (() if image_channel_count == 1 else (image_channel_count,))
    output_pixel_values = numpy.empty(output_pixel_shape, dtype=numpy.uint8)
    output_band_rows = max(1, _OVERVIEW_BAND_ROWS * level_height_pixels // source_height_pixels)
    for first_output_row in range(0, viewport_height_pixels, output_band_rows):
        last_output_row = min(first_output_row + output_band_rows, viewport_height_pixels)
        band_row_intervals = row_intervals_pixels[first_output_row:last_output_row]
        source_row_slice = slice(band_row_intervals[0, 0], band_row_intervals[-1, 1])
        encoded_band_pixels = encode_display_band(source_pixel_planes[:, source_row_slice, source_column_slice])
        horizontal_band_pixels = _apply_box_filter(encoded_band_pixels, column_intervals_pixels, 1)
        output_pixel_values[first_output_row:last_output_row] = _apply_box_filter(horizontal_band_pixels, band_row_intervals, 0)
    return output_pixel_values


def render_preview_pixels(
    image_frame_or_path: Path | PublishedMatrixFrameRecord,
    *,
    requested_stretch_mode: str,
    is_channel_linked: bool,
    baseline_frame_or_path: Path | PublishedMatrixFrameRecord | None = None,
    display_value_bounds: tuple[float, float] | None = None,
    baseline_value_bounds: tuple[float, float] | None = None,
    viewport_pixel_bounds: list[int] | None = None,
    pyramid_level_index: int = 0,
) -> tuple[PixelFrameBuffer, bool]:
    """Render a byte overview or a rectangle of a published image.

    Args:
        image_frame_or_path: Leased source result.
        requested_stretch_mode: Linear, normal or strong display.
        is_channel_linked: Whether RGB uses a single curve.
        baseline_frame_or_path: Optional source of shared comparison curves.
        display_value_bounds: Explicit black and white display values.
        baseline_value_bounds: Display range for the reference.
        viewport_pixel_bounds: Overview bounds or a rectangle in level coordinates.
        pyramid_level_index: Power-of-two reduction for a rectangle.

    Returns:
        Owned display bytes and whether a channel mismatch prevented a shared curve.
    """
    target_midtone_level = PREVIEW_STRETCH_TARGETS.get(requested_stretch_mode)
    if target_midtone_level is None and requested_stretch_mode != "none":
        raise ValueError("Unknown preview stretch mode")
    with open_display_frame(image_frame_or_path) as display_matrix_frame:
        source_pixel_planes = _read_pixel_planes(display_matrix_frame)
        source_channel_count = source_pixel_planes.shape[0]
        display_sample_scale = _resolve_display_sample_scale(display_matrix_frame.fits_header_values, display_value_bounds)
        resolved_channel_curves = None
        is_baseline_independent = False
        baseline_cache_key = None
        if baseline_frame_or_path is not None:
            resolved_channel_curves, is_baseline_independent = _resolve_baseline_stretches(
                baseline_frame_or_path,
                source_channel_count,
                baseline_value_bounds,
                is_channel_linked,
                target_midtone_level,
            )
            if isinstance(baseline_frame_or_path, PublishedMatrixFrameRecord):
                baseline_cache_key = (baseline_frame_or_path.result_publication_generation, baseline_frame_or_path.output_port_identifier)
        if resolved_channel_curves is None:
            resolved_channel_curves = _resolve_channel_curves(
                display_matrix_frame,
                display_sample_scale,
                is_channel_linked,
                target_midtone_level,
                source_pixel_planes=source_pixel_planes,
            )

        rendered_pixel_values = _render_matrix_display_view(
            display_matrix_frame,
            source_pixel_planes,
            resolved_channel_curves,
            display_sample_scale,
            viewport_pixel_bounds,
            pyramid_level_index,
            baseline_cache_key,
            (requested_stretch_mode, is_channel_linked),
        )
        return PixelFrameBuffer(
            rendered_pixel_values.shape[1],
            rendered_pixel_values.shape[0],
            source_channel_count,
            memoryview(rendered_pixel_values).cast("B").toreadonly(),
        ), is_baseline_independent


def _render_matrix_display_view(
    display_matrix_frame: PublishedMatrixFrameRecord,
    source_pixel_planes: PixelArrayAlias,
    resolved_channel_curves: tuple[ChannelStretchParameters, ...],
    display_sample_scale: FitsSampleScaleProcessor,
    viewport_pixel_bounds: list[int] | None,
    pyramid_level_index: int,
    baseline_cache_key: tuple[int, str] | None = None,
    display_settings_key: tuple[str, bool] | None = None,
) -> PixelArrayAlias:
    """Cache exactly the visible rectangle or fitted overview for this publication.

    Args:
        display_matrix_frame: Leased frame and display cache.
        source_pixel_planes: Channel-first source samples.
        resolved_channel_curves: Resolved full-image display stretch.
        display_sample_scale: Physical sample mapping.
        viewport_pixel_bounds: Requested output size or level rectangle.
        pyramid_level_index: Reduction level of a rectangle request.
        baseline_cache_key: Reference publication and port when comparison is shared.
        display_settings_key: Requested display mode and channel linking.

    Returns:
        An owned byte image whose lifetime is independent of the input mapping.
    """
    source_height_pixels, source_width_pixels = source_pixel_planes.shape[-2:]
    if viewport_pixel_bounds and len(viewport_pixel_bounds) == 4:
        pyramid_step_pixels = 1 << pyramid_level_index
        level_width_pixels = (source_width_pixels + pyramid_step_pixels - 1) // pyramid_step_pixels
        level_height_pixels = (source_height_pixels + pyramid_step_pixels - 1) // pyramid_step_pixels
        viewport_left_pixels, viewport_top_pixels, viewport_width_pixels, viewport_height_pixels = viewport_pixel_bounds
    else:
        overview_scale_ratio = (
            min(1.0, viewport_pixel_bounds[0] / source_width_pixels, viewport_pixel_bounds[1] / source_height_pixels)
            if viewport_pixel_bounds
            else 1.0
        )
        level_width_pixels = viewport_width_pixels = max(1, round(source_width_pixels * overview_scale_ratio))
        level_height_pixels = viewport_height_pixels = max(1, round(source_height_pixels * overview_scale_ratio))
        viewport_left_pixels = viewport_top_pixels = 0

    level_pixel_dimensions = (level_width_pixels, level_height_pixels)
    requested_pixel_bounds = (viewport_left_pixels, viewport_top_pixels, viewport_width_pixels, viewport_height_pixels)
    display_pixel_cache = display_matrix_frame.display_pixel_cache if viewport_width_pixels * viewport_height_pixels > 1 else None
    pixel_cache_key = (
        display_matrix_frame.result_publication_generation,
        display_matrix_frame.output_port_identifier,
        baseline_cache_key,
        display_settings_key,
        display_sample_scale,
        resolved_channel_curves,
        level_pixel_dimensions,
        requested_pixel_bounds,
    )
    rendered_pixel_values = display_pixel_cache.read_cached_pixels(pixel_cache_key) if display_pixel_cache else None
    if rendered_pixel_values is None:
        if display_matrix_frame.render_region_callback:
            display_worker_receipt = display_matrix_frame.render_region_callback({
                "action":"render_region","source":str(display_matrix_frame.render_source_path),
                "curves":[asdict(display_channel_curve) for display_channel_curve in resolved_channel_curves],
                "scale":asdict(display_sample_scale),"dimensions":level_pixel_dimensions,"bounds":requested_pixel_bounds})
            output_pixel_shape = (viewport_height_pixels,viewport_width_pixels)
            if source_pixel_planes.shape[0] > 1:
                output_pixel_shape += (source_pixel_planes.shape[0],)
            rendered_pixel_values = numpy.frombuffer(display_worker_receipt["pixels"],dtype=numpy.uint8).reshape(output_pixel_shape)
        else:
            rendered_pixel_values = _render_display_region(
                source_pixel_planes, resolved_channel_curves, display_sample_scale, level_pixel_dimensions, requested_pixel_bounds
            )
        if display_pixel_cache:
            display_pixel_cache.store_cached_pixels(pixel_cache_key, rendered_pixel_values)
            borrowed_display_pixels = display_pixel_cache.read_cached_pixels(pixel_cache_key)
            if borrowed_display_pixels is not None:
                return borrowed_display_pixels
    return rendered_pixel_values
