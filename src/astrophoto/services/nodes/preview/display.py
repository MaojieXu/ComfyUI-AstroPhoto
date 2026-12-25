"""Render FITS pixels with the node preview's display-only curve."""

from concurrent.futures import ThreadPoolExecutor
from math import isfinite
from pathlib import Path

import numpy
from PIL import Image

from ...media.pixels import PixelFrameBuffer
from ..working_fits import FitsSampleScaleProcessor, build_fits_sample_scale
from .frames import (
    FitsHeaderAlias,
    FitsImageHduAlias,
    PublishedMatrixFrameRecord,
    open_fits_image,
    resolve_default_display_bounds,
)
from .stretch import (
    EXTREME_STRETCH_TARGET,
    LINEAR_CHANNEL_STRETCH,
    ChannelStretchParameters,
    PixelArrayAlias,
    calculate_channel_statistics,
    render_preview_panel,
)

PREVIEW_STRETCH_TARGETS = {"normal": 0.25, "strong": EXTREME_STRETCH_TARGET}


def _read_image_shape(fits_image_source: FitsImageHduAlias) -> tuple[int, ...]:
    """Return the pixel-grid shape of an opened FITS image or borrowed matrix.

    Args:
        fits_image_source: Opened FITS image or borrowed matrix frame.

    Returns:
        Shape tuple for the image grid and optional channel axis.
    """
    if isinstance(fits_image_source, PublishedMatrixFrameRecord):
        return fits_image_source.matrix_pixel_shape
    return fits_image_source.shape


def _read_image_pixels(fits_image_source: FitsImageHduAlias) -> PixelArrayAlias:
    """Return pixel planes from an opened FITS image or borrowed matrix.

    Args:
        fits_image_source: Opened FITS image or borrowed matrix frame.

    Returns:
        Borrowed pixel array from the image source.
    """
    if isinstance(fits_image_source, PublishedMatrixFrameRecord):
        return fits_image_source.published_matrix_pixels
    return fits_image_source.data


def _read_fits_header(fits_image_source: FitsImageHduAlias) -> FitsHeaderAlias:
    """Return header values from an opened FITS image or borrowed matrix.

    Args:
        fits_image_source: Opened FITS image or borrowed matrix frame.

    Returns:
        FITS header mapping used for scaling and orientation.
    """
    if isinstance(fits_image_source, PublishedMatrixFrameRecord):
        return fits_image_source.fits_header_values
    return fits_image_source.header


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


def _resolve_image_channel_count(opened_fits_image_hdu: FitsImageHduAlias) -> int:
    """Return the number of channels encoded by an opened image shape."""
    return 3 if len(_read_image_shape(opened_fits_image_hdu)) == 3 else 1


def _read_pixel_planes(opened_fits_image_hdu: FitsImageHduAlias) -> PixelArrayAlias:
    """Read opened image data as channel-first pixel planes.

    Args:
        opened_fits_image_hdu: Opened FITS image or borrowed matrix frame.

    Returns:
        Channel-first view over the image pixels.
    """
    source_pixel_planes: PixelArrayAlias = _read_image_pixels(opened_fits_image_hdu)
    return source_pixel_planes if source_pixel_planes.ndim == 3 else source_pixel_planes[None, ...]


def _resolve_channel_curves(
    opened_fits_image_hdu: FitsImageHduAlias,
    sample_scale_value: FitsSampleScaleProcessor,
    is_channel_linked: bool,
    target_midtone_level: float | None,
) -> tuple[ChannelStretchParameters, ...]:
    """Resolve shared or per-channel display curves for one image.

    Args:
        opened_fits_image_hdu: Opened FITS image or borrowed matrix frame.
        sample_scale_value: Conversion from stored samples to display values.
        is_channel_linked: Whether all channels share one curve.
        target_midtone_level: Requested nonlinear midpoint level.

    Returns:
        Cached or newly calculated channel curves.
    """
    if target_midtone_level is None:
        return (LINEAR_CHANNEL_STRETCH,)
    if isinstance(opened_fits_image_hdu, PublishedMatrixFrameRecord) and opened_fits_image_hdu.display_pixel_cache:
        return opened_fits_image_hdu.display_pixel_cache.get_or_compute_curve(
            (
                opened_fits_image_hdu.result_publication_generation,
                sample_scale_value,
                is_channel_linked,
                target_midtone_level,
            ),
            lambda: calculate_channel_statistics(
                _read_pixel_planes(opened_fits_image_hdu),
                sample_scale_value,
                is_channel_linked,
                target_midtone_level,
            ),
        )
    return calculate_channel_statistics(
        _read_pixel_planes(opened_fits_image_hdu),
        sample_scale_value,
        is_channel_linked,
        target_midtone_level,
    )


def _resolve_baseline_stretches(
    baseline_source_path: Path | PublishedMatrixFrameRecord,
    image_channel_count: int,
    display_value_bounds: tuple[float, float] | None,
    is_channel_linked: bool,
    target_midtone_level: float | None,
) -> tuple[tuple[ChannelStretchParameters, ...] | None, bool]:
    """Resolve baseline display curves and detect an independent channel layout.

    Args:
        baseline_source_path: Baseline image path or borrowed matrix frame.
        image_channel_count: Channel count of the current image.
        display_value_bounds: Optional explicit baseline display bounds.
        is_channel_linked: Whether all channels share one curve.
        target_midtone_level: Requested nonlinear midpoint level.

    Returns:
        Optional baseline curves and whether the baseline channels differ.
    """
    with open_fits_image(baseline_source_path) as baseline_image_hdu:
        if _resolve_image_channel_count(baseline_image_hdu) != image_channel_count:
            return None, True
        if target_midtone_level is None:
            return (LINEAR_CHANNEL_STRETCH,), False
        sample_scale_value = _resolve_display_sample_scale(_read_fits_header(baseline_image_hdu), display_value_bounds)
        try:
            return (
                _resolve_channel_curves(baseline_image_hdu, sample_scale_value, is_channel_linked, target_midtone_level),
                False,
            )
        finally:
            if not isinstance(baseline_image_hdu, PublishedMatrixFrameRecord):
                del baseline_image_hdu.data


def _render_box_overview(
    source_pixel_values: PixelArrayAlias,
    target_width_pixels: int,
    target_height_pixels: int,
) -> PixelArrayAlias:
    """Keep BOX's horizontal then vertical rounding, with no vertical strip seams.

    Args:
        source_pixel_values: Byte pixels in top-down row order.
        target_width_pixels: Requested overview width in pixels.
        target_height_pixels: Requested overview height in pixels.

    Returns:
        Downsampled byte pixel array.
    """
    if source_pixel_values.size < 8_000_000 or target_width_pixels * 2 > source_pixel_values.shape[1]:
        return numpy.asarray(
            Image.fromarray(source_pixel_values).resize((target_width_pixels, target_height_pixels), Image.Resampling.BOX)
        )
    reduced_pixel_values = numpy.empty(
        (len(source_pixel_values), target_width_pixels, *source_pixel_values.shape[2:]), dtype=numpy.uint8
    )

    def render_horizontal_band(row_start_index: int) -> None:
        """Resize one horizontal pixel band without creating vertical strip seams.

        Args:
            row_start_index: First source row index in the horizontal band.
        """
        pixel_band_values = source_pixel_values[row_start_index : row_start_index + 256]
        reduced_pixel_values[row_start_index : row_start_index + 256] = numpy.asarray(
            Image.fromarray(pixel_band_values).resize((target_width_pixels, len(pixel_band_values)), Image.Resampling.BOX)
        )

    with ThreadPoolExecutor(max_workers=4) as overview_resize_executor:
        list(overview_resize_executor.map(render_horizontal_band, range(0, len(source_pixel_values), 256)))
    return numpy.asarray(
        Image.fromarray(reduced_pixel_values).resize((target_width_pixels, target_height_pixels), Image.Resampling.BOX)
    )


def _render_matrix_display_view(
    published_matrix_hdu: PublishedMatrixFrameRecord,
    source_pixel_planes: PixelArrayAlias,
    display_channel_stretches: tuple[ChannelStretchParameters, ...],
    sample_scale_value: FitsSampleScaleProcessor,
    viewport_pixel_bounds: list[int] | None,
    pyramid_level_index: int,
) -> PixelArrayAlias:
    """Expose a display view over the selected image matrix.

    Args:
        published_matrix_hdu: Borrowed published matrix frame.
        source_pixel_planes: Channel-first matrix pixel planes.
        display_channel_stretches: Display curves for the matrix channels.
        sample_scale_value: Conversion from stored samples to display values.
        viewport_pixel_bounds: Optional crop rectangle or overview dimensions.
        pyramid_level_index: Pyramid downsampling level.

    Returns:
        Encoded pixel panel for the requested view.
    """
    image_height_pixels, image_width_pixels = source_pixel_planes.shape[-2:]
    display_pixel_cache = published_matrix_hdu.display_pixel_cache
    cache_prefix_key = (
        published_matrix_hdu.result_publication_generation,
        display_channel_stretches,
        sample_scale_value,
    )
    has_crop_viewport = viewport_pixel_bounds is not None and len(viewport_pixel_bounds) == 4
    rendered_pixel_values = (
        display_pixel_cache.read_cached_pixels((*cache_prefix_key, pyramid_level_index)) if display_pixel_cache else None
    )
    if rendered_pixel_values is None:
        rendered_pixel_values = (
            display_pixel_cache.read_cached_pixels((*cache_prefix_key, 0)) if display_pixel_cache and pyramid_level_index else None
        )
        if rendered_pixel_values is None:
            if has_crop_viewport and not pyramid_level_index and viewport_pixel_bounds:
                (
                    viewport_left_pixels,
                    viewport_top_pixels,
                    viewport_width_pixels,
                    viewport_height_pixels,
                ) = viewport_pixel_bounds
                return render_preview_panel(
                    source_pixel_planes[
                        :,
                        viewport_top_pixels : viewport_top_pixels + viewport_height_pixels,
                        viewport_left_pixels : viewport_left_pixels + viewport_width_pixels,
                    ],
                    display_channel_stretches,
                    True,
                    sample_scale_value,
                    (viewport_width_pixels, viewport_height_pixels),
                    is_byte_output=True,
                )
            rendered_pixel_values = render_preview_panel(
                source_pixel_planes,
                display_channel_stretches,
                True,
                sample_scale_value,
                (image_width_pixels, image_height_pixels),
                is_byte_output=True,
            )
            if display_pixel_cache:
                display_pixel_cache.store_cached_pixels((*cache_prefix_key, 0), rendered_pixel_values)
        if pyramid_level_index:
            pyramid_step_pixels = 1 << pyramid_level_index
            rendered_pixel_values = _render_box_overview(
                rendered_pixel_values,
                (image_width_pixels + pyramid_step_pixels - 1) // pyramid_step_pixels,
                (image_height_pixels + pyramid_step_pixels - 1) // pyramid_step_pixels,
            )
            if display_pixel_cache:
                display_pixel_cache.store_cached_pixels((*cache_prefix_key, pyramid_level_index), rendered_pixel_values)
    if has_crop_viewport and viewport_pixel_bounds:
        (
            viewport_left_pixels,
            viewport_top_pixels,
            viewport_width_pixels,
            viewport_height_pixels,
        ) = viewport_pixel_bounds
        return numpy.ascontiguousarray(
            rendered_pixel_values[
                viewport_top_pixels : viewport_top_pixels + viewport_height_pixels,
                viewport_left_pixels : viewport_left_pixels + viewport_width_pixels,
            ]
        )
    return rendered_pixel_values


def render_preview_pixels(
    image_source_path: Path | PublishedMatrixFrameRecord,
    *,
    requested_stretch_mode: str,
    is_channel_linked: bool,
    baseline_source_path: Path | PublishedMatrixFrameRecord | None = None,
    display_value_bounds: tuple[float, float] | None = None,
    baseline_value_bounds: tuple[float, float] | None = None,
    viewport_pixel_bounds: list[int] | None = None,
    pyramid_level_index: int = 0,
) -> tuple[PixelFrameBuffer, bool]:
    """Return display pixels and whether baseline channels differ.

    Args:
        image_source_path: Resolved source path or borrowed matrix frame.
        requested_stretch_mode: Requested stretch name, including none or diagnostic modes.
        is_channel_linked: Whether all channels share one curve.
        baseline_source_path: Optional baseline image for independent comparison.
        display_value_bounds: Optional explicit black and white display values.
        baseline_value_bounds: Optional explicit baseline display bounds.
        viewport_pixel_bounds: Optional crop rectangle or overview dimensions.
        pyramid_level_index: Pyramid downsampling level.

    Returns:
        Display frame and whether the baseline channels differ.
    """
    if requested_stretch_mode != "none" and requested_stretch_mode not in PREVIEW_STRETCH_TARGETS:
        raise ValueError("Unknown preview stretch mode")
    target_midtone_level = PREVIEW_STRETCH_TARGETS.get(requested_stretch_mode)
    resolved_channel_curves = None
    is_baseline_independent = False
    with open_fits_image(image_source_path) as opened_fits_hdu:
        image_height_pixels, image_width_pixels = _read_image_shape(opened_fits_hdu)[-2:]
        if baseline_source_path is not None:
            resolved_channel_curves, is_baseline_independent = _resolve_baseline_stretches(
                baseline_source_path,
                _resolve_image_channel_count(opened_fits_hdu),
                baseline_value_bounds,
                is_channel_linked,
                target_midtone_level,
            )
        fits_header_values = _read_fits_header(opened_fits_hdu)
        sample_scale_value = _resolve_display_sample_scale(fits_header_values, display_value_bounds)
        is_matrix_frame = isinstance(opened_fits_hdu, PublishedMatrixFrameRecord)
        is_top_down = is_matrix_frame or str(fits_header_values.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
        source_pixel_planes = _read_pixel_planes(opened_fits_hdu)
        try:
            if resolved_channel_curves is None:
                resolved_channel_curves = _resolve_channel_curves(
                    opened_fits_hdu, sample_scale_value, is_channel_linked, target_midtone_level
                )
            if is_matrix_frame:
                rendered_pixel_values = _render_matrix_display_view(
                    opened_fits_hdu,
                    source_pixel_planes,
                    resolved_channel_curves,
                    sample_scale_value,
                    viewport_pixel_bounds,
                    pyramid_level_index,
                )
                image_height_pixels, image_width_pixels = rendered_pixel_values.shape[:2]
            else:
                rendered_pixel_values = render_preview_panel(
                    source_pixel_planes,
                    resolved_channel_curves,
                    is_top_down,
                    sample_scale_value,
                    (image_width_pixels, image_height_pixels),
                )
        finally:
            del source_pixel_planes
            if not is_matrix_frame:
                del opened_fits_hdu.data
    if is_matrix_frame and viewport_pixel_bounds and len(viewport_pixel_bounds) == 2:
        viewport_display_ratio = min(
            viewport_pixel_bounds[0] / image_width_pixels,
            viewport_pixel_bounds[1] / image_height_pixels,
        )
        if viewport_display_ratio < 1:
            image_width_pixels = max(1, round(image_width_pixels * viewport_display_ratio))
            image_height_pixels = max(1, round(image_height_pixels * viewport_display_ratio))
            rendered_pixel_values = _render_box_overview(rendered_pixel_values, image_width_pixels, image_height_pixels)
    rendered_display_frame = PixelFrameBuffer(
        image_width_pixels,
        image_height_pixels,
        3 if rendered_pixel_values.ndim == 3 else 1,
        # The output owns its storage independently of the source lease.
        memoryview(rendered_pixel_values).cast("B").toreadonly()
        if is_matrix_frame
        else rendered_pixel_values.astype("<u2", copy=False).tobytes(),
    )
    return rendered_display_frame, is_baseline_independent
