"""Inspect raster metadata and decode pixels within the import budget."""

from __future__ import annotations

import mmap
import struct
from pathlib import Path
from typing import BinaryIO

import imagecodecs
import numpy
import rawpy
import tifffile
from PIL import Image

from ....domain.assets import PixelRepresentationKind
from .models import MediaDecodeError, MediaProbeFactsRecord

_PALETTE_ALPHA_MODES = (tifffile.EXTRASAMPLE.ASSOCALPHA, tifffile.EXTRASAMPLE.UNASSALPHA)


def probe_raster_input(
    media_file_path: Path,
    source_file_format: str,
    file_header_bytes: bytes,
    file_size_bytes: int,
) -> tuple[MediaProbeFactsRecord, tuple[str, ...]]:
    """Inspect raster or raw metadata without copying decoded pixels.

    Args:
        media_file_path: Source file path to inspect.
        source_file_format: Content-detected source format name.
        file_header_bytes: Initial bytes read from the source file.
        file_size_bytes: Source file size in bytes.

    Returns:
        Measured media facts and non-blocking import warnings.
    """
    if source_file_format == "png":
        if len(file_header_bytes) < 26 or file_header_bytes[12:16] != b"IHDR":
            raise MediaDecodeError("invalid_png_header")
        if file_header_bytes[24] == 16 and file_header_bytes[25] in (2, 4, 6):
            return _inspect_png16_image(media_file_path, file_header_bytes, file_size_bytes)
    if source_file_format == "tiff":
        with tifffile.TiffFile(media_file_path) as tiff_file_handle:
            tiff_page_record = tiff_file_handle.pages[0]
            if tiff_page_record.photometric == tifffile.PHOTOMETRIC.PALETTE:
                media_probe_facts = _inspect_palette_facts(tiff_page_record, file_size_bytes)
                probe_warning_codes = ("first_page_only",) if tiff_file_handle.pages.is_multipage else ()
                return media_probe_facts, probe_warning_codes
            if tiff_page_record.photometric not in (
                tifffile.PHOTOMETRIC.MINISBLACK,
                tifffile.PHOTOMETRIC.RGB,
            ):
                raise MediaDecodeError("pixel_mode_not_supported")
            tiff_axes_name = tiff_page_record.axes
            sample_dtype_name = tiff_page_record.dtype
            if sample_dtype_name is None or sample_dtype_name.kind not in "uif":
                raise MediaDecodeError("sample_type_not_supported")
            image_channel_count, pixel_value_representation = _classify_raster_axes(
                tiff_page_record.shape,
                tiff_axes_name,
            )
            image_width_pixels = tiff_page_record.imagewidth
            image_height_pixels = tiff_page_record.imagelength
            if (tiff_page_record.photometric == tifffile.PHOTOMETRIC.MINISBLACK and image_channel_count not in (1, 2)) or (
                tiff_page_record.photometric == tifffile.PHOTOMETRIC.RGB and image_channel_count not in (3, 4)
            ):
                raise MediaDecodeError("pixel_mode_not_supported")
            sample_bit_depth = tiff_page_record.bitspersample
            sample_bit_depth = max(sample_bit_depth) if isinstance(sample_bit_depth, tuple) else int(sample_bit_depth)
            format_feature_properties: dict[str, object] = {
                "axes": tiff_axes_name,
                "pages": 1,
            }
            if image_channel_count in (2, 4):
                format_feature_properties["extra_samples"] = str(tiff_page_record.extrasamples)
            storage_sample_type = sample_dtype_name.name
            if sample_dtype_name == numpy.float16:
                format_feature_properties["source_bit_depth"] = sample_bit_depth
                format_feature_properties["source_sample_type"] = storage_sample_type
                sample_bit_depth = 32
                storage_sample_type = "float32"
            media_probe_facts = MediaProbeFactsRecord(
                "tiff",
                file_size_bytes,
                image_width_pixels,
                image_height_pixels,
                image_channel_count,
                pixel_value_representation,
                sample_bit_depth,
                storage_sample_type,
                format_feature_properties,
            )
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
        sample_dtype_name, image_channel_count, pixel_value_representation = _classify_pillow_mode(pillow_image_mode)
        image_width_pixels, image_height_pixels = pil_image_object.size
        format_feature_properties = {
            "mode": pillow_image_mode,
            "source_mode": original_pillow_mode,
            "format": source_file_format,
            "frames": 1,
            "alpha_channel": pillow_image_mode in {"LA", "RGBA"},
        }
        sample_bit_depth = 1 if pillow_image_mode == "1" else sample_dtype_name.itemsize * 8
        media_probe_facts = MediaProbeFactsRecord(
            source_file_format,
            file_size_bytes,
            image_width_pixels,
            image_height_pixels,
            image_channel_count,
            pixel_value_representation,
            sample_bit_depth,
            sample_dtype_name.name,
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
        source_file_format: Content-detected raw format name.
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
        source_stream_handle.seek(8)
        while True:
            png_chunk_size_bytes, png_chunk_type = struct.unpack(
                ">I4s",
                source_stream_handle.read(8),
            )
            if png_chunk_type == b"fcTL" and png_chunk_size_bytes == 26:
                return struct.unpack(">4x4I", source_stream_handle.read(20))
            if png_chunk_type == b"IEND":
                raise MediaDecodeError("invalid_png_header")
            source_stream_handle.seek(png_chunk_size_bytes + 4, 1)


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
        selected_animation_frame = _read_first_frame_rectangle(media_file_path)
        if selected_animation_frame != (image_width_pixels, image_height_pixels, 0, 0):
            apng_frame_rectangle = selected_animation_frame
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
    media_input_stream: BinaryIO | Path,
    media_probe_facts: MediaProbeFactsRecord,
) -> numpy.ndarray:
    """Decode raster pixels from an authorized path or verified binary stream.

    Args:
        media_input_stream: Authorized path or caller-owned binary stream.
        media_probe_facts: Facts captured by the preview probe.

    Returns:
        Decoded pixels in channel-first storage layout.
    """
    source_file_format = media_probe_facts.media_file_format
    if source_file_format == "tiff":
        with tifffile.TiffFile(media_input_stream) as tiff_file_handle:
            tiff_page_record = tiff_file_handle.pages[0]
            if tiff_page_record.photometric == tifffile.PHOTOMETRIC.PALETTE:
                return _read_palette_pixels(tiff_page_record)
            pixel_sample_array = tiff_page_record.asarray()

        if pixel_sample_array.dtype == numpy.float16:
            pixel_sample_array = pixel_sample_array.astype(numpy.float32)
        tiff_axes_name = media_probe_facts.media_format_properties["axes"]
        if tiff_axes_name in {"YXS", "YXC"} and pixel_sample_array.ndim == 3:
            pixel_sample_array = numpy.moveaxis(pixel_sample_array, -1, 0)

    else:
        if source_file_format == "png" and media_probe_facts.media_format_properties.get("decoder") == "imagecodecs":
            if isinstance(media_input_stream, Path):
                with (
                    media_input_stream.open("rb") as source_stream_handle,
                    mmap.mmap(
                        source_stream_handle.fileno(),
                        0,
                        access=mmap.ACCESS_READ,
                    ) as media_sample_data,
                ):
                    pixel_sample_array = _decode_png_mapping(
                        media_sample_data,
                        media_probe_facts,
                    )
            else:
                with mmap.mmap(
                    media_input_stream.fileno(),
                    0,
                    access=mmap.ACCESS_READ,
                ) as media_sample_data:
                    pixel_sample_array = _decode_png_mapping(
                        media_sample_data,
                        media_probe_facts,
                    )
            channel_pixel_planes = numpy.moveaxis(pixel_sample_array, -1, 0)
            apng_frame_rectangle = media_probe_facts.media_format_properties.get("frame_rect")
            if isinstance(apng_frame_rectangle, tuple):
                (
                    image_width_pixels,
                    image_height_pixels,
                    rectangle_x_offset,
                    rectangle_y_offset,
                ) = apng_frame_rectangle
                rgba_pixel_array = numpy.zeros(
                    (4, *pixel_sample_array.shape[:2]),
                    dtype=numpy.uint16,
                )
                rgba_pixel_array[:3] = channel_pixel_planes
                rgba_pixel_array[
                    3,
                    rectangle_y_offset : rectangle_y_offset + image_height_pixels,
                    rectangle_x_offset : rectangle_x_offset + image_width_pixels,
                ] = 65535
                return rgba_pixel_array
            return numpy.ascontiguousarray(channel_pixel_planes)
        with Image.open(media_input_stream) as pil_image_object:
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
    media_sample_data: mmap.mmap,
    media_probe_facts: MediaProbeFactsRecord,
) -> numpy.ndarray:
    """Decode one PNG or selected APNG frame from an existing mmap.

    Args:
        media_sample_data: Read-only mmap containing the PNG file bytes.
        media_probe_facts: Probe facts selecting the first stored frame.
    """
    if media_probe_facts.media_format_properties.get("animated"):
        selected_animation_frame = 1 if media_probe_facts.media_format_properties.get("default_image") else 0
        return imagecodecs.apng_decode(
            media_sample_data,
            index=selected_animation_frame,
        )
    return imagecodecs.png_decode(media_sample_data)


def _classify_raster_axes(
    pixel_array_shape: tuple[int, ...],
    tiff_axes_name: str,
) -> tuple[int, PixelRepresentationKind]:
    """Classify a supported TIFF axis order into channel count and representation.

    Args:
        pixel_array_shape: Shape reported by the TIFF page.
        tiff_axes_name: TIFF stored-axis order string.
    """
    if tiff_axes_name == "YX" and len(pixel_array_shape) == 2:
        return 1, "mono"
    if tiff_axes_name in {"YXS", "YXC", "SYX", "CYX"} and len(pixel_array_shape) == 3:
        image_channel_count = pixel_array_shape[-1] if tiff_axes_name in {"YXS", "YXC"} else pixel_array_shape[0]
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
    sample_dtype_name = tiff_page_record.dtype
    if sample_dtype_name is None or sample_dtype_name.kind != "u" or sample_dtype_name.itemsize > 2:
        raise MediaDecodeError("sample_type_not_supported")
    sample_bit_depth = tiff_page_record.bitspersample
    source_sample_bit_depth = max(sample_bit_depth) if isinstance(sample_bit_depth, tuple) else int(sample_bit_depth)
    palette_tag_record = tiff_page_record.tags.get(320)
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
        "source_sample_type": sample_dtype_name.name,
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
    tiff_axes_name: str,
    pixel_array_shape: tuple[int, ...],
    *,
    has_alpha_channel: bool,
) -> None:
    """Reject palette pixel layouts that cannot be expanded losslessly.

    Args:
        tiff_axes_name: TIFF stored-axis order string.
        pixel_array_shape: Shape reported by the TIFF page.
        has_alpha_channel: Whether the palette contains a transparency plane.
    """
    if not has_alpha_channel:
        if tiff_axes_name == "YX" and len(pixel_array_shape) == 2:
            return
        raise MediaDecodeError("tiff_axes_not_supported")
    if tiff_axes_name in {"YXS", "YXC"} and len(pixel_array_shape) == 3 and pixel_array_shape[-1] == 2:
        return
    if tiff_axes_name in {"SYX", "CYX"} and len(pixel_array_shape) == 3 and pixel_array_shape[0] == 2:
        return
    raise MediaDecodeError("tiff_axes_not_supported")


def _read_palette_pixels(tiff_page_record: tifffile.TiffPage) -> numpy.ndarray:
    """Expand indexed palette values into exact sixteen-bit color pixels.

    Args:
        tiff_page_record: First TIFF page containing the palette and indices.
    """
    palette_color_map = tiff_page_record.colormap
    if palette_color_map is None:
        raise MediaDecodeError("pixel_mode_not_supported")
    media_sample_data = numpy.asarray(tiff_page_record.asarray())
    extra_sample_modes = tuple(tiff_page_record.extrasamples)
    _validate_palette_layout(
        tiff_page_record.axes,
        media_sample_data.shape,
        has_alpha_channel=bool(extra_sample_modes),
    )
    if extra_sample_modes:
        if tiff_page_record.axes in {"YXS", "YXC"}:
            pixel_index_grid = media_sample_data[..., 0]
            alpha_pixel_array = media_sample_data[..., 1]
        else:
            pixel_index_grid = media_sample_data[0]
            alpha_pixel_array = media_sample_data[1]
    else:
        pixel_index_grid = media_sample_data
        alpha_pixel_array = None
    if pixel_index_grid.size and int(pixel_index_grid.max()) >= palette_color_map.shape[1]:
        raise MediaDecodeError("pixel_mode_not_supported")
    expanded_palette_pixels = numpy.moveaxis(
        numpy.take(palette_color_map, pixel_index_grid, axis=1),
        0,
        -1,
    ).astype(numpy.uint16, copy=False)
    if alpha_pixel_array is not None:
        expanded_palette_pixels = numpy.concatenate(
            (
                expanded_palette_pixels,
                numpy.asarray(alpha_pixel_array, dtype=numpy.uint16)[..., None],
            ),
            axis=-1,
        )
    return numpy.ascontiguousarray(numpy.moveaxis(expanded_palette_pixels, -1, 0))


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
