"""Prepare full-size FITS inputs for trial and formal computation."""

from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Any, NamedTuple

from astropy.io import fits

from ...media.decoding.fits import estimate_fits_output_bytes
from ..working_fits import (
    FitsHeaderAlias,
    FitsImageHduAlias,
    build_fits_sample_scale,
    resolve_working_sample_divisor,
    select_supported_image_hdu,
)
from .stretch import ChannelStretchParameters, PixelArrayAlias

type OpenedPreviewImageAlias = FitsImageHduAlias | PublishedMatrixFrameRecord

_DEFAULT_DISPLAY_BUDGET_BYTES = 160 << 20
_MAXIMUM_CURVE_ENTRIES = 64
_FLOAT32_SAMPLE_BYTES = 4


class PreviewDisplayCache:
    """Bound display-only, owned byte buffers across all canvases of one result store."""

    def __init__(self, display_budget_bytes: int = _DEFAULT_DISPLAY_BUDGET_BYTES) -> None:
        """Create a bounded display cache.

        Args:
            display_budget_bytes: Maximum retained encoded pixel bytes. Curves have a separate entry limit.
        """
        self.display_budget_bytes = display_budget_bytes
        self.encoded_pixel_entries_by_key: OrderedDict[tuple, PixelArrayAlias] = OrderedDict()
        self.channel_stretch_curves_by_key: OrderedDict[tuple, tuple[ChannelStretchParameters, ...]] = OrderedDict()
        self.used_display_bytes = 0
        self.display_cache_lock = Lock()

    def get_or_compute_curve(
        self,
        curve_cache_key: tuple,
        curve_calculation_callback: Callable[[], tuple[ChannelStretchParameters, ...]],
    ) -> tuple[ChannelStretchParameters, ...]:
        """Return cached curves or calculate them outside the cache lock on a miss.

        Args:
            curve_cache_key: Publication, scaling, channel linking and midtone target.
            curve_calculation_callback: Function producing the curve tuple on a miss.

        Returns:
            Cached or newly calculated channel curves.
        """
        with self.display_cache_lock:
            cached_channel_curves = self.channel_stretch_curves_by_key.get(curve_cache_key)
            if cached_channel_curves is not None:
                self.channel_stretch_curves_by_key.move_to_end(curve_cache_key)
                return cached_channel_curves
        calculated_channel_curves = curve_calculation_callback()
        with self.display_cache_lock:
            self.channel_stretch_curves_by_key[curve_cache_key] = calculated_channel_curves
            if len(self.channel_stretch_curves_by_key) > _MAXIMUM_CURVE_ENTRIES:
                self.channel_stretch_curves_by_key.popitem(last=False)
        return calculated_channel_curves

    def read_cached_pixels(self, pixel_cache_key: tuple) -> PixelArrayAlias | None:
        """Read and refresh one encoded pixel entry.

        Args:
            pixel_cache_key: Publication, view, and level identity for encoded pixels.

        Returns:
            Cached encoded pixels or None on a miss.
        """
        with self.display_cache_lock:
            cached_pixel_values = self.encoded_pixel_entries_by_key.get(pixel_cache_key)
            if cached_pixel_values is not None:
                self.encoded_pixel_entries_by_key.move_to_end(pixel_cache_key)
            return cached_pixel_values

    def store_cached_pixels(self, pixel_cache_key: tuple, rendered_pixel_values: PixelArrayAlias) -> None:
        """Retain one read-only pixel entry while respecting the byte budget.

        Args:
            pixel_cache_key: Publication, view, and level identity for encoded pixels.
            rendered_pixel_values: Owned encoded pixel buffer to retain.
        """
        encoded_size_bytes = rendered_pixel_values.nbytes
        if encoded_size_bytes > self.display_budget_bytes:
            return
        with self.display_cache_lock:
            if pixel_cache_key in self.encoded_pixel_entries_by_key:
                return
            while self.used_display_bytes + encoded_size_bytes > self.display_budget_bytes:
                self.used_display_bytes -= self.encoded_pixel_entries_by_key.popitem(last=False)[1].nbytes
            rendered_pixel_values.flags.writeable = False
            self.encoded_pixel_entries_by_key[pixel_cache_key] = rendered_pixel_values
            self.used_display_bytes += encoded_size_bytes

    def remove_generation_pixels(self, result_publication_generation: int) -> None:
        """Discard all cached curves and pixels for one publication generation.

        Args:
            result_publication_generation: Publication generation whose buffers are retired.
        """
        with self.display_cache_lock:
            for generation_cache_key in list(self.channel_stretch_curves_by_key):
                if generation_cache_key[0] == result_publication_generation:
                    del self.channel_stretch_curves_by_key[generation_cache_key]
            for generation_cache_key in list(self.encoded_pixel_entries_by_key):
                if generation_cache_key[0] == result_publication_generation:
                    self.used_display_bytes -= self.encoded_pixel_entries_by_key.pop(generation_cache_key).nbytes


class PublishedMatrixFrameRecord:
    """A borrowed top-down view of the published CPU tensor."""

    def __init__(
        self,
        published_tensor_values: Any,
        display_pixel_cache: PreviewDisplayCache | None = None,
        result_publication_generation: int = 0,
    ) -> None:
        """Create a borrowed matrix frame over a published tensor.

        Args:
            published_tensor_values: Batch-first CPU image tensor to borrow.
            display_pixel_cache: Optional display cache shared with the publication.
            result_publication_generation: Result generation used for cache invalidation.
        """
        self.display_pixel_cache = display_pixel_cache
        self.result_publication_generation = result_publication_generation
        self.published_matrix_pixels = published_tensor_values.detach().numpy()[0].transpose(2, 0, 1)
        if self.published_matrix_pixels.shape[0] == 1:
            self.published_matrix_pixels = self.published_matrix_pixels[0]
        self.matrix_pixel_shape = self.published_matrix_pixels.shape
        self.fits_header_values = {"BITPIX": -32}


@contextmanager
def open_fits_image(image_frame_or_path: Path | PublishedMatrixFrameRecord) -> Iterator[OpenedPreviewImageAlias]:
    """Read a resolved FITS path or yield an already leased matrix frame.

    Args:
        image_frame_or_path: Published matrix frame or resolved FITS path.

    Yields:
        Read-only FITS image HDU or the borrowed matrix frame.
    """
    if isinstance(image_frame_or_path, PublishedMatrixFrameRecord):
        yield image_frame_or_path
        return
    with fits.open(image_frame_or_path, mode="readonly", memmap=True, do_not_scale_image_data=True) as opened_fits_hdus:
        yield select_supported_image_hdu(opened_fits_hdus)


def resolve_integer_sample_range(fits_header_values: FitsHeaderAlias) -> tuple[float, float] | None:
    """Map the stored FITS integer domain to physical samples. Floats have no implied limits.

    Args:
        fits_header_values: FITS header providing the stored bit depth and scaling.

    Returns:
        Physical sample bounds or None when the stored domain has no range.
    """
    stored_sample_bits = int(fits_header_values["BITPIX"])
    if stored_sample_bits <= 0:
        return None
    physical_sample_scale = build_fits_sample_scale(fits_header_values)
    minimum_stored_sample = 0 if stored_sample_bits == 8 else -(1 << (stored_sample_bits - 1))
    maximum_stored_sample = minimum_stored_sample + (1 << stored_sample_bits) - 1
    scaled_first_sample = minimum_stored_sample * physical_sample_scale.sample_scale_factor + physical_sample_scale.sample_zero_offset
    scaled_last_sample = maximum_stored_sample * physical_sample_scale.sample_scale_factor + physical_sample_scale.sample_zero_offset
    return (
        (min(scaled_first_sample, scaled_last_sample), max(scaled_first_sample, scaled_last_sample))
        if scaled_first_sample != scaled_last_sample
        else None
    )


def resolve_default_display_bounds(fits_header_values: FitsHeaderAlias) -> tuple[float, float]:
    """Resolve default display bounds from the stored integer domain."""
    return resolve_integer_sample_range(fits_header_values) or (0.0, 1.0)


def resolve_working_value_bounds(fits_header_values: FitsHeaderAlias) -> tuple[float, float] | None:
    """Resolve display bounds for the normalized working sample representation."""
    return (0.0, 1.0) if resolve_working_sample_divisor(fits_header_values) != 1 else resolve_integer_sample_range(fits_header_values)


def should_convert_fits_pixels(fits_header_values: FitsHeaderAlias) -> bool:
    """Return whether stored FITS samples require one working-file conversion."""
    return bool(fits_header_values["BITPIX"] != -32 or fits_header_values.get("BSCALE", 1) != 1 or fits_header_values.get("BZERO", 0) != 0)


class PreparedWorkingImageRecord(NamedTuple):
    """Geometry and bounds for one prepared working image input."""

    working_filesystem_path: Path
    working_pixel_dimensions: tuple[int, int]
    display_value_bounds: tuple[float, float] | None


def inspect_preview_input(
    input_filesystem_path: Path,
) -> tuple[PreparedWorkingImageRecord, int]:
    """Return the actual grid and reserve space only when decoding is necessary.

    Args:
        input_filesystem_path: Authorized source path to inspect without decoding.

    Returns:
        Prepared working frame metadata and estimated staged output bytes.
    """
    with open_fits_image(input_filesystem_path) as opened_fits_hdu:
        source_pixel_shape = opened_fits_hdu.shape
        image_height_pixels, image_width_pixels = source_pixel_shape[-2:]
        prepared_working_record = PreparedWorkingImageRecord(
            input_filesystem_path,
            (image_width_pixels, image_height_pixels),
            resolve_working_value_bounds(opened_fits_hdu.header),
        )
        if not should_convert_fits_pixels(opened_fits_hdu.header):
            return prepared_working_record, 0
        image_channel_count = source_pixel_shape[0] if len(source_pixel_shape) == 3 else 1
    working_payload_bytes = image_width_pixels * image_height_pixels * image_channel_count * _FLOAT32_SAMPLE_BYTES
    return prepared_working_record, estimate_fits_output_bytes(working_payload_bytes)


def convert_fits_working_file(source_filesystem_path: Path, destination_filesystem_path: Path) -> None:
    """Decode the original samples once, preserving the pixel grid and orientation.

    Args:
        source_filesystem_path: Authorized FITS input path.
        destination_filesystem_path: Staged working FITS destination path.
    """
    with open_fits_image(source_filesystem_path) as opened_fits_hdu:
        fits_header_values = opened_fits_hdu.header.copy()
        working_sample_divisor = resolve_working_sample_divisor(fits_header_values)
        working_sample_scale = build_fits_sample_scale(fits_header_values, sample_value_divisor=working_sample_divisor)
        if working_sample_divisor != 1:
            fits_header_values.pop("BUNIT", None)
        try:
            converted_pixel_values = working_sample_scale.convert_working_pixels(opened_fits_hdu.data)
        finally:
            del opened_fits_hdu.data
    for removed_header_key in ("BSCALE", "BZERO", "BLANK", "CHECKSUM", "DATASUM"):
        fits_header_values.pop(removed_header_key, None)
    fits.writeto(destination_filesystem_path, converted_pixel_values, header=fits_header_values)
