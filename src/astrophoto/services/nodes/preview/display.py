"""Render FITS pixels with the node preview's display-only curve."""

from concurrent.futures import ThreadPoolExecutor
from math import isfinite
from pathlib import Path

import numpy as np
from PIL import Image

from ....nodes.fits.samples import SampleScale, sample_scale
from ...media.pixels import PixelFrame
from .frames import Header, ImageHDU, MatrixFrame, default_display_range, open_image
from .stretch import EXTREME, LINEAR, ChannelStretch, Pixels, render_panel, statistics

_TARGETS = {"normal": 0.25, "strong": EXTREME}


def _display_scale(header: Header, bounds: tuple[float, float] | None) -> SampleScale:
    low, high = bounds or default_display_range(header)
    span = high - low
    if not isfinite(span) or span <= 0:
        raise ValueError("Preview display range must have a finite positive span")
    return sample_scale(header, low=low, divisor=span)


def _channels(hdu: ImageHDU) -> int:
    return 3 if len(hdu.shape) == 3 else 1


def _planes(hdu: ImageHDU) -> Pixels:
    data: Pixels = hdu.data
    return data if data.ndim == 3 else data[None, ...]


def _curves(hdu: ImageHDU, samples: SampleScale, linked: bool, target: float | None) -> tuple[ChannelStretch, ...]:
    if target is None:
        return (LINEAR,)
    if isinstance(hdu, MatrixFrame) and hdu.cache:
        return hdu.cache.curve((hdu.generation, samples, linked, target), lambda: statistics(_planes(hdu), samples, linked, target))
    return statistics(_planes(hdu), samples, linked, target)


def _baseline_curves(
    baseline: Path | MatrixFrame, channels: int, bounds: tuple[float, float] | None, linked: bool, target: float | None
) -> tuple[tuple[ChannelStretch, ...] | None, bool]:
    with open_image(baseline) as hdu:
        if _channels(hdu) != channels:
            return None, True
        if target is None:
            return (LINEAR,), False
        samples = _display_scale(hdu.header, bounds)
        try:
            return _curves(hdu, samples, linked, target), False
        finally:
            del hdu.data


def _overview(pixels: Pixels, width: int, height: int) -> Pixels:
    """Keep BOX's horizontal then vertical rounding, with no vertical strip seams."""
    if pixels.size < 8_000_000 or width * 2 > pixels.shape[1]:
        return np.asarray(Image.fromarray(pixels).resize((width, height), Image.Resampling.BOX))
    reduced = np.empty((len(pixels), width, *pixels.shape[2:]), dtype=np.uint8)

    def horizontal(start: int) -> None:
        band = pixels[start : start + 256]
        reduced[start : start + 256] = np.asarray(Image.fromarray(band).resize((width, len(band)), Image.Resampling.BOX))

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(horizontal, range(0, len(pixels), 256)))
    return np.asarray(Image.fromarray(reduced).resize((width, height), Image.Resampling.BOX))


def _matrix_view(
    hdu: MatrixFrame,
    planes: Pixels,
    curves: tuple[ChannelStretch, ...],
    samples: SampleScale,
    viewport: list[int] | None,
    level: int,
) -> Pixels:
    """Expose a display view over the selected image matrix."""
    height, width = planes.shape[-2:]
    cache = hdu.cache
    key = (hdu.generation, curves, samples)
    crop = viewport is not None and len(viewport) == 4
    pixels = cache.get((*key, level)) if cache else None
    if pixels is None:
        pixels = cache.get((*key, 0)) if cache and level else None
        if pixels is None:
            if crop and not level and viewport:
                x, y, w, h = viewport
                return render_panel(planes[:, y : y + h, x : x + w], curves, True, samples, (w, h), byte_pixels=True)
            pixels = render_panel(planes, curves, True, samples, (width, height), byte_pixels=True)
            if cache:
                cache.put((*key, 0), pixels)
        if level:
            step = 1 << level
            pixels = _overview(pixels, (width + step - 1) // step, (height + step - 1) // step)
            if cache:
                cache.put((*key, level), pixels)
    if crop and viewport:
        x, y, w, h = viewport
        return np.ascontiguousarray(pixels[y : y + h, x : x + w])
    return pixels


def render_pixels(
    path: Path | MatrixFrame,
    *,
    mode: str,
    linked: bool,
    baseline: Path | MatrixFrame | None = None,
    display_range: tuple[float, float] | None = None,
    baseline_range: tuple[float, float] | None = None,
    viewport: list[int] | None = None,
    level: int = 0,
) -> tuple[PixelFrame, bool]:
    """Return display pixels and whether baseline channels differ."""
    if mode != "none" and mode not in _TARGETS:
        raise ValueError("Unknown preview stretch mode")
    target = _TARGETS.get(mode)
    curves = None
    independent = False
    with open_image(path) as hdu:
        height, width = hdu.shape[-2:]
        if baseline is not None:
            curves, independent = _baseline_curves(baseline, _channels(hdu), baseline_range, linked, target)
        samples = _display_scale(hdu.header, display_range)
        matrix = isinstance(hdu, MatrixFrame)
        top_down = matrix or str(hdu.header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
        planes = _planes(hdu)
        try:
            if curves is None:
                curves = _curves(hdu, samples, linked, target)
            if isinstance(hdu, MatrixFrame):
                pixels = _matrix_view(hdu, planes, curves, samples, viewport, level)
                height, width = pixels.shape[:2]
            else:
                pixels = render_panel(planes, curves, top_down, samples, (width, height))
        finally:
            del planes, hdu.data
    if matrix and viewport and len(viewport) == 2:
        ratio = min(viewport[0] / width, viewport[1] / height)
        if ratio < 1:
            width, height = max(1, round(width * ratio)), max(1, round(height * ratio))
            pixels = _overview(pixels, width, height)
    frame = PixelFrame(
        width,
        height,
        3 if pixels.ndim == 3 else 1,
        # The output owns its storage independently of the source lease.
        memoryview(pixels).cast("B").toreadonly() if matrix else pixels.astype("<u2", copy=False).tobytes(),
    )
    return frame, independent
