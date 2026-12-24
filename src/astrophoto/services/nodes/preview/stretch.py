"""8- and 16-bit node preview curves and finite-weight linear resampling."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from ....nodes.fits.samples import SampleScale

Pixels = NDArray[np.generic]


@dataclass(frozen=True, slots=True)
class ChannelStretch:
    black: float
    white: float
    midtone: float


EXTREME = 0.45
LINEAR = ChannelStretch(0.0, 1.0, 0.5)


def _curve(values: NDArray[np.float64], target: float) -> ChannelStretch:
    finite = values[np.isfinite(values)]
    if not finite.size:
        raise ValueError("No finite FITS samples for display stretch")
    if finite.min() == finite.max():
        return LINEAR
    median, highlight = np.quantile(finite, (0.5, 0.999))
    deviation = np.median(np.abs(finite - median))
    sigma = max(1.4826 * deviation, abs(np.spacing(median)) * 8, 1e-12) if deviation else max(1 / 255, abs(np.spacing(median)) * 8)
    if target == EXTREME:
        # Sacrifice highlight detail only in the diagnostic display.
        black, white = median - 3 * sigma, min(median + 5 * sigma, max(1.0, highlight, median + sigma))
    else:
        black, white = median - 2.8 * sigma, max(1.0, highlight, median + sigma)
    background = np.clip((median - black) / (white - black), 0.0, 1.0)
    midtone = background * (1 - target) / (target + background * (1 - 2 * target))
    epsilon = np.finfo(np.float64).eps
    return ChannelStretch(float(black), float(white), float(np.clip(midtone, epsilon, 1 - epsilon)))


def _sample_step(extent: int) -> int:
    # An odd stride samples both phases of a 2x2 CFA.
    return max(1, round(extent / 256)) | 1


def statistics(planes: Pixels, samples: SampleScale, linked: bool, target: float) -> tuple[ChannelStretch, ...]:
    height, width = planes.shape[-2:]
    sample = samples.apply(planes[:, :: _sample_step(height), :: _sample_step(width)])
    return (_curve(sample, target),) if linked else tuple(_curve(plane, target) for plane in sample)


def _apply_curve(
    values: NDArray[np.generic], curve: ChannelStretch, span: float, denominator: NDArray[np.generic], maximum: int = 65535
) -> None:
    values[~np.isfinite(values)] = curve.black
    with np.errstate(over="ignore"):
        values -= curve.black
        values /= span
    np.clip(values, 0, 1, out=values)
    midtone = curve.midtone
    denominator_scale = 1 - 2 * midtone
    den = denominator[: values.shape[0]]
    np.multiply(values, denominator_scale, out=den)
    np.add(den, midtone, out=den)
    np.multiply(values, maximum * (1 - midtone), out=values)
    np.divide(values, den, out=values)


def _linear_bytes(source: Pixels, target: NDArray[np.uint8]) -> None:
    # The identity midtone cancels the denominator. Keep float64 through
    # rounding, including values adjacent to half-code boundaries.
    block = 8
    scratch = np.empty_like(source[:block], dtype=np.float64, order="C")
    finite = np.empty_like(scratch, dtype=bool)
    for start in range(0, len(source), block):
        rows = source[start : start + block]
        values = scratch[: len(rows)]
        mask = finite[: len(rows)]
        np.isfinite(rows, out=mask)
        np.clip(rows, 0, 1, dtype=np.float64, out=values)
        if not mask.all():
            np.logical_not(mask, out=mask)
            values[mask] = 0
        values *= 255
        np.rint(values, out=values)
        target[start : start + block] = values


def _stretch_rows(source: Pixels, output: Pixels, curve: ChannelStretch) -> None:
    scratch = np.empty_like(source[:8], dtype=np.float64, order="C")
    denominator = np.empty_like(scratch)
    for start in range(0, len(source), 8):
        rows = source[start : start + 8]
        values = scratch[: len(rows)]
        values[:] = rows
        _apply_curve(values, curve, curve.white - curve.black, denominator, 255)
        np.rint(values, out=values)
        output[start : start + 8] = values


def render_panel(
    planes: Pixels,
    curves: tuple[ChannelStretch, ...],
    top_down: bool,
    samples: SampleScale,
    size: tuple[int, int],
    *,
    byte_pixels: bool = False,
) -> NDArray[np.uint16] | NDArray[np.uint8]:
    """Map display values once, preserving fractional codes through any resizing."""
    channels, height, width = planes.shape
    output = np.empty((size[1], size[0], channels), dtype=np.uint8 if byte_pixels else np.uint16)
    if byte_pixels and top_down and size == (width, height) and curves == (LINEAR,) and samples == SampleScale(1, 0, None):
        packed = planes.transpose(1, 2, 0)
        if packed.size >= 8_000_000:
            # Disjoint row views share only the read-only input.
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(_linear_bytes, np.array_split(packed, 4), np.array_split(output, 4)))
        else:
            _linear_bytes(packed, output)
        return output[:, :, 0] if channels == 1 else output
    if byte_pixels and top_down and size == (width, height) and samples == SampleScale(1, 0, None) and planes.size >= 8_000_000:
        packed = planes.transpose(1, 2, 0)
        with ThreadPoolExecutor(4) as workers:
            if len(curves) == 1:
                list(workers.map(_stretch_rows, np.array_split(packed, 4), np.array_split(output, 4), curves * 4))
            else:
                list(workers.map(_stretch_rows, planes, output.transpose(2, 0, 1), curves))
        return output[:, :, 0] if channels == 1 else output
    denominator = np.empty((min(height, 64), width), dtype=np.float64)
    for index, plane in enumerate(planes):
        curve = curves[min(index, len(curves) - 1)]
        target = output[:, :, index]
        resize = size != (width, height)
        mapped = np.empty((height, width), dtype=np.float32) if resize else target
        rows = mapped if top_down else mapped[::-1]
        for start in range(0, height, 64):
            values = samples.apply(plane[start : start + 64])
            _apply_curve(values, curve, curve.white - curve.black, denominator, 255 if byte_pixels else 65535)
            if not resize:
                np.rint(values, out=values)
            rows[start : start + 64] = values
        if resize:
            scaled = Image.fromarray(mapped).resize(size, Image.Resampling.BILINEAR)
            target[:] = np.rint(np.asarray(scaled))
    return output[:, :, 0] if channels == 1 else output
