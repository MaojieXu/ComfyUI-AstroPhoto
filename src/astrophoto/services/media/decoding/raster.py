"""Inspect raster metadata and decode pixels within the import budget."""

from __future__ import annotations

import mmap
import struct
from pathlib import Path

import imagecodecs
import numpy as np
import rawpy
import tifffile
from PIL import Image

from ....domain.assets import PixelRepresentation
from .models import MediaDecodeError, MediaFacts

_PALETTE_ALPHA = (tifffile.EXTRASAMPLE.ASSOCALPHA, tifffile.EXTRASAMPLE.UNASSALPHA)


def probe_raster(path: Path, source_format: str, header: bytes, size: int) -> tuple[MediaFacts, tuple[str, ...]]:
    if source_format == "png":
        if len(header) < 26 or header[12:16] != b"IHDR":
            raise MediaDecodeError("invalid_png_header")
        if header[24] == 16 and header[25] in (2, 4, 6):
            return _probe_png16(path, header, size)
    if source_format == "tiff":
        with tifffile.TiffFile(path) as tif:
            page = tif.pages[0]
            if page.photometric == tifffile.PHOTOMETRIC.PALETTE:
                facts = _palette_facts(page, size)
                return facts, ("first_page_only",) if tif.pages.is_multipage else ()
            if page.photometric not in (tifffile.PHOTOMETRIC.MINISBLACK, tifffile.PHOTOMETRIC.RGB):
                raise MediaDecodeError("pixel_mode_not_supported")
            axes = page.axes
            dtype = page.dtype
            if dtype is None or dtype.kind not in "uif":
                raise MediaDecodeError("sample_type_not_supported")
            channels, representation = _raster_axes(page.shape, axes)
            width, height = page.imagewidth, page.imagelength
            if (page.photometric == tifffile.PHOTOMETRIC.MINISBLACK and channels not in (1, 2)) or (
                page.photometric == tifffile.PHOTOMETRIC.RGB and channels not in (3, 4)
            ):
                raise MediaDecodeError("pixel_mode_not_supported")
            bits = page.bitspersample
            bit_depth = max(bits) if isinstance(bits, tuple) else int(bits)
            properties: dict[str, object] = {"axes": axes, "pages": 1}
            if channels == 2 or channels == 4:
                properties["extra_samples"] = str(page.extrasamples)
            sample_type = dtype.name
            if dtype == np.float16:
                properties["source_bit_depth"] = bit_depth
                properties["source_sample_type"] = sample_type
                bit_depth = 32
                sample_type = "float32"
            facts = MediaFacts("tiff", size, width, height, channels, representation, bit_depth, sample_type, properties)
            return facts, ("first_page_only",) if tif.pages.is_multipage else ()
    with Image.open(path) as image:
        if image.format is None or image.format.lower() != source_format:
            raise MediaDecodeError("content_extension_mismatch")
        animated = getattr(image, "n_frames", 1) > 1
        if animated and source_format not in {"png", "webp"}:
            raise MediaDecodeError("multiple_image_frames")
        source_mode = image.mode
        mode = source_mode
        if mode == "P":
            mode = "RGBA" if image.info.get("transparency") is not None else "RGB"
        elif image.info.get("transparency") is not None:
            if mode not in {"L", "RGB"}:
                raise MediaDecodeError("pixel_mode_not_supported")
            mode = "RGBA"
        dtype, channels, representation = _pillow_mode(mode)
        width, height = image.size
        properties = {
            "mode": mode,
            "source_mode": source_mode,
            "format": source_format,
            "frames": 1,
            "alpha_channel": mode in {"LA", "RGBA"},
        }
        bits = 1 if mode == "1" else dtype.itemsize * 8
        facts = MediaFacts(source_format, size, width, height, channels, representation, bits, dtype.name, properties)
        return facts, ("first_frame_only",) if animated else ()


def probe_raw(path: Path, source_format: str, size_bytes: int) -> MediaFacts:
    try:
        with rawpy.RawPy() as raw:
            raw.open_file(str(path))
            size = raw.sizes
            # Match rawpy's visible slice, including rotated Fuji sensors.
            width = min(size.width, size.raw_width - size.left_margin)
            height = min(size.height, size.raw_height - size.top_margin)
            if width <= 0 or height <= 0:
                raise MediaDecodeError("raw_layout_unsupported")
            return MediaFacts(source_format, size_bytes, width, height, 1, "mono", 16, "uint16", {})
    except rawpy.LibRawError as exc:
        raise MediaDecodeError("raw_not_supported") from exc


def _first_frame_rect(path: Path) -> tuple[int, int, int, int]:
    # Pillow's seek(1) decodes the poster. Skip its compressed chunks instead.
    with path.open("rb") as stream:
        stream.seek(8)
        while True:
            length, kind = struct.unpack(">I4s", stream.read(8))
            if kind == b"fcTL" and length == 26:
                return struct.unpack(">4x4I", stream.read(20))
            if kind == b"IEND":
                raise MediaDecodeError("invalid_png_header")
            stream.seek(length + 4, 1)


def _probe_png16(path: Path, header: bytes, size: int) -> tuple[MediaFacts, tuple[str, ...]]:
    color_type = header[25]
    width, height = int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")
    with Image.open(path) as image:
        if image.format is None or image.format.lower() != "png":
            raise MediaDecodeError("content_extension_mismatch")
        animated = getattr(image, "n_frames", 1) > 1
        transparent = image.info.get("transparency") is not None
        default_image = bool(image.info.get("default_image"))
    channels = {2: 4 if transparent else 3, 4: 2, 6: 4}[color_type]
    rect = None
    if default_image and channels == 3:
        frame = _first_frame_rect(path)
        if frame != (width, height, 0, 0):
            rect = frame
            channels = 4
    properties: dict[str, object] = {
        "format": "png",
        "decoder": "imagecodecs",
        "frames": 1,
        "alpha_channel": channels in (2, 4),
        "animated": animated,
        "default_image": default_image,
        "color_type": color_type,
    }
    if rect:
        properties["frame_rect"] = rect
    facts = MediaFacts(
        "png",
        size,
        width,
        height,
        channels,
        "rgb" if channels == 3 else "other",
        16,
        "uint16",
        properties,
    )
    return facts, ("first_frame_only",) if animated else ()


def read_raster(path: Path, facts: MediaFacts) -> np.ndarray:
    source_format = facts.file_format
    if source_format == "tiff":
        with tifffile.TiffFile(path) as tif:
            page = tif.pages[0]
            if page.photometric == tifffile.PHOTOMETRIC.PALETTE:
                return _read_palette(page)
            array = page.asarray()

        if array.dtype == np.float16:
            array = array.astype(np.float32)
        axes = facts.media_properties["axes"]
        if axes in {"YXS", "YXC"} and array.ndim == 3:
            array = np.moveaxis(array, -1, 0)

    else:
        if source_format == "png" and facts.media_properties.get("decoder") == "imagecodecs":
            with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
                if facts.media_properties.get("animated"):
                    first_frame = 1 if facts.media_properties.get("default_image") else 0
                    array = imagecodecs.apng_decode(data, index=first_frame)
                else:
                    array = imagecodecs.png_decode(data)
            planes = np.moveaxis(array, -1, 0)
            rect = facts.media_properties.get("frame_rect")
            if isinstance(rect, tuple):
                width, height, x, y = rect
                rgba = np.zeros((4, *array.shape[:2]), dtype=np.uint16)
                rgba[:3] = planes
                rgba[3, y : y + height, x : x + width] = 65535
                return rgba
            return np.ascontiguousarray(planes)
        with Image.open(path) as image:
            # An APNG may have a separate poster before its first animation frame.
            if source_format == "png" and image.info.get("default_image"):
                image.seek(1)
            mode = facts.media_properties["mode"]
            array = np.asarray(image if image.mode == mode else image.convert(mode))

        if array.ndim == 3:
            array = np.moveaxis(array, -1, 0)
        elif array.dtype == np.bool_:
            array = array.astype(np.uint8)
    return array


def _raster_axes(shape: tuple[int, ...], axes: str) -> tuple[int, PixelRepresentation]:
    if axes == "YX" and len(shape) == 2:
        return 1, "mono"
    if axes in {"YXS", "YXC", "SYX", "CYX"} and len(shape) == 3:
        channels = shape[-1] if axes in {"YXS", "YXC"} else shape[0]
        if channels in (2, 3, 4):
            return channels, "rgb" if channels == 3 else "other"
    raise MediaDecodeError("tiff_axes_not_supported")


def _palette_facts(page: tifffile.TiffPage, size: int) -> MediaFacts:
    dtype = page.dtype
    if dtype is None or dtype.kind != "u" or dtype.itemsize > 2:
        raise MediaDecodeError("sample_type_not_supported")
    bits = page.bitspersample
    source_bit_depth = max(bits) if isinstance(bits, tuple) else int(bits)
    tag = page.tags.get(320)
    if tag is None or tag.dtype != tifffile.DATATYPE.SHORT or source_bit_depth > 16 or tag.count != 3 * (1 << source_bit_depth):
        raise MediaDecodeError("pixel_mode_not_supported")
    extras = tuple(page.extrasamples)
    if len(extras) > 1 or (extras and extras[0] not in _PALETTE_ALPHA):
        raise MediaDecodeError("pixel_mode_not_supported")
    _palette_layout(page.axes, page.shape, has_alpha=bool(extras))
    properties: dict[str, object] = {
        "axes": page.axes,
        "pages": 1,
        "photometric": "palette",
        "source_bit_depth": source_bit_depth,
        "source_sample_type": dtype.name,
    }
    if extras:
        properties["extra_samples"] = str(extras)
    channels = 4 if extras else 3
    representation: PixelRepresentation = "rgb" if channels == 3 else "other"
    return MediaFacts("tiff", size, page.imagewidth, page.imagelength, channels, representation, 16, "uint16", properties)


def _palette_layout(axes: str, shape: tuple[int, ...], *, has_alpha: bool) -> None:
    if not has_alpha:
        if axes == "YX" and len(shape) == 2:
            return
        raise MediaDecodeError("tiff_axes_not_supported")
    if axes in {"YXS", "YXC"} and len(shape) == 3 and shape[-1] == 2:
        return
    if axes in {"SYX", "CYX"} and len(shape) == 3 and shape[0] == 2:
        return
    raise MediaDecodeError("tiff_axes_not_supported")


def _read_palette(page: tifffile.TiffPage) -> np.ndarray:
    colormap = page.colormap
    if colormap is None:
        raise MediaDecodeError("pixel_mode_not_supported")
    data = np.asarray(page.asarray())
    extras = tuple(page.extrasamples)
    _palette_layout(page.axes, data.shape, has_alpha=bool(extras))
    if extras:
        if page.axes in {"YXS", "YXC"}:
            indices, alpha = data[..., 0], data[..., 1]
        else:
            indices, alpha = data[0], data[1]
    else:
        indices, alpha = data, None
    if indices.size and int(indices.max()) >= colormap.shape[1]:
        raise MediaDecodeError("pixel_mode_not_supported")
    colored = np.moveaxis(np.take(colormap, indices, axis=1), 0, -1).astype(np.uint16, copy=False)
    if alpha is not None:
        colored = np.concatenate((colored, np.asarray(alpha, dtype=np.uint16)[..., None]), axis=-1)
    return np.ascontiguousarray(np.moveaxis(colored, -1, 0))


def _pillow_mode(mode: str) -> tuple[np.dtype, int, PixelRepresentation]:
    if mode in ("1", "L"):
        return np.dtype("uint8"), 1, "mono"
    if mode in ("I;16", "I;16L", "I;16B"):
        return np.dtype("uint16"), 1, "mono"
    if mode == "I":
        return np.dtype("int32"), 1, "mono"
    if mode == "F":
        return np.dtype("float32"), 1, "mono"
    if mode == "RGB":
        return np.dtype("uint8"), 3, "rgb"
    if mode == "YCbCr":
        return np.dtype("uint8"), 3, "other"
    if mode in {"LA", "RGBA", "CMYK"}:
        channels = {"LA": 2, "RGBA": 4, "CMYK": 4}[mode]
        return np.dtype("uint8"), channels, "other"
    raise MediaDecodeError("pixel_mode_not_supported")


def raster_linearity(source_format: str) -> str:
    # Encoding family alone does not prove the source transfer function. PNG may
    # carry gAMA/ICC metadata and JPEG profiles can vary, so do not infer it here.
    return "unknown"
