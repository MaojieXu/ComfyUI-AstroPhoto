"""Legacy node preview curves and finite-weight linear resampling."""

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
_FLOAT32_UNIT_ROUNDOFF = 2.0**-24
_FAST_CURVE_MARGIN_LIMIT = 0.0005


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


def _fast_curve_margin(curve: ChannelStretch) -> float | None:
    black, white, midtone = curve.black, curve.white, curve.midtone
    span = white - black
    if not (-8 <= black <= 8 and -8 <= white <= 8 and 0.25 <= span <= 16 and 0.0625 <= midtone <= 1 - 0.0625):
        return None
    candidate = np.float32
    rounded_black = candidate(black)
    rounded_span = candidate(span)
    rounded_mid = candidate(midtone)
    rounded_scale = candidate(1 - 2 * midtone)
    rounded_numerator = candidate(255 * (1 - midtone))
    black_error = abs(float(rounded_black) - black)
    span_error = abs(float(rounded_span) - span)
    mid_error = abs(float(rounded_mid) - midtone)
    scale_error = abs(float(rounded_scale) - (1 - 2 * midtone))
    numerator_error = abs(float(rounded_numerator) - 255 * (1 - midtone))
    unit = _FLOAT32_UNIT_ROUNDOFF
    safe_span = span - span_error
    input_error = black_error + unit * (span + black_error)
    value_error = input_error / span
    value_error += (span + black_error) * span_error / (safe_span * span)
    value_error += unit * (span + black_error) / safe_span
    coefficient = 1 - 2 * midtone
    denominator_error = scale_error + abs(coefficient) * value_error + mid_error
    denominator_error += unit * (abs(coefficient) + scale_error)
    denominator_error += unit * (abs(float(rounded_scale)) + abs(float(rounded_mid)))
    delta = min(midtone, 1 - midtone)
    denominator_low = delta - denominator_error
    if denominator_low <= delta / 2:
        return None
    numerator = 255 * (1 - midtone)
    scaled_numerator_error = numerator_error + numerator * value_error
    scaled_numerator_error += unit * (numerator + numerator_error)
    margin = scaled_numerator_error / denominator_low
    margin += 255 * denominator_error / (delta * denominator_low)
    margin += unit * 255 / (1 - unit)
    return margin * 2 if margin <= _FAST_CURVE_MARGIN_LIMIT else None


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
    np.multiply(values, 255 * (1 - midtone), out=values)
    np.divide(values, den, out=values)
    np.rint(values, out=values)


def _render_plane_exact(plane: Pixels, curve: ChannelStretch, top_down: bool, samples: SampleScale, *, float32: bool) -> Image.Image:
    height, width = plane.shape
    display = np.empty((height, width), dtype=np.uint8)
    denominator = np.empty(
        (min(height, 64), width),
        dtype=np.float32 if float32 else np.float64,
    )
    span = curve.white - curve.black
    for start in range(0, height, 64):
        end = min(height, start + 64)
        values = samples.apply(plane[start:end])
        if float32:
            values = values.astype(np.float32)
        _apply_curve(values, curve, span, denominator)
        if top_down:
            display[start:end] = values
        else:
            display[height - end : height - start] = values[::-1]
    return Image.fromarray(display)


def _render_plane_fast(plane: Pixels, curve: ChannelStretch, top_down: bool, samples: SampleScale, margin: float) -> Image.Image:
    height, width = plane.shape
    display = np.empty((height, width), dtype=np.uint8)
    block = 128
    rows = min(height, block)
    values = np.empty((rows, width), dtype=np.float32)
    denominator = np.empty_like(values)
    residual = np.empty_like(values)
    rounded = np.empty_like(values)
    finite = np.empty((rows, width), dtype=np.bool_)
    black = np.float32(curve.black)
    span = np.float32(curve.white - curve.black)
    midtone = np.float32(curve.midtone)
    denominator_scale = np.float32(1 - 2 * curve.midtone)
    numerator = np.float32(255 * (1 - curve.midtone))
    limit = np.float32(0.5 - margin)
    uncertain_indices: list[NDArray[np.intp]] = []
    uncertain_values: list[NDArray[np.generic]] = []
    for start in range(0, height, block):
        end = min(height, start + block)
        current = values[: end - start]
        den = denominator[: end - start]
        check = residual[: end - start]
        nearest = rounded[: end - start]
        valid = finite[: end - start]
        source = plane[start:end]
        np.isfinite(source, out=valid)
        with np.errstate(over="ignore", invalid="ignore"):
            np.subtract(source, black, dtype=np.float32, out=current)
            if not valid.all():
                current[~valid] = np.float32(0)
            np.divide(current, span, out=current)
        np.clip(current, np.float32(0), np.float32(1), out=current)
        np.multiply(current, denominator_scale, out=den)
        np.add(den, midtone, out=den)
        np.multiply(current, numerator, out=current)
        np.divide(current, den, out=current)
        np.rint(current, out=nearest)
        np.subtract(current, nearest, out=check)
        np.abs(check, out=check)
        uncertain = check > limit
        if np.any(uncertain):
            offsets = np.flatnonzero(uncertain)
            uncertain_indices.append(offsets + start * width)
            uncertain_values.append(np.asarray(source).reshape(-1)[offsets])
        if top_down:
            display[start:end] = nearest
        else:
            display[height - end : height - start] = nearest[::-1]
    if uncertain_indices:
        plane_indices = np.concatenate(uncertain_indices)
        exact = samples.apply(np.concatenate(uncertain_values))
        _apply_curve(exact, curve, curve.white - curve.black, np.empty_like(exact))
        row_indices, column_indices = np.divmod(plane_indices, width)
        display_indices = row_indices * width + column_indices
        if not top_down:
            display_indices = (height - 1 - row_indices) * width + column_indices
        display.reshape(-1)[display_indices] = exact
    return Image.fromarray(display)


def render_plane(plane: Pixels, curve: ChannelStretch, top_down: bool, samples: SampleScale, *, float32: bool = False) -> Image.Image:
    if (
        not float32
        and samples.scale == 1.0
        and samples.zero == 0.0
        and samples.blank is None
        and plane.dtype.kind == "f"
        and plane.dtype.itemsize == 4
    ):
        margin = _fast_curve_margin(curve)
        if margin is not None:
            return _render_plane_fast(plane, curve, top_down, samples, margin)
    return _render_plane_exact(plane, curve, top_down, samples, float32=float32)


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
