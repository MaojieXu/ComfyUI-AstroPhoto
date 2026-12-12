"""Inspect FITS files without rewriting their pixels."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from ..core.config import DEFAULT_PREVIEW_LONGEST_EDGE
from ..core.errors import FailureEvidence, StorageError
from ..storage.manager import fingerprint, source_stat

SUFFIXES = frozenset({".fit", ".fits", ".fts"})


@dataclass(frozen=True)
class FitsInfo:
    """Facts read from a file for validation and receipts."""

    revision: tuple[int, ...]
    width: int
    height: int
    channels: int
    bitpix: int
    metadata: tuple
    coordinate_keys: tuple
    cfa_period: int = 1

    @property
    def scratch_bytes(self) -> int:
        return self.revision[0] + self.width * self.height * self.channels * 8 + 2**20


def image_hdu(hdus):
    from astropy.io import fits

    for index, hdu in enumerate(hdus):
        if not isinstance(hdu, (fits.PrimaryHDU, fits.ImageHDU, fits.CompImageHDU)):
            continue
        shape = hdu.shape
        if (len(shape) == 2 or len(shape) == 3 and shape[0] == 3) and min(shape) > 0:
            return index, hdu
    raise StorageError("FITS_INVALID", "Expected a mono or RGB image HDU",
                       diagnostic=FailureEvidence("read_fits_header", "read_failed"))


def scaling_value(header, key, default):
    import math

    value = float(header.get(key, default))
    return value if math.isfinite(value) else 0.0


def inspect_fits(path: Path, *, thumbnail=False, longest_edge=DEFAULT_PREVIEW_LONGEST_EDGE,
                 compress_level=6, resize_factor=None):
    from astropy.io import fits

    if path.suffix.lower() not in SUFFIXES:
        raise StorageError("FITS_INVALID", diagnostic=FailureEvidence("read_fits_header", "source_path_invalid"))
    initial = fingerprint(source_stat(path))
    try:
        with fits.open(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
            _, hdu = image_hdu(hdus)
            header = hdu.header
            hdu.verify("exception")
            shape = hdu.shape
            height, width = shape[-2:]
            channels = shape[0] if len(shape) == 3 else 1
            bitpix = header["BITPIX"]
            for key, default in (("BSCALE", 1), ("BZERO", 0)):
                scaling_value(header, key, default)
            data = hdu.data
            keys = ("OBJECT", "FILTER", "DATE-OBS", "EXPTIME", "BUNIT", "BSCALE", "BZERO", "ROWORDER")
            metadata = tuple((key, str(header[key])) for key in keys if key in header)
            coordinate_keys = tuple(sorted(
                (str(key), str(value)) for key, value in header.items()
                if key.startswith(("CD", "PC", "CRPIX", "CRVAL", "CTYPE", "CROTA", "ROWORDER"))
            ))
            pattern = str(header.get("BAYERPAT", "")).strip().upper()
            period = 2 if pattern in {"RGGB", "BGGR", "GBRG", "GRBG"} else 6 if len(pattern) == 36 else 1
            info = FitsInfo(tuple(initial), width, height, channels, bitpix, metadata, coordinate_keys, period)
            png = render_png(data, header, longest_edge, compress_level=compress_level,
                             resize_factor=resize_factor) if thumbnail else None
            del data
    except StorageError:
        raise
    except (OSError, ValueError, TypeError, IndexError, KeyError, Warning) as exc:
        raise StorageError("FITS_INVALID", diagnostic=FailureEvidence("read_fits_header", "read_failed")) from exc
    if fingerprint(source_stat(path)) != initial:
        raise StorageError("SOURCE_CHANGED", diagnostic=FailureEvidence("read_fits_header", "source_changed"))
    return info, png


def preview_dimensions(width: int, height: int, longest_edge: int, *, resize_factor=None) -> tuple[int, int]:
    if resize_factor is not None:
        return max(1, round(width / resize_factor)), max(1, round(height / resize_factor))
    original_edge = max(width, height)
    if longest_edge == 0 or original_edge <= longest_edge:
        return width, height
    return max(1, round(width * longest_edge / original_edge)), max(1, round(height * longest_edge / original_edge))


def render_png(data, header, longest_edge, *, region=None, checkpoint=None, on_invalid=None,
               channel_executor=None, compress_level=6, resize_factor=None):
    """Linear display proxy only. The source and Siril output retain their FITS representation."""
    import numpy as np
    from PIL import Image

    ordering = str(header.get("ROWORDER", "")).strip().upper()
    if region is not None:
        x, y, width, height = region
        start = y if ordering == "TOP-DOWN" else data.shape[-2] - y - height
        data = data[..., start:start + height, x:x + width]
    height, width = data.shape[-2:]
    rgb = data.ndim == 3
    top_down = ordering == "TOP-DOWN"
    size = preview_dimensions(width, height, longest_edge, resize_factor=resize_factor)
    scale = scaling_value(header, "BSCALE", 1)
    zero = scaling_value(header, "BZERO", 0)
    divisor = (1 << header["BITPIX"]) - 1 if header["BITPIX"] > 0 else 1

    def render_channels(channels):
        interleaved = channels.ndim == 3
        shape = (height, width, channels.shape[0]) if interleaved else (height, width)
        display = np.empty(shape, dtype=np.uint8)
        for start in range(0, height, 32):
            if checkpoint is not None:
                checkpoint()
            end = min(start + 32, height)
            pixels = channels[..., start:end, :].astype(np.float64)
            with np.errstate(invalid="ignore", over="ignore"):
                if scale != 1:
                    pixels *= scale
                if zero != 0:
                    pixels += zero
            invalid = ~np.isfinite(pixels)
            if invalid.any():
                if on_invalid is not None:
                    on_invalid()
                pixels[invalid] = 0
            if divisor != 1:
                pixels /= divisor
            np.clip(pixels, 0, 1, out=pixels)
            pixels *= 255
            np.rint(pixels, out=pixels)
            if not top_down:
                pixels = pixels[..., ::-1, :]
            rows = display[start:end] if top_down else display[height - end:height - start]
            rows[...] = np.moveaxis(pixels, 0, -1) if interleaved else pixels
        image = Image.fromarray(display)
        return image if image.size == size else image.resize(size, Image.Resampling.BILINEAR)

    if channel_executor is not None and rgb and (width, height) != size:
        from concurrent.futures import wait

        # Resize in Pillow before interleaving RGB. Finish all reads before the caller can
        # close or repair the mapped FITS, including when a channel detects invalid pixels.
        tasks = [channel_executor.submit(render_channels, plane) for plane in data]
        wait(tasks)
        planes = []
        try:
            while tasks:
                # Retaining a failed future in this frame would form a traceback
                # cycle that keeps the file mapping open on Windows.
                planes.append(tasks.pop().result())
        finally:
            tasks.clear()
        image = Image.merge("RGB", planes[::-1])
    else:
        image = render_channels(data)
    stream = BytesIO()
    image.save(stream, "PNG", compress_level=compress_level)
    return stream.getvalue()


VIEWS = ("full", "center", "tl", "tr", "bl", "br")


def view_regions(width, height):
    """Reference all regions to the top-left of the full, oriented FITS frame."""
    w, h = min(512, width), min(512, height)
    return {"full": (0, 0, width, height), "center": ((width - w) // 2, (height - h) // 2, w, h),
            "tl": (0, 0, w, h), "tr": (width - w, 0, w, h),
            "bl": (0, height - h, w, h), "br": (width - w, height - h, w, h)}


def agent_views(path, expected, views=VIEWS):
    """Reference all regions to the top-left of the full, oriented FITS frame."""
    from astropy.io import fits

    info, _ = inspect_fits(path)
    if info.revision != expected:
        raise StorageError("SOURCE_CHANGED", diagnostic=FailureEvidence("read_fits_views", "source_changed"))
    width, height = info.width, info.height
    rects = view_regions(width, height)
    result = {}
    with fits.open(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
        _, hdu = image_hdu(hdus)
        for view in views:
            rect = rects[view]
            full = view == "full"
            data = render_png(hdu.data, hdu.header, 1024 if full else 0, region=None if full else rect)
            result[view] = ({"width": width, "height": height, "region": rect, "channels": info.channels,
                             "rendered_size": preview_dimensions(width, height, 1024) if full else rect[2:],
                             "orientation": str(hdu.header.get("ROWORDER", "BOTTOM-UP")).strip().upper(),
                             "display": "linear-0-1"}, data)
    if tuple(fingerprint(source_stat(path))) != expected:
        raise StorageError("SOURCE_CHANGED", diagnostic=FailureEvidence("read_fits_views", "source_changed"))
    return result

