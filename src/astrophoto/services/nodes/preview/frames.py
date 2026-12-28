"""Prepare full-size FITS inputs for trial and formal computation."""

from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Any, NamedTuple
from weakref import finalize

import numpy
from astropy.io import fits

from ....core.config.system import RUNTIME_DEFAULT_PREVIEW_LIMITS, RuntimePreviewLimits
from ....core.resource_lifecycle import open_resource_allocation, register_runtime_resource
from ....storage.matrices import ZARR_IMAGE_SUFFIX, read_image_array
from ....storage.media.identity import read_media_file_identity
from ....storage.nodes.matrices import NODE_IMAGE_SUFFIX, open_node_image_matrix, read_node_image_header
from ...media.decoding.fits import estimate_fits_output_bytes
from ..working_fits import (
    FitsHeaderAlias,
    FitsImageHduAlias,
    build_fits_sample_scale,
    has_top_down_rows,
    resolve_working_sample_divisor,
    select_supported_image_hdu,
)
from .stretch import ChannelStretchParameters, PixelArrayAlias

type OpenedPreviewImageAlias = FitsImageHduAlias | PublishedMatrixFrameRecord

_FLOAT32_SAMPLE_BYTES = 4


class PreviewDisplayCache:
    """Bound display-only, owned byte buffers across all canvases of one result store."""

    def __init__(self, preview_runtime_limits: RuntimePreviewLimits = RUNTIME_DEFAULT_PREVIEW_LIMITS) -> None:
        """Create a bounded display cache.

        Args:
            preview_runtime_limits: Independent pixel byte and stretch curve limits.
        """
        self.display_budget_bytes = preview_runtime_limits.display_cache_bytes
        self.stretch_curve_cache_entries = preview_runtime_limits.stretch_curve_cache_entries
        self.encoded_pixel_entries_by_key: OrderedDict[tuple, PixelArrayAlias] = OrderedDict()
        self.channel_stretch_curves_by_key: OrderedDict[tuple, tuple[ChannelStretchParameters, ...]] = OrderedDict()
        self.used_display_bytes = 0
        self.display_cache_lock = RLock()
        self._display_buffer_registrations = {}
        self._active_pixel_readers = {}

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
        if not self.stretch_curve_cache_entries:
            return curve_calculation_callback()
        with self.display_cache_lock:
            cached_channel_curves = self.channel_stretch_curves_by_key.get(curve_cache_key)
            if cached_channel_curves is not None:
                self.channel_stretch_curves_by_key.move_to_end(curve_cache_key)
                return cached_channel_curves
        calculated_channel_curves = curve_calculation_callback()
        with self.display_cache_lock:
            self.channel_stretch_curves_by_key[curve_cache_key] = calculated_channel_curves
            if len(self.channel_stretch_curves_by_key) > self.stretch_curve_cache_entries:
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
                return self._acquire_display_pixels(pixel_cache_key,cached_pixel_values)
            return None

    def _acquire_display_pixels(self, pixel_cache_key: tuple, cached_pixel_values: PixelArrayAlias) -> PixelArrayAlias:
        """Attach a return callback to the view retained by the HTTP response.

        Args:
            pixel_cache_key: Exact view identity.
            cached_pixel_values: Immutable cache owner.
        """
        borrowed_pixel_view = cached_pixel_values.view()
        display_buffer_registration = self._display_buffer_registrations[pixel_cache_key]
        resource_borrow_id = display_buffer_registration.record_resource_change("acquire")
        self._active_pixel_readers[pixel_cache_key] = self._active_pixel_readers.get(pixel_cache_key,0)+1

        def return_display_pixels() -> None:
            """Release the scalar loan after the response drops its view."""
            with self.display_cache_lock:
                self._active_pixel_readers[pixel_cache_key] -= 1
                if not self._active_pixel_readers[pixel_cache_key]:
                    del self._active_pixel_readers[pixel_cache_key]
                display_buffer_registration.record_resource_change("return",borrow_id=resource_borrow_id)

        finalize(borrowed_pixel_view,return_display_pixels)
        return borrowed_pixel_view

    def _drop_display_pixels(self, pixel_cache_key: tuple) -> int:
        """Drop a cache reference while preserving live response borrows.

        Args:
            pixel_cache_key: Specific publication and view.
        """
        self._display_buffer_registrations.pop(pixel_cache_key).record_resource_change("release")
        return self.encoded_pixel_entries_by_key.pop(pixel_cache_key).nbytes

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
                idle_pixel_key = next((cached_pixel_key for cached_pixel_key in self.encoded_pixel_entries_by_key if cached_pixel_key not in self._active_pixel_readers),None)
                if idle_pixel_key is None:
                    return
                self.used_display_bytes -= self._drop_display_pixels(idle_pixel_key)
            rendered_pixel_values.flags.writeable = False
            self.encoded_pixel_entries_by_key[pixel_cache_key] = rendered_pixel_values
            self._display_buffer_registrations[pixel_cache_key] = register_runtime_resource("memory",encoded_size_bytes)
            self.used_display_bytes += encoded_size_bytes

    def release_idle_pixels(self,should_release_all:bool=True) -> int:
        """Drop cache ownership without invalidating any pixel arrays held by readers.

        Args:
            should_release_all: Clear all on a manual release, otherwise trim one LRU entry.
        """
        with self.display_cache_lock:
            evicted_display_bytes=0
            for cached_pixel_key in tuple(self.encoded_pixel_entries_by_key):
                if cached_pixel_key in self._active_pixel_readers:
                    continue
                evicted_display_bytes+=self._drop_display_pixels(cached_pixel_key)
                if not should_release_all:
                    break
            if should_release_all:
                self.channel_stretch_curves_by_key.clear()
            elif self.channel_stretch_curves_by_key:
                self.channel_stretch_curves_by_key.popitem(last=False)
            self.used_display_bytes-=evicted_display_bytes
            return evicted_display_bytes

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
                baseline_cache_key = generation_cache_key[2] if len(generation_cache_key) > 2 else None
                if generation_cache_key[0] == result_publication_generation or (
                    baseline_cache_key is not None and baseline_cache_key[0] == result_publication_generation
                ):
                    self.used_display_bytes -= self._drop_display_pixels(generation_cache_key)


class PublishedMatrixFrameRecord:
    """Borrow top-down planes for one published port or sequence member."""

    def __init__(
        self,
        published_tensor_values: Any,
        display_pixel_cache: PreviewDisplayCache | None = None,
        result_publication_generation: int = 0,
        output_port_identifier: str = "",
    ) -> None:
        """Create a borrowed matrix frame over a published tensor.

        Args:
            published_tensor_values: Batch-first CPU image tensor to borrow.
            display_pixel_cache: Optional display cache shared with the publication.
            result_publication_generation: Result generation used for cache invalidation.
            output_port_identifier: Output or frame within the same generation.
        """
        self.render_region_callback: Callable[[dict],dict] | None = None
        self.render_source_path: Path | None = None
        self.display_pixel_cache = display_pixel_cache
        self.result_publication_generation = result_publication_generation
        self.output_port_identifier = output_port_identifier
        image_pixel_matrix = (
            published_tensor_values if isinstance(published_tensor_values, numpy.ndarray) else published_tensor_values.detach().numpy()[0]
        )
        self.published_matrix_pixels = image_pixel_matrix.transpose(2, 0, 1)
        if self.published_matrix_pixels.shape[0] == 1:
            self.published_matrix_pixels = self.published_matrix_pixels[0]
        self.matrix_pixel_shape = self.published_matrix_pixels.shape
        self.fits_header_values: FitsHeaderAlias = {"BITPIX": -32}


@contextmanager
def open_display_frame(
    image_frame_or_path: Path | PublishedMatrixFrameRecord,
    display_pixel_cache: PreviewDisplayCache | None = None,
    result_publication_generation: int = 0,
    output_port_identifier: str = "",
) -> Iterator[PublishedMatrixFrameRecord]:
    """Expose one display source without normalizing a full camera frame in memory.

    Args:
        image_frame_or_path: Leased tensor or result path.
        display_pixel_cache: Shared cache of encoded views and curves.
        result_publication_generation: Publication identity within the result store.
        output_port_identifier: Port including the selected sequence index.

    Yields:
        A top-down frame whose backing storage stays open during rendering.
    """
    if isinstance(image_frame_or_path, PublishedMatrixFrameRecord):
        yield image_frame_or_path
        return
    if image_frame_or_path.suffix.lower() == NODE_IMAGE_SUFFIX:
        with open_node_image_matrix(image_frame_or_path) as mapped_image_pixels:
            display_matrix_frame = PublishedMatrixFrameRecord(
                mapped_image_pixels, display_pixel_cache, result_publication_generation, output_port_identifier
            )
            if mapped_image_pixels.dtype in (numpy.uint8, numpy.uint16):
                display_matrix_frame.fits_header_values = {"BITPIX": -32, "BSCALE": 1 / numpy.iinfo(mapped_image_pixels.dtype).max}
            yield display_matrix_frame
        return
    with open_fits_image(image_frame_or_path) as opened_preview_image:
        if isinstance(opened_preview_image, PublishedMatrixFrameRecord):
            yield opened_preview_image
            return
        stored_pixel_values = opened_preview_image.data
        source_image_pixels = (
            stored_pixel_values[..., None] if stored_pixel_values.ndim == 2 else numpy.moveaxis(stored_pixel_values, 0, -1)
        )
        display_matrix_frame = PublishedMatrixFrameRecord(
            source_image_pixels if has_top_down_rows(opened_preview_image.header) else source_image_pixels[::-1],
            display_pixel_cache,
            result_publication_generation,
            output_port_identifier,
        )
        display_matrix_frame.fits_header_values = opened_preview_image.header
        yield display_matrix_frame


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
    if image_frame_or_path.suffix.lower() in (NODE_IMAGE_SUFFIX, ZARR_IMAGE_SUFFIX):
        with open_working_image_pixels(image_frame_or_path, should_preserve_precision=True) as displayed_image_pixels:
            yield PublishedMatrixFrameRecord(displayed_image_pixels)
        return
    with fits.open(image_frame_or_path, mode="readonly", memmap=True, do_not_scale_image_data=True) as opened_fits_hdus:
        yield select_supported_image_hdu(opened_fits_hdus)


def _normalize_working_pixels(source_image_pixels: numpy.ndarray) -> numpy.ndarray:
    """Borrow Float32 samples and convert other formats once in working units.

    Args:
        source_image_pixels: HWC image with its original sample type.
    """
    working_image_pixels = numpy.asarray(source_image_pixels, dtype=numpy.float32)
    if source_image_pixels.dtype in (numpy.uint8, numpy.uint16):
        working_image_pixels /= numpy.iinfo(source_image_pixels.dtype).max
    return working_image_pixels


@contextmanager
def open_working_image_pixels(source_image_path: Path, *, should_preserve_precision: bool = False) -> Iterator[numpy.ndarray]:
    """Borrow working pixels until the consumer finishes reading them.

    Args:
        source_image_path: Leased node frame or library source.
        should_preserve_precision: Keep unscaled NPY display samples in their native dtype.

    Yields:
        HWC pixels. No view of these samples may outlive this scope.
    """
    if source_image_path.suffix.lower() == NODE_IMAGE_SUFFIX:
        with open_node_image_matrix(source_image_path) as mapped_image_pixels:
            if mapped_image_pixels.dtype == numpy.float32 or (
                should_preserve_precision and mapped_image_pixels.dtype not in (numpy.uint8, numpy.uint16)
            ):
                yield mapped_image_pixels
                return
            working_image_pixels = _normalize_working_pixels(mapped_image_pixels)
        with open_resource_allocation("memory",working_image_pixels.nbytes):
            yield working_image_pixels
    elif source_image_path.suffix.lower() == ZARR_IMAGE_SUFFIX:
        image_file_identity = read_media_file_identity(source_image_path, is_single_link_required=True)
        working_image_pixels = _normalize_working_pixels(read_image_array(source_image_path, image_file_identity))
        with open_resource_allocation("memory",working_image_pixels.nbytes):
            yield working_image_pixels
    else:
        with open_fits_image(source_image_path) as working_image_hdu:
            working_image_pixels = numpy.asarray(working_image_hdu.data, dtype=numpy.float32)
            yield working_image_pixels[..., None] if working_image_pixels.ndim == 2 else numpy.moveaxis(working_image_pixels, 0, -1)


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
    stored_image_bytes: int | None = None
    working_channel_count: int = 1
    is_direct_float_matrix: bool = False


def inspect_preview_input(
    input_filesystem_path: Path,
) -> tuple[PreparedWorkingImageRecord, int]:
    """Return the actual grid and reserve space only when decoding is necessary.

    Args:
        input_filesystem_path: Authorized source path to inspect without decoding.

    Returns:
        Prepared working frame metadata and estimated staged output bytes.
    """
    source_file_suffix = input_filesystem_path.suffix.lower()
    if source_file_suffix in (NODE_IMAGE_SUFFIX, ZARR_IMAGE_SUFFIX):
        stored_image_bytes = None
        is_direct_float_matrix = False
        if source_file_suffix == NODE_IMAGE_SUFFIX:
            with input_filesystem_path.open("rb") as source_image_stream:
                image_array_shape, image_sample_dtype, is_fortran_ordered = read_node_image_header(source_image_stream)
            is_direct_float_matrix = image_sample_dtype == numpy.dtype("<f4") and not is_fortran_ordered
        else:
            from ....storage.matrices import inspect_image_array

            image_file_identity = read_media_file_identity(input_filesystem_path, is_single_link_required=True)
            source_image_array = inspect_image_array(input_filesystem_path, image_file_identity)
            image_array_shape, image_sample_dtype = source_image_array.shape, source_image_array.dtype
            stored_image_bytes = image_file_identity.media_size_bytes
        image_height_pixels, image_width_pixels, image_channel_count = image_array_shape
        display_value_bounds = (0.0, 1.0)
        if image_sample_dtype.kind in "ui" and image_sample_dtype not in (numpy.uint8, numpy.uint16):
            integer_sample_limits = numpy.iinfo(image_sample_dtype)
            display_value_bounds = (float(integer_sample_limits.min), float(integer_sample_limits.max))
        return (
            PreparedWorkingImageRecord(
                input_filesystem_path, (image_width_pixels, image_height_pixels), display_value_bounds,
                stored_image_bytes, image_channel_count, is_direct_float_matrix,
            ),
            estimate_fits_output_bytes(image_height_pixels * image_width_pixels * image_channel_count * _FLOAT32_SAMPLE_BYTES),
        )
    with open_fits_image(input_filesystem_path) as opened_fits_hdu:
        source_pixel_shape = opened_fits_hdu.shape
        source_image_header = opened_fits_hdu.header
        is_working_file_required = should_convert_fits_pixels(source_image_header)
    image_height_pixels, image_width_pixels = source_pixel_shape[-2:]
    prepared_working_record = PreparedWorkingImageRecord(
        input_filesystem_path,
        (image_width_pixels, image_height_pixels),
        resolve_working_value_bounds(source_image_header),
        working_channel_count=source_pixel_shape[0] if len(source_pixel_shape)==3 else 1,
    )
    if not is_working_file_required:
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
    if source_filesystem_path.suffix.lower() in (ZARR_IMAGE_SUFFIX, NODE_IMAGE_SUFFIX):
        # Only external file-based algorithms require this exchange format.
        with open_working_image_pixels(source_filesystem_path) as working_image_pixels:
            image_pixel_planes = numpy.moveaxis(working_image_pixels, -1, 0)
            fits.writeto(destination_filesystem_path, image_pixel_planes[0] if image_pixel_planes.shape[0] == 1 else image_pixel_planes)
        return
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
