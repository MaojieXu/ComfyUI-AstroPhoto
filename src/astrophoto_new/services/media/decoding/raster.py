"""Inspect raster metadata and decode pixels within the import budget."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import tifffile
from astropy import __version__ as ASTROPY_VERSION
from PIL import Image
from PIL import __version__ as PILLOW_VERSION

from ....domain.assets import PixelRepresentation
from .models import MediaDecodeError, MediaFacts


def probe_raster(path: Path, source_format: str) -> MediaFacts:
    if source_format == "png":
        with path.open("rb") as stream:
            header = stream.read(26)
        if len(header) < 26 or header[12:16] != b"IHDR":
            raise MediaDecodeError("invalid_png_header")
        if header[24] == 16 and header[25] in (2, 4, 6):
            raise MediaDecodeError("pixel_mode_not_supported")
    if source_format == "tiff":
        with tifffile.TiffFile(path) as tif:
            if tif.pages[0].photometric not in (tifffile.PHOTOMETRIC.MINISBLACK, tifffile.PHOTOMETRIC.RGB):
                raise MediaDecodeError("pixel_mode_not_supported")
            if len(tif.pages) != 1 or len(tif.series) != 1:
                raise MediaDecodeError("multiple_tiff_images")
            series = tif.series[0]
            array_shape = tuple(int(value) for value in series.shape)
            axes = str(series.axes)
            dtype = np.dtype(series.dtype)
            channels, representation = _raster_axes(array_shape, axes)
            width, height = _shape_dimensions(array_shape, axes, channels)
            page = tif.pages[0]
            if (page.photometric == tifffile.PHOTOMETRIC.MINISBLACK and channels not in (1, 2)) or (
                page.photometric == tifffile.PHOTOMETRIC.RGB and channels not in (3, 4)
            ):
                raise MediaDecodeError("pixel_mode_not_supported")
            profile_tag = page.tags.get(34675)
            profile = bytes(profile_tag.value) if profile_tag is not None else None
            bits = page.bitspersample
            bit_depth = max(bits) if isinstance(bits, tuple) else int(bits)
            properties: dict[str, object] = {"axes": axes, "pages": 1}
            if channels == 2 or channels == 4:
                properties["extra_samples"] = str(page.extrasamples)
            if profile:
                properties["icc_profile_sha256"] = hashlib.sha256(profile).hexdigest()
                properties["icc_profile_embedded_on_conversion"] = True
            return MediaFacts("tiff", path.stat().st_size, width, height, channels, representation, None, bit_depth, dtype.name, properties)
    with Image.open(path) as image:
        _check_pillow_pixel_limit(image)
        if image.format is None or image.format.lower() != source_format:
            raise MediaDecodeError("content_extension_mismatch")
        if getattr(image, "n_frames", 1) != 1:
            raise MediaDecodeError("multiple_image_frames")
        source_mode = image.mode
        mode = source_mode
        if mode == "P":
            mode = "RGBA" if image.info.get("transparency") is not None else "RGB"
        elif image.info.get("transparency") is not None:
            if mode not in {"L", "RGB"}:
                raise MediaDecodeError("pixel_mode_not_supported")
            mode = "RGBA"
        if mode not in {"1", "L", "LA", "I;16", "I;16L", "I;16B", "I", "F", "RGB", "RGBA", "CMYK", "YCbCr"}:
            raise MediaDecodeError("pixel_mode_not_supported")
        dtype, channels, representation = _pillow_mode(mode)
        width, height = image.size
        properties = {
            "mode": mode,
            "source_mode": source_mode,
            "format": source_format,
            "frames": 1,
            "alpha_channel": mode in {"LA", "RGBA"},
        }
        profile = image.info.get("icc_profile")
        if profile:
            properties["icc_profile_sha256"] = hashlib.sha256(profile).hexdigest()
            properties["icc_profile_embedded_on_conversion"] = True
        bits = 1 if mode == "1" else dtype.itemsize * 8
        return MediaFacts(source_format, path.stat().st_size, width, height, channels, representation, None, bits, dtype.name, properties)


def read_raster(
    path: Path, source_format: str, *, max_decoded_bytes: int | None = None
) -> tuple[np.ndarray, MediaFacts, str, bytes | None]:
    facts = probe_raster(path, source_format)
    estimate = facts.estimated_decoded_bytes
    if max_decoded_bytes is not None and (estimate is None or estimate > max_decoded_bytes):
        raise MediaDecodeError("decoded_memory_limit")
    if source_format == "tiff":
        array = tifffile.imread(path)
        decoder = "tifffile"
        with tifffile.TiffFile(path) as tif:
            axes = str(tif.series[0].axes)
            profile_tag = tif.pages[0].tags.get(34675)
            profile = bytes(profile_tag.value) if profile_tag is not None else None
        if axes in {"YXS", "YXC"} and array.ndim == 3:
            array = np.moveaxis(array, -1, 0)
        elif axes in {"SYX", "CYX"} and array.ndim == 3:
            pass
    else:
        with Image.open(path) as image:
            _check_pillow_pixel_limit(image)
            mode = image.mode
            if mode == "P":
                image = image.convert("RGBA" if image.info.get("transparency") is not None else "RGB")
            elif image.info.get("transparency") is not None and mode in {"L", "RGB"}:
                image = image.convert("RGBA")
            profile = image.info.get("icc_profile")
            array = np.asarray(image)
        decoder = "Pillow"
        if array.ndim == 3:
            array = np.moveaxis(array, -1, 0)
        elif array.dtype == np.bool_:
            array = array.astype(np.uint8)
    if array.dtype.kind not in "uif" or array.dtype.kind == "c":
        raise MediaDecodeError("sample_type_not_supported")
    if max_decoded_bytes is not None and array.nbytes > max_decoded_bytes:
        raise MediaDecodeError("decoded_memory_limit")
    if facts.width is None or facts.height is None or facts.width * facts.height <= 0:
        raise MediaDecodeError("invalid_image_dimensions")
    return np.asarray(array), facts, decoder, profile


def _check_pillow_pixel_limit(image: Image.Image) -> None:
    limit = Image.MAX_IMAGE_PIXELS
    if limit is not None and image.width * image.height > limit:
        raise MediaDecodeError("image_pixel_limit")


def _raster_axes(shape: tuple[int, ...], axes: str) -> tuple[int, PixelRepresentation]:
    if axes == "YX" and len(shape) == 2:
        return 1, "mono"
    if axes in {"YXS", "YXC", "SYX", "CYX"} and len(shape) == 3:
        channels = shape[-1] if axes in {"YXS", "YXC"} else shape[0]
        if channels in (2, 3, 4):
            return channels, "rgb" if channels == 3 else "other"
    raise MediaDecodeError("tiff_axes_not_supported")


def _shape_dimensions(shape: tuple[int, ...], axes: str, channels: int) -> tuple[int, int]:
    if axes == "YX":
        return shape[1], shape[0]
    if axes in {"YXS", "YXC"}:
        return shape[1], shape[0]
    if axes in {"SYX", "CYX"}:
        return shape[2], shape[1]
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


def decoder_version(name: str) -> str:
    if name == "Pillow":
        return PILLOW_VERSION
    if name == "tifffile":
        return tifffile.__version__
    if name == "Astropy":
        return ASTROPY_VERSION
    return "unknown"
