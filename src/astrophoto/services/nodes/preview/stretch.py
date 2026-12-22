"""16-bit node preview curves and finite-weight linear resampling."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from ....node_sdk.samples import SampleScale

Pixels = NDArray[np.generic]


@dataclass(frozen=True, slots=True)
class ChannelStretch:
    black: float
    white: float
    midtone: float


LINEAR = ChannelStretch(0.0, 1.0, 0.5)


def _curve(values: NDArray[np.float64], target: float) -> ChannelStretch:
    finite = values[np.isfinite(values)]
    if not finite.size:
        raise ValueError("No finite FITS samples for display stretch")
    if finite.min() == finite.max():
        return LINEAR
    median, highlight = np.quantile(finite, (0.5, 0.999))
    deviation = np.median(np.abs(finite - median))
    white = max(1.0, highlight, median + deviation)
    black = median - (2.8 * deviation if deviation else 1 / 255)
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


def _apply_curve(values: NDArray[np.generic], curve: ChannelStretch, span: float, denominator: NDArray[np.generic]) -> None:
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
    np.multiply(values, 65535 * (1 - midtone), out=values)
    np.divide(values, den, out=values)


def render_panel(
    planes: Pixels,
    curves: tuple[ChannelStretch, ...],
    top_down: bool,
    samples: SampleScale,
    size: tuple[int, int],
) -> NDArray[np.uint16]:
    """Map display values once, preserving fractional codes through any resizing."""
    channels, height, width = planes.shape
    output = np.empty((size[1], size[0], channels), dtype=np.uint16)
    denominator = np.empty((min(height, 64), width), dtype=np.float64)
    for index, plane in enumerate(planes):
        curve = curves[min(index, len(curves) - 1)]
        target = output[:, :, index]
        resize = size != (width, height)
        mapped = np.empty((height, width), dtype=np.float32) if resize else target
        rows = mapped if top_down else mapped[::-1]
        for start in range(0, height, 64):
            values = samples.apply(plane[start : start + 64])
            _apply_curve(values, curve, curve.white - curve.black, denominator)
            if not resize:
                np.rint(values, out=values)
            rows[start : start + 64] = values
        if resize:
            scaled = Image.fromarray(mapped).resize(size, Image.Resampling.BILINEAR)
            target[:] = np.rint(np.asarray(scaled))
    return output[:, :, 0] if channels == 1 else output


def resize_linear_plane(plane: Pixels, size: tuple[int, int], samples: SampleScale) -> NDArray[np.float32]:
    values = samples.apply(plane).astype(np.float32)
    valid = np.isfinite(values)
    values[~valid] = 0
    resized = np.array(Image.fromarray(values).resize(size, Image.Resampling.BILINEAR), dtype=np.float32)
    if valid.all():
        return resized
    weights = np.asarray(Image.fromarray(valid.astype(np.float32)).resize(size, Image.Resampling.BILINEAR))
    np.divide(resized, weights, out=resized, where=weights > 0)
    resized[weights <= 0] = np.nan
    return resized
