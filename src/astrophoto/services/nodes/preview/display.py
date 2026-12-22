"""Render FITS pixels with the node preview's display-only curve."""

from math import isfinite
from pathlib import Path

from ....node_sdk.samples import SampleScale, sample_scale
from ...media.pixels import PixelFrame
from .frames import Header, ImageHDU, default_display_range, open_image
from .stretch import LINEAR, ChannelStretch, Pixels, render_panel, statistics

_TARGETS = {"normal": 0.25, "strong": 0.75}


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


def _baseline_curves(
    baseline: Path, channels: int, bounds: tuple[float, float] | None, linked: bool, target: float | None
) -> tuple[tuple[ChannelStretch, ...] | None, bool]:
    with open_image(baseline) as hdu:
        if _channels(hdu) != channels:
            return None, True
        if target is None:
            return (LINEAR,), False
        samples = _display_scale(hdu.header, bounds)
        try:
            return statistics(_planes(hdu), samples, linked, target), False
        finally:
            del hdu.data


def render_pixels(
    path: Path,
    *,
    mode: str,
    linked: bool,
    baseline: Path | None = None,
    display_range: tuple[float, float] | None = None,
    baseline_range: tuple[float, float] | None = None,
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
        top_down = str(hdu.header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
        planes = _planes(hdu)
        try:
            if curves is None:
                curves = (LINEAR,) if target is None else statistics(planes, samples, linked, target)
            pixels = render_panel(planes, curves, top_down, samples, (width, height))
        finally:
            del planes, hdu.data
    frame = PixelFrame(width, height, 3 if pixels.ndim == 3 else 1, pixels.astype("<u2", copy=False).tobytes())
    return frame, independent
