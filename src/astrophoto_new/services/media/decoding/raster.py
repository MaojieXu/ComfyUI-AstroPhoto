"""Inspect raster metadata and decode pixels within the import budget."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rawpy
import tifffile
from PIL import Image

from ....domain.assets import PixelRepresentation
from .models import MediaDecodeError, MediaFacts


def probe_raster(path: Path, source_format: str, header: bytes, size: int) -> tuple[MediaFacts, tuple[str, ...]]:
    if source_format == "png":
        if len(header) < 26 or header[12:16] != b"IHDR":
            raise MediaDecodeError("invalid_png_header")
        if header[24] == 16 and header[25] in (2, 4, 6):
            raise MediaDecodeError("pixel_mode_not_supported")
    if source_format == "tiff":
        with tifffile.TiffFile(path) as tif:
            page = tif.pages[0]
            if page.photometric not in (tifffile.PHOTOMETRIC.MINISBLACK, tifffile.PHOTOMETRIC.RGB):
                raise MediaDecodeError("pixel_mode_not_supported")
            axes = page.axes
            dtype = page.dtype
            if dtype is None or dtype.kind not in "uif" or dtype == np.float16:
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
            facts = MediaFacts("tiff", size, width, height, channels, representation, bit_depth, dtype.name, properties)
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
            if size.width <= 0 or size.height <= 0:
                raise MediaDecodeError("raw_layout_unsupported")
            return MediaFacts(source_format, size_bytes, size.width, size.height, 1, "mono", 16, "uint16", {})
    except rawpy.LibRawError as exc:
        raise MediaDecodeError("raw_not_supported") from exc


def read_raster(path: Path, facts: MediaFacts) -> np.ndarray:
    source_format = facts.file_format
    if source_format == "tiff":
        with tifffile.TiffFile(path) as tif:
            array = tif.pages[0].asarray()

        axes = facts.media_properties["axes"]
        if axes in {"YXS", "YXC"} and array.ndim == 3:
            array = np.moveaxis(array, -1, 0)

    else:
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
