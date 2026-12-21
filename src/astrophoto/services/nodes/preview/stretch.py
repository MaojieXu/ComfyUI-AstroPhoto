"""Legacy node preview curves and finite-weight linear resampling."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import Image

Pixels = NDArray[np.generic]


@dataclass(frozen=True, slots=True)
class SampleScale:
    scale: float
    zero: float
    blank: int | None

    def apply(self, pixels: Pixels) -> NDArray[np.float64]:
        values = pixels.astype(np.float64)
        with np.errstate(invalid="ignore", over="ignore"):
            values *= self.scale
            values += self.zero
        if self.blank is not None:
            values[pixels == self.blank] = np.nan
        return values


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


def render_plane(
    plane: Pixels, curve: ChannelStretch, size: tuple[int, int], top_down: bool, samples: SampleScale, *, float32: bool = False
) -> Image.Image:
    height, width = plane.shape
    display = np.empty((height, width), dtype=np.uint8)
    for start in range(0, height, 64):
        end = min(height, start + 64)
        values = samples.apply(plane[start:end])
        if float32:
            values = values.astype(np.float32)
        values[~np.isfinite(values)] = curve.black
        with np.errstate(over="ignore"):
            values -= curve.black
            values /= curve.white - curve.black
        np.clip(values, 0, 1, out=values)
        midtone = curve.midtone
        values = (255 * (1 - midtone)) * values / (midtone + (1 - 2 * midtone) * values)
        np.rint(values, out=values)
        if top_down:
            display[start:end] = values
        else:
            display[height - end : height - start] = values[::-1]
    image = Image.fromarray(display)
    return image if image.size == size else image.resize(size, Image.Resampling.BILINEAR)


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
