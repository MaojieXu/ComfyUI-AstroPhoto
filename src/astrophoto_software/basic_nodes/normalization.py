"""Shared value-range normalization for image-processing nodes."""

from math import isfinite
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from astrophoto.node_sdk import Input, NodeContext
from astrophoto.node_sdk.fits import first_image
from astrophoto.node_sdk.samples import working_scale

from .environment import Pixels, open_fits

_SAMPLE_LIMIT = 1_000_000


def _checked_bounds(bounds: tuple[float, float], name: str = "bounds") -> tuple[float, float]:
    low, high = (float(value) for value in bounds)
    if not (isfinite(low) and isfinite(high) and low < high):
        raise ValueError(f"{name} must be finite with lower below upper, got {(low, high)}")
    return low, high


def _nondegenerate(low: float, high: float) -> tuple[float, float]:
    if high > low:
        return low, high
    return low, low + max(1.0, abs(low) * 1e-7)


def _finite_minmax(pixels: Pixels) -> tuple[float, float] | None:
    array = np.asarray(pixels)
    if not array.size:
        return None
    low = float(np.fmin.reduce(array, axis=None))
    high = float(np.fmax.reduce(array, axis=None))
    if isfinite(low) and isfinite(high):
        return low, high
    finite = np.isfinite(array)
    if not finite.any():
        return None
    return float(np.min(array, where=finite, initial=np.inf)), float(np.max(array, where=finite, initial=-np.inf))


def _sample_indices(size: int) -> NDArray[np.int64]:
    return np.linspace(0, size - 1, _SAMPLE_LIMIT, dtype=np.int64)


def _sample_values(pixels: Pixels) -> NDArray[np.float32] | None:
    array = np.asarray(pixels)
    if array.size == 0:
        return None
    if array.size <= _SAMPLE_LIMIT:
        sample = np.array(array, copy=True).reshape(-1)
    else:
        indices = _sample_indices(array.size)
        if array.flags.c_contiguous:
            sample = array.reshape(-1)[indices]
        else:
            sample = array[np.unravel_index(indices, array.shape)]
    return sample[np.isfinite(sample)]


def resolve_range(
    pixels: Pixels,
    bounds: tuple[float, float] | None,
    mode: str = "input",
    *,
    lower: float = 0.001,
    upper: float = 99.999,
    manual: tuple[float, float] = (0.0, 1.0),
) -> tuple[float, float]:
    """Resolve the low and high values used to normalize one image or RGB stack."""
    if mode == "input" and bounds is not None:
        return _checked_bounds(bounds)
    if mode in ("input", "minmax"):
        limits = _finite_minmax(pixels)
        if limits is None:
            raise ValueError("Cannot resolve a range without finite pixels")
        low, high = limits
        if mode == "input" and low >= 0.0 and high <= 1.0:
            return 0.0, 1.0
        return _nondegenerate(low, high)

    if mode == "manual":
        return _checked_bounds(manual, "manual bounds")

    if mode == "percentile":
        percentile_bounds = (float(lower), float(upper))
        if not (all(isfinite(value) for value in percentile_bounds) and 0.0 <= percentile_bounds[0] < percentile_bounds[1] <= 100.0):
            raise ValueError(f"percentile bounds must be finite with 0 <= lower < upper <= 100, got {percentile_bounds}")
        values = _sample_values(pixels)
        if values is None or not values.size:
            raise ValueError("Cannot resolve a percentile range without finite pixels")
        low, high = (
            float(value)
            for value in np.quantile(
                values,
                (percentile_bounds[0] / 100.0, percentile_bounds[1] / 100.0),
                overwrite_input=True,
                method="linear",
            )
        )
        if high <= low:
            low, high = float(values.min()), float(values.max())
        return _nondegenerate(low, high)

    raise ValueError(f"Unsupported range mode {mode!r}")


def image_range(
    ctx: NodeContext,
    field: Input[Path],
    pixels: Pixels,
    mode: str = "input",
    *,
    lower: float = 0.001,
    upper: float = 99.999,
    manual: tuple[float, float] = (0.0, 1.0),
    channel: int | None = None,
) -> tuple[float, float]:
    """Measure before reduction when the algorithm needs data-dependent bounds."""
    # A port range only describes the whole image. Unlinked channels need their own endpoints.
    if channel is not None and mode == "input":
        mode = "minmax"
    known = ctx.input_ranges.get(field)
    if mode == "input" and known is not None:
        return known
    if mode == "manual":
        return _checked_bounds(manual, "manual bounds")
    source = ctx.range_sources.get(field)
    if source is None:
        bounds = resolve_range(pixels, None, mode, lower=lower, upper=upper)
    else:
        with open_fits(source, do_not_scale_image_data=True) as hdus:
            image = first_image(hdus)
            data = image.data if channel is None else image.data[channel]
            scale = working_scale(image.header)
            if mode == "percentile" and data.size > _SAMPLE_LIMIT:
                # Decode only the positions that resolve_range would sample.
                data = data.flat[_sample_indices(data.size)].reshape(1, -1)
            values = scale.working_pixels(data)
            bounds = resolve_range(values, None, mode, lower=lower, upper=upper)
    if mode == "input" and channel is None:
        ctx.input_ranges[field] = bounds
    return bounds


def normalize(pixels: Pixels, bounds: tuple[float, float]) -> Pixels:
    """Map bounds to [0, 1] without clipping or modifying the input."""
    low, high = _checked_bounds(bounds)
    result = np.array(pixels, dtype=np.float32, copy=True)
    if low != 0.0:
        result -= low
    if high - low != 1.0:
        result /= high - low
    return result


def relative_value(value: float, bounds: tuple[float, float], *, delta: bool = False) -> float:
    """Convert a unit-relative value to an absolute level or span within bounds."""
    low, high = _checked_bounds(bounds)
    span = (high - low) * float(value)
    return float(span if delta else low + span)
