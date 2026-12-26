"""Inspect raster metadata and decode pixels within the import budget."""

from __future__ import annotations

import mmap
import struct
from contextlib import nullcontext
from io import SEEK_CUR
from pathlib import Path
from typing import BinaryIO

import imagecodecs
import numpy
import rawpy
import tifffile
from PIL import Image

from ....domain.assets import PixelRepresentationKind
from .formats import PNG_IHDR_PROBE_BYTES, PNG_SIGNATURE_BYTES
from .models import MediaDecodeError, MediaProbeFactsRecord

_PALETTE_ALPHA_MODES = (tifffile.EXTRASAMPLE.ASSOCALPHA, tifffile.EXTRASAMPLE.UNASSALPHA)
_TIFF_COLOR_MAP_TAG = 320
_TIFF_CHANNEL_LAST_AXES = ("YXS", "YXC")
_TIFF_MULTICHANNEL_AXES = (*_TIFF_CHANNEL_LAST_AXES, "SYX", "CYX")
_PNG_CHUNK_HEADER = struct.Struct(">I4s")
_PNG_CHUNK_CRC_BYTES = 4
_APNG_FRAME_CONTROL_BYTES = 26
_APNG_FRAME_RECTANGLE = struct.Struct(">4x4I")
_OPAQUE_ALPHA_UINT16 = numpy.iinfo(numpy.uint16).max


def _read_tiff_bit_depth(tiff_page_record: tifffile.TiffPage) -> int:
    """Read the largest declared sample width across all planes on the page.

    Args:
        tiff_page_record: First TIFF page selected for import.
    """
    bits_per_sample = tiff_page_record.bitspersample
    return max(bits_per_sample) if isinstance(bits_per_sample, tuple) else int(bits_per_sample)


def _inspect_tiff_page(tiff_page_record: tifffile.TiffPage, file_size_bytes: int) -> MediaProbeFactsRecord:
    """Plan the decoded layout of the first TIFF page without reading pixel data.

    Args:
        tiff_page_record: Page whose photometric model and axes describe the image.
        file_size_bytes: Size of the entire source file, including ignored pages.
    """
    if tiff_page_record.photometric == tifffile.PHOTOMETRIC.PALETTE:
        return _inspect_palette_facts(tiff_page_record, file_size_bytes)
    if tiff_page_record.photometric not in (tifffile.PHOTOMETRIC.MINISBLACK, tifffile.PHOTOMETRIC.RGB):
        raise MediaDecodeError("pixel_mode_not_supported")
    tiff_axis_order = tiff_page_record.axes
    source_sample_dtype = tiff_page_record.dtype
    if source_sample_dtype is None or source_sample_dtype.kind not in "uif":
        raise MediaDecodeError("sample_type_not_supported")
    image_channel_count, pixel_value_representation = _classify_raster_axes(tiff_page_record.shape, tiff_axis_order)
    image_width_pixels = tiff_page_record.imagewidth
    image_height_pixels = tiff_page_record.imagelength
    if (tiff_page_record.photometric == tifffile.PHOTOMETRIC.MINISBLACK and image_channel_count not in (1, 2)) or (
        tiff_page_record.photometric == tifffile.PHOTOMETRIC.RGB and image_channel_count not in (3, 4)
    ):
        raise MediaDecodeError("pixel_mode_not_supported")
    stored_bit_depth = _read_tiff_bit_depth(tiff_page_record)
    format_feature_properties: dict[str, object] = {"axes": tiff_axis_order, "pages": 1}
    if image_channel_count in (2, 4):
        format_feature_properties["extra_samples"] = str(tiff_page_record.extrasamples)
    storage_sample_type = source_sample_dtype.name
    if source_sample_dtype == numpy.float16:
        format_feature_properties["source_bit_depth"] = stored_bit_depth
        format_feature_properties["source_sample_type"] = storage_sample_type
        stored_bit_depth = 32
        storage_sample_type = "float32"
    return MediaProbeFactsRecord(
        "tiff",
        file_size_bytes,
        image_width_pixels,
        image_height_pixels,
        image_channel_count,
        pixel_value_representation,
        stored_bit_depth,
        storage_sample_type,
        format_feature_properties,
    )


def probe_raster_input(
    media_file_path: Path,
    source_file_format: str,
    file_header_bytes: bytes,
    file_size_bytes: int,
) -> tuple[MediaProbeFactsRecord, tuple[str, ...]]:
    """Inspect the first raster page or animation frame without copying its pixels.

    Args:
        media_file_path: Source file path to inspect.
        source_file_format: Content-detected source format name.
        file_header_bytes: Initial bytes read from the source file.
        file_size_bytes: Source file size in bytes.

    Returns:
        Measured media facts and non-blocking import warnings.
    """
    if source_file_format == "png":
        if len(file_header_bytes) < PNG_IHDR_PROBE_BYTES or file_header_bytes[12:16] != b"IHDR":
            raise MediaDecodeError("invalid_png_header")
        if file_header_bytes[24] == 16 and file_header_bytes[25] in (2, 4, 6):
            return _inspect_png16_image(media_file_path, file_header_bytes, file_size_bytes)
    if source_file_format == "tiff":
        with tifffile.TiffFile(media_file_path) as tiff_file_handle:
            media_probe_facts = _inspect_tiff_page(tiff_file_handle.pages[0], file_size_bytes)
            probe_warning_codes = ("first_page_only",) if tiff_file_handle.pages.is_multipage else ()
            return media_probe_facts, probe_warning_codes
    with Image.open(media_file_path) as pil_image_object:
        if pil_image_object.format is None or pil_image_object.format.lower() != source_file_format:
            raise MediaDecodeError("content_extension_mismatch")
        is_animated_image = getattr(pil_image_object, "n_frames", 1) > 1
        if is_animated_image and source_file_format not in {"png", "webp"}:
            raise MediaDecodeError("multiple_image_frames")
        original_pillow_mode = pil_image_object.mode
        pillow_image_mode = original_pillow_mode
        if pillow_image_mode == "P":
            pillow_image_mode = "RGBA" if pil_image_object.info.get("transparency") is not None else "RGB"
        elif pil_image_object.info.get("transparency") is not None:
            if pillow_image_mode not in {"L", "RGB"}:
                raise MediaDecodeError("pixel_mode_not_supported")
            pillow_image_mode = "RGBA"
        decoded_sample_dtype, image_channel_count, pixel_value_representation = _classify_pillow_mode(pillow_image_mode)
        image_width_pixels, image_height_pixels = pil_image_object.size
        format_feature_properties = {
            "mode": pillow_image_mode,
            "source_mode": original_pillow_mode,
            "format": source_file_format,
            "frames": 1,
            "alpha_channel": pillow_image_mode in {"LA", "RGBA"},
        }
        sample_bit_depth = 1 if pillow_image_mode == "1" else decoded_sample_dtype.itemsize * 8
        media_probe_facts = MediaProbeFactsRecord(
            source_file_format,
            file_size_bytes,
            image_width_pixels,
            image_height_pixels,
            image_channel_count,
            pixel_value_representation,
            sample_bit_depth,
            decoded_sample_dtype.name,
            format_feature_properties,
        )
        return media_probe_facts, ("first_frame_only",) if is_animated_image else ()


def probe_raw_input(
    media_file_path: Path,
    source_file_format: str,
    file_size_bytes: int,
) -> MediaProbeFactsRecord:
    """Inspect visible raw sensor dimensions without decoding pixel arrays.

    Args:
        media_file_path: Source raw file path to inspect.
        source_file_format: Camera format suggested by the original suffix.
        file_size_bytes: Source file size in bytes.

    Returns:
        Measured facts for the visible raw sensor region.
    """
    try:
        with rawpy.RawPy() as raw_media_input:
            raw_media_input.open_file(str(media_file_path))
            raw_image_sizes = raw_media_input.sizes
            # Match rawpy's visible slice, including rotated Fuji sensors.
            image_width_pixels = min(
                raw_image_sizes.width,
                raw_image_sizes.raw_width - raw_image_sizes.left_margin,
            )
            image_height_pixels = min(
                raw_image_sizes.height,
                raw_image_sizes.raw_height - raw_image_sizes.top_margin,
            )
            if image_width_pixels <= 0 or image_height_pixels <= 0:
                raise MediaDecodeError("raw_layout_unsupported")
            return MediaProbeFactsRecord(
                source_file_format,
                file_size_bytes,
                image_width_pixels,
                image_height_pixels,
                1,
                "mono",
                16,
                "uint16",
                {},
            )
    except rawpy.LibRawError as raw_decode_failure:
        raise MediaDecodeError("raw_not_supported") from raw_decode_failure


def _read_first_frame_rectangle(media_file_path: Path) -> tuple[int, int, int, int]:
    """Read the first APNG frame rectangle without decoding its poster.

    Args:
        media_file_path: PNG file path whose chunk stream is inspected.
    """
    # Pillow's seek(1) decodes the poster. Skip its compressed chunks instead.
    with media_file_path.open("rb") as source_stream_handle:
        source_stream_handle.seek(len(PNG_SIGNATURE_BYTES))
        while True:
            png_chunk_size_bytes, png_chunk_type = _PNG_CHUNK_HEADER.unpack(source_stream_handle.read(_PNG_CHUNK_HEADER.size))
            if png_chunk_type == b"fcTL" and png_chunk_size_bytes == _APNG_FRAME_CONTROL_BYTES:
                return _APNG_FRAME_RECTANGLE.unpack(source_stream_handle.read(_APNG_FRAME_RECTANGLE.size))
            if png_chunk_type == b"IEND":
                raise MediaDecodeError("invalid_png_header")
            source_stream_handle.seek(png_chunk_size_bytes + _PNG_CHUNK_CRC_BYTES, SEEK_CUR)


def _inspect_png16_image(
    media_file_path: Path,
    file_header_bytes: bytes,
    file_size_bytes: int,
) -> tuple[MediaProbeFactsRecord, tuple[str, ...]]:
    """Inspect a 16-bit PNG or APNG first-frame layout.

    Args:
        media_file_path: PNG file path to inspect.
        file_header_bytes: Initial PNG header bytes containing IHDR fields.
        file_size_bytes: Source file size in bytes.

    Returns:
        Measured 16-bit PNG facts and non-blocking import warnings.
    """
    png_color_type = file_header_bytes[25]
    image_width_pixels = int.from_bytes(file_header_bytes[16:20], "big")
    image_height_pixels = int.from_bytes(file_header_bytes[20:24], "big")
    with Image.open(media_file_path) as pil_image_object:
        if pil_image_object.format is None or pil_image_object.format.lower() != "png":
            raise MediaDecodeError("content_extension_mismatch")
        is_animated_png = getattr(pil_image_object, "n_frames", 1) > 1
        has_image_transparency = pil_image_object.info.get("transparency") is not None
        has_default_image = bool(pil_image_object.info.get("default_image"))
    image_channel_count = {
        2: 4 if has_image_transparency else 3,
        4: 2,
        6: 4,
    }[png_color_type]
    apng_frame_rectangle = None
    if has_default_image and image_channel_count == 3:
        first_frame_rectangle = _read_first_frame_rectangle(media_file_path)
        if first_frame_rectangle != (image_width_pixels, image_height_pixels, 0, 0):
            apng_frame_rectangle = first_frame_rectangle
            image_channel_count = 4
    format_feature_properties: dict[str, object] = {
        "format": "png",
        "decoder": "imagecodecs",
        "frames": 1,
        "alpha_channel": image_channel_count in (2, 4),
        "animated": is_animated_png,
        "default_image": has_default_image,
        "color_type": png_color_type,
    }
    if apng_frame_rectangle:
        format_feature_properties["frame_rect"] = apng_frame_rectangle
    media_probe_facts = MediaProbeFactsRecord(
        "png",
        file_size_bytes,
        image_width_pixels,
        image_height_pixels,
        image_channel_count,
        "rgb" if image_channel_count == 3 else "other",
        16,
        "uint16",
        format_feature_properties,
    )
    probe_warning_codes = ("first_frame_only",) if is_animated_png else ()
    return media_probe_facts, probe_warning_codes


def read_raster_pixels(
    media_path_or_stream: BinaryIO | Path,
    media_probe_facts: MediaProbeFactsRecord,
) -> numpy.ndarray:
    """Decode raster pixels from an authorized path or verified binary stream.

    Args:
        media_path_or_stream: Authorized path or caller-owned binary stream.
        media_probe_facts: Facts captured by the preview probe.

    Returns:
        A grayscale plane or an array with the channel axis first.
    """
    source_file_format = media_probe_facts.media_file_format
    if source_file_format == "tiff":
        with tifffile.TiffFile(media_path_or_stream) as tiff_file_handle:
            tiff_page_record = tiff_file_handle.pages[0]
            if tiff_page_record.photometric == tifffile.PHOTOMETRIC.PALETTE:
                return _read_palette_pixels(tiff_page_record)
            pixel_sample_array = tiff_page_record.asarray()

        if pixel_sample_array.dtype == numpy.float16:
            pixel_sample_array = pixel_sample_array.astype(numpy.float32)
        tiff_axis_order = media_probe_facts.media_format_properties["axes"]
        if tiff_axis_order in _TIFF_CHANNEL_LAST_AXES and pixel_sample_array.ndim == 3:
            pixel_sample_array = numpy.moveaxis(pixel_sample_array, -1, 0)

    else:
        if source_file_format == "png" and media_probe_facts.media_format_properties.get("decoder") == "imagecodecs":
            png_stream_context = (
                media_path_or_stream.open("rb") if isinstance(media_path_or_stream, Path) else nullcontext(media_path_or_stream)
            )
            with (
                png_stream_context as source_file_stream,
                mmap.mmap(source_file_stream.fileno(), 0, access=mmap.ACCESS_READ) as png_file_mapping,
            ):
                pixel_sample_array = _decode_png_mapping(png_file_mapping, media_probe_facts)
            channel_pixel_planes = numpy.moveaxis(pixel_sample_array, -1, 0)
            apng_frame_rectangle = media_probe_facts.media_format_properties.get("frame_rect")
            if isinstance(apng_frame_rectangle, tuple):
                (
                    frame_width_pixels,
                    frame_height_pixels,
                    frame_x_offset_pixels,
                    frame_y_offset_pixels,
                ) = apng_frame_rectangle
                rgba_pixel_array = numpy.zeros(
                    (4, *pixel_sample_array.shape[:2]),
                    dtype=numpy.uint16,
                )
                rgba_pixel_array[:3] = channel_pixel_planes
                rgba_pixel_array[
                    3,
                    frame_y_offset_pixels : frame_y_offset_pixels + frame_height_pixels,
                    frame_x_offset_pixels : frame_x_offset_pixels + frame_width_pixels,
                ] = _OPAQUE_ALPHA_UINT16
                return rgba_pixel_array
            return numpy.ascontiguousarray(channel_pixel_planes)
        with Image.open(media_path_or_stream) as pil_image_object:
            # An APNG may have a separate poster before its first animation frame.
            if source_file_format == "png" and pil_image_object.info.get("default_image"):
                pil_image_object.seek(1)
            pillow_image_mode = media_probe_facts.media_format_properties["mode"]
            pixel_sample_array = numpy.asarray(
                pil_image_object if pil_image_object.mode == pillow_image_mode else pil_image_object.convert(pillow_image_mode)
            )

        if pixel_sample_array.ndim == 3:
            pixel_sample_array = numpy.moveaxis(pixel_sample_array, -1, 0)
        elif pixel_sample_array.dtype == numpy.bool_:
            pixel_sample_array = pixel_sample_array.astype(numpy.uint8)
    return pixel_sample_array


def _decode_png_mapping(
    png_file_mapping: mmap.mmap,
    media_probe_facts: MediaProbeFactsRecord,
) -> numpy.ndarray:
    """Decode one PNG or selected APNG frame from an existing mmap.

    Args:
        png_file_mapping: Read-only mmap containing the PNG file bytes.
        media_probe_facts: Probe facts selecting the first stored frame.
    """
    if media_probe_facts.media_format_properties.get("animated"):
        animation_frame_index = 1 if media_probe_facts.media_format_properties.get("default_image") else 0
        return imagecodecs.apng_decode(
            png_file_mapping,
            index=animation_frame_index,
        )
    return imagecodecs.png_decode(png_file_mapping)


def _classify_raster_axes(
    pixel_array_shape: tuple[int, ...],
    tiff_axis_order: str,
) -> tuple[int, PixelRepresentationKind]:
    """Classify a supported TIFF axis order into channel count and representation.

    Args:
        pixel_array_shape: Shape reported by the TIFF page.
        tiff_axis_order: TIFF stored-axis order string.
    """
    if tiff_axis_order == "YX" and len(pixel_array_shape) == 2:
        return 1, "mono"
    if len(pixel_array_shape) == 3 and tiff_axis_order in _TIFF_MULTICHANNEL_AXES:
        image_channel_count = pixel_array_shape[-1] if tiff_axis_order in _TIFF_CHANNEL_LAST_AXES else pixel_array_shape[0]
        if image_channel_count in (2, 3, 4):
            return (
                image_channel_count,
                "rgb" if image_channel_count == 3 else "other",
            )
    raise MediaDecodeError("tiff_axes_not_supported")


def _inspect_palette_facts(
    tiff_page_record: tifffile.TiffPage,
    file_size_bytes: int,
) -> MediaProbeFactsRecord:
    """Inspect palette storage before lossless expansion to sixteen-bit color.

    Args:
        tiff_page_record: First page of the source TIFF image.
        file_size_bytes: Source file size in bytes.

    Returns:
        Facts for the expanded RGB or RGBA pixel representation.
    """
    palette_index_dtype = tiff_page_record.dtype
    if palette_index_dtype is None or palette_index_dtype.kind != "u" or palette_index_dtype.itemsize > 2:
        raise MediaDecodeError("sample_type_not_supported")
    source_sample_bit_depth = _read_tiff_bit_depth(tiff_page_record)
    palette_tag_record = tiff_page_record.tags.get(_TIFF_COLOR_MAP_TAG)
    if (
        palette_tag_record is None
        or palette_tag_record.dtype != tifffile.DATATYPE.SHORT
        or source_sample_bit_depth > 16
        or palette_tag_record.count != 3 * (1 << source_sample_bit_depth)
    ):
        raise MediaDecodeError("pixel_mode_not_supported")
    extra_sample_modes = tuple(tiff_page_record.extrasamples)
    if len(extra_sample_modes) > 1 or (extra_sample_modes and extra_sample_modes[0] not in _PALETTE_ALPHA_MODES):
        raise MediaDecodeError("pixel_mode_not_supported")
    _validate_palette_layout(
        tiff_page_record.axes,
        tiff_page_record.shape,
        has_alpha_channel=bool(extra_sample_modes),
    )
    format_feature_properties: dict[str, object] = {
        "axes": tiff_page_record.axes,
        "pages": 1,
        "photometric": "palette",
        "source_bit_depth": source_sample_bit_depth,
        "source_sample_type": palette_index_dtype.name,
    }
    if extra_sample_modes:
        format_feature_properties["extra_samples"] = str(extra_sample_modes)
    image_channel_count = 4 if extra_sample_modes else 3
    pixel_value_representation: PixelRepresentationKind = "rgb" if image_channel_count == 3 else "other"
    return MediaProbeFactsRecord(
        "tiff",
        file_size_bytes,
        tiff_page_record.imagewidth,
        tiff_page_record.imagelength,
        image_channel_count,
        pixel_value_representation,
        16,
        "uint16",
        format_feature_properties,
    )


def _validate_palette_layout(
    tiff_axis_order: str,
    pixel_array_shape: tuple[int, ...],
    *,
    has_alpha_channel: bool,
) -> None:
    """Reject palette pixel layouts that cannot be expanded losslessly.

    Args:
        tiff_axis_order: TIFF stored-axis order string.
        pixel_array_shape: Shape reported by the TIFF page.
        has_alpha_channel: Whether the palette contains a transparency plane.
    """
    stored_channel_count, _ = _classify_raster_axes(pixel_array_shape, tiff_axis_order)
    if stored_channel_count != (2 if has_alpha_channel else 1):
        raise MediaDecodeError("tiff_axes_not_supported")


def _read_palette_pixels(tiff_page_record: tifffile.TiffPage) -> numpy.ndarray:
    """Expand indexed palette values into exact sixteen-bit color pixels.

    Args:
        tiff_page_record: First TIFF page containing the palette and indices.
    """
    palette_color_map = tiff_page_record.colormap
    if palette_color_map is None:
        raise MediaDecodeError("pixel_mode_not_supported")
    indexed_pixel_array = numpy.asarray(tiff_page_record.asarray())
    extra_sample_modes = tuple(tiff_page_record.extrasamples)
    _validate_palette_layout(
        tiff_page_record.axes,
        indexed_pixel_array.shape,
        has_alpha_channel=bool(extra_sample_modes),
    )
    if extra_sample_modes:
        if tiff_page_record.axes in _TIFF_CHANNEL_LAST_AXES:
            pixel_index_grid = indexed_pixel_array[..., 0]
            alpha_pixel_array = indexed_pixel_array[..., 1]
        else:
            pixel_index_grid = indexed_pixel_array[0]
            alpha_pixel_array = indexed_pixel_array[1]
    else:
        pixel_index_grid = indexed_pixel_array
        alpha_pixel_array = None
    if pixel_index_grid.size and int(pixel_index_grid.max()) >= palette_color_map.shape[1]:
        raise MediaDecodeError("pixel_mode_not_supported")
    # The color table is already channel-first, as required by the FITS writer.
    expanded_palette_pixels = numpy.take(palette_color_map, pixel_index_grid, axis=1).astype(numpy.uint16, copy=False)
    if alpha_pixel_array is not None:
        expanded_palette_pixels = numpy.concatenate(
            (
                expanded_palette_pixels,
                numpy.asarray(alpha_pixel_array, dtype=numpy.uint16)[None, ...],
            ),
            axis=0,
        )
    return numpy.ascontiguousarray(expanded_palette_pixels)


def _classify_pillow_mode(
    pillow_image_mode: str,
) -> tuple[numpy.dtype, int, PixelRepresentationKind]:
    """Classify a Pillow image mode into storage dtype and channel count.

    Args:
        pillow_image_mode: Effective Pillow mode name after transparency expansion.
    """
    if pillow_image_mode in ("1", "L"):
        return numpy.dtype("uint8"), 1, "mono"
    if pillow_image_mode in ("I;16", "I;16L", "I;16B"):
        return numpy.dtype("uint16"), 1, "mono"
    if pillow_image_mode == "I":
        return numpy.dtype("int32"), 1, "mono"
    if pillow_image_mode == "F":
        return numpy.dtype("float32"), 1, "mono"
    if pillow_image_mode == "RGB":
        return numpy.dtype("uint8"), 3, "rgb"
    if pillow_image_mode == "YCbCr":
        return numpy.dtype("uint8"), 3, "other"
    if pillow_image_mode in {"LA", "RGBA", "CMYK"}:
        image_channel_count = {"LA": 2, "RGBA": 4, "CMYK": 4}[pillow_image_mode]
        return numpy.dtype("uint8"), image_channel_count, "other"
    raise MediaDecodeError("pixel_mode_not_supported")
