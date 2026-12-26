"""Render FITS pixels with the node preview's display-only curve."""

from concurrent.futures import ThreadPoolExecutor
from math import isfinite
from pathlib import Path

import numpy
from PIL import Image

from ....core.config.system import RUNTIME_DEFAULT_PREVIEW_LIMITS
from ...media.pixels import PixelFrameBuffer
from ..working_fits import FitsHeaderAlias, FitsSampleScaleProcessor, build_fits_sample_scale, has_top_down_rows
from .frames import (
    OpenedPreviewImageAlias,
    PublishedMatrixFrameRecord,
    open_fits_image,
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
    with open_fits_image(baseline_frame_or_path) as opened_baseline_image:
        if _resolve_image_channel_count(_read_image_shape(opened_baseline_image)) != image_channel_count:
            return None, True
        if target_midtone_level is None:
            return (LINEAR_CHANNEL_STRETCH,), False
        baseline_sample_scale = _resolve_display_sample_scale(_read_fits_header(opened_baseline_image), display_value_bounds)
        try:
            return (
                _resolve_channel_curves(opened_baseline_image, baseline_sample_scale, is_channel_linked, target_midtone_level),
                False,
            )
        finally:
            if not isinstance(opened_baseline_image, PublishedMatrixFrameRecord):
                del opened_baseline_image.data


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


def _render_matrix_display_view(
    published_matrix_frame: PublishedMatrixFrameRecord,
    source_pixel_planes: PixelArrayAlias,
    display_channel_stretches: tuple[ChannelStretchParameters, ...],
    display_sample_scale: FitsSampleScaleProcessor,
    viewport_pixel_bounds: list[int] | None,
    pyramid_level_index: int,
    resize_worker_count: int,
) -> PixelArrayAlias:
    """Expose a display view over the selected image matrix.

    Args:
        published_matrix_frame: Borrowed published matrix frame.
        source_pixel_planes: Channel-first matrix pixel planes.
        display_channel_stretches: Display curves for the matrix channels.
        display_sample_scale: Conversion from stored samples to display values.
        viewport_pixel_bounds: Optional crop rectangle or overview dimensions.
        pyramid_level_index: Pyramid downsampling level.
        resize_worker_count: Maximum parallel workers for a large overview.

    Returns:
        Encoded pixel panel for the requested view.
    """
    image_height_pixels, image_width_pixels = source_pixel_planes.shape[-2:]
    display_pixel_cache = published_matrix_frame.display_pixel_cache
    cache_prefix_key = (
        published_matrix_frame.result_publication_generation,
        display_channel_stretches,
        display_sample_scale,
    )
    crop_pixel_slices = None
    if viewport_pixel_bounds is not None and len(viewport_pixel_bounds) == 4:
        viewport_left_pixels, viewport_top_pixels, viewport_width_pixels, viewport_height_pixels = viewport_pixel_bounds
        crop_pixel_slices = (
            slice(viewport_top_pixels, viewport_top_pixels + viewport_height_pixels),
            slice(viewport_left_pixels, viewport_left_pixels + viewport_width_pixels),
        )
    pyramid_cache_key = (*cache_prefix_key, pyramid_level_index)
    rendered_pixel_values = display_pixel_cache.read_cached_pixels(pyramid_cache_key) if display_pixel_cache else None
    if rendered_pixel_values is None:
        full_resolution_cache_key = (*cache_prefix_key, 0) if pyramid_level_index else pyramid_cache_key
        if display_pixel_cache and pyramid_level_index:
            rendered_pixel_values = display_pixel_cache.read_cached_pixels(full_resolution_cache_key)
        if rendered_pixel_values is None:
            if crop_pixel_slices and not pyramid_level_index:
                return render_preview_panel(
                    source_pixel_planes[:, *crop_pixel_slices],
                    display_channel_stretches,
                    True,
                    display_sample_scale,
                    (viewport_width_pixels, viewport_height_pixels),
                    is_byte_output=True,
                )
            rendered_pixel_values = render_preview_panel(
                source_pixel_planes,
                display_channel_stretches,
                True,
                display_sample_scale,
                (image_width_pixels, image_height_pixels),
                is_byte_output=True,
            )
            if display_pixel_cache:
                display_pixel_cache.store_cached_pixels(full_resolution_cache_key, rendered_pixel_values)
        if pyramid_level_index:
            pyramid_step_pixels = 1 << pyramid_level_index
            rendered_pixel_values = _render_box_overview(
                rendered_pixel_values,
                (image_width_pixels + pyramid_step_pixels - 1) // pyramid_step_pixels,
                (image_height_pixels + pyramid_step_pixels - 1) // pyramid_step_pixels,
                resize_worker_count=resize_worker_count,
            )
            if display_pixel_cache:
                display_pixel_cache.store_cached_pixels(pyramid_cache_key, rendered_pixel_values)
    if crop_pixel_slices:
        return numpy.ascontiguousarray(rendered_pixel_values[crop_pixel_slices])
    return rendered_pixel_values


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
    resize_worker_count: int = RUNTIME_DEFAULT_PREVIEW_LIMITS.resize_worker_count,
) -> tuple[PixelFrameBuffer, bool]:
    """Return display pixels and whether baseline channels differ.

    Args:
        image_frame_or_path: Borrowed matrix frame or resolved source FITS path.
        requested_stretch_mode: Requested stretch name, including none or diagnostic modes.
        is_channel_linked: Whether all channels share one curve.
        baseline_frame_or_path: Optional borrowed matrix or baseline FITS path for comparison.
        display_value_bounds: Optional explicit black and white display values.
        baseline_value_bounds: Optional explicit baseline display bounds.
        viewport_pixel_bounds: Optional crop rectangle or overview dimensions.
        pyramid_level_index: Pyramid downsampling level.
        resize_worker_count: Maximum parallel workers for a large overview.

    Returns:
        Display frame and whether the baseline channels differ.
    """
    target_midtone_level = PREVIEW_STRETCH_TARGETS.get(requested_stretch_mode)
    if target_midtone_level is None and requested_stretch_mode != "none":
        raise ValueError("Unknown preview stretch mode")
    resolved_channel_curves = None
    is_baseline_independent = False
    with open_fits_image(image_frame_or_path) as opened_preview_image:
        source_pixel_shape = _read_image_shape(opened_preview_image)
        image_height_pixels, image_width_pixels = source_pixel_shape[-2:]
        if baseline_frame_or_path is not None:
            resolved_channel_curves, is_baseline_independent = _resolve_baseline_stretches(
                baseline_frame_or_path,
                _resolve_image_channel_count(source_pixel_shape),
                baseline_value_bounds,
                is_channel_linked,
                target_midtone_level,
            )
        fits_header_values = _read_fits_header(opened_preview_image)
        display_sample_scale = _resolve_display_sample_scale(fits_header_values, display_value_bounds)
        is_matrix_frame = isinstance(opened_preview_image, PublishedMatrixFrameRecord)
        is_top_down = is_matrix_frame or has_top_down_rows(fits_header_values)
        source_pixel_planes = _read_pixel_planes(opened_preview_image)
        try:
            if resolved_channel_curves is None:
                resolved_channel_curves = _resolve_channel_curves(
                    opened_preview_image,
                    display_sample_scale,
                    is_channel_linked,
                    target_midtone_level,
                    source_pixel_planes=source_pixel_planes,
                )
            if is_matrix_frame:
                rendered_pixel_values = _render_matrix_display_view(
                    opened_preview_image,
                    source_pixel_planes,
                    resolved_channel_curves,
                    display_sample_scale,
                    viewport_pixel_bounds,
                    pyramid_level_index,
                    resize_worker_count,
                )
                image_height_pixels, image_width_pixels = rendered_pixel_values.shape[:2]
            else:
                rendered_pixel_values = render_preview_panel(
                    source_pixel_planes,
                    resolved_channel_curves,
                    is_top_down,
                    display_sample_scale,
                    (image_width_pixels, image_height_pixels),
                )
        finally:
            del source_pixel_planes
            if not is_matrix_frame:
                del opened_preview_image.data
    if is_matrix_frame and viewport_pixel_bounds and len(viewport_pixel_bounds) == 2:
        viewport_display_ratio = min(
            viewport_pixel_bounds[0] / image_width_pixels,
            viewport_pixel_bounds[1] / image_height_pixels,
        )
        if viewport_display_ratio < 1:
            image_width_pixels = max(1, round(image_width_pixels * viewport_display_ratio))
            image_height_pixels = max(1, round(image_height_pixels * viewport_display_ratio))
            rendered_pixel_values = _render_box_overview(
                rendered_pixel_values, image_width_pixels, image_height_pixels, resize_worker_count=resize_worker_count
            )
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
