"""Estimate a background level without treating uncovered registration edges as signal."""

import numpy as np
from numpy.typing import NDArray

from ...environment import Pixels


def sample_level(values: Pixels | NDArray[np.float64], statistic: str) -> float:
    valid = np.isfinite(values)
    if not valid.any():
        return float("nan")
    if statistic == "mean":
        return float(np.mean(values, where=valid, dtype=np.float64))
    if statistic == "median":
        return float(np.median(values[valid], overwrite_input=True))
    raise ValueError(f"Unknown background statistic: {statistic}")


def subtract(pixels: Pixels, samples: Pixels, statistic: str, strength: float, offset: float) -> Pixels:
    channels = 1 if pixels.ndim == 2 else pixels.shape[0]
    result = np.empty_like(pixels)
    for source, target, region in zip(
        pixels.reshape(channels, *pixels.shape[-2:]),
        result.reshape(channels, *result.shape[-2:]),
        samples.reshape(channels, -1),
        strict=True,
    ):
        level = sample_level(region, statistic)
        if not np.isfinite(level):
            raise ValueError("Background selection has no finite samples")
        np.subtract(source, strength * level - offset, out=target)
    return result


_REJECTION_METHODS = ("none", "mad", "sigma", "percentile")
_MAD_TO_SIGMA = 1.4826
_CHANNEL_MODES = ("linked", "independent")


def _validate_rejection(
    method: str,
    sigma_low: float,
    sigma_high: float,
    iterations: int,
    statistic: str,
) -> None:
    if method not in _REJECTION_METHODS:
        raise ValueError(f"Unknown background rejection method: {method}")
    if statistic not in ("mean", "median"):
        raise ValueError(f"Unknown background statistic: {statistic}")
    if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 0:
        raise ValueError(f"Background rejection iterations must be a non-negative integer, got {iterations}")
    if not (np.isfinite(sigma_low) and np.isfinite(sigma_high) and sigma_low >= 0.0 and sigma_high >= 0.0):
        raise ValueError(f"Background rejection sigmas must be finite and non-negative, got {(sigma_low, sigma_high)}")
    if method == "percentile" and sigma_low + sigma_high >= 100.0:
        raise ValueError(f"percentile rejection percentages must total less than 100, got {(sigma_low, sigma_high)}")


def _rejection_mask(
    values: NDArray[np.float64],
    method: str,
    sigma_low: float,
    sigma_high: float,
    iterations: int,
) -> np.ndarray:
    keep = np.ones(values.shape[1], dtype=np.bool_)
    if method == "none":
        return keep
    if method == "percentile":
        quantiles = np.quantile(
            values,
            (sigma_low / 100.0, 1.0 - sigma_high / 100.0),
            axis=1,
            method="linear",
        )
        lower, upper = quantiles
        return np.all((values >= lower[:, None]) & (values <= upper[:, None]), axis=0)
    for _ in range(iterations):
        active = values[:, keep]
        if active.shape[1] == 0:
            break
        if method == "mad":
            center = np.median(active, axis=1)
            scale = _MAD_TO_SIGMA * np.median(np.abs(active - center[:, None]), axis=1)
        else:
            center = np.mean(active, axis=1, dtype=np.float64)
            scale = np.std(active, axis=1, dtype=np.float64)
        lower = center - sigma_low * scale
        upper = center + sigma_high * scale
        remaining = np.all((active >= lower[:, None]) & (active <= upper[:, None]), axis=0)
        if remaining.all():
            break
        current = np.flatnonzero(keep)
        keep = np.zeros_like(keep)
        keep[current[remaining]] = True
    return keep


def measure_region_details(
    pixels: Pixels,
    *,
    method: str = "mad",
    sigma_low: float = 3.0,
    sigma_high: float = 2.5,
    iterations: int = 3,
    statistic: str = "median",
    pixel_channel_mode: str = "linked",
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.int64]]:
    """Return levels, dispersions, and retained counts for each channel."""
    _validate_rejection(method, sigma_low, sigma_high, iterations, statistic)
    if pixel_channel_mode not in _CHANNEL_MODES:
        raise ValueError(f"Unknown pixel channel mode: {pixel_channel_mode}")

    image = np.asarray(pixels)
    if image.ndim not in (2, 3):
        raise ValueError("measure_region expects a 2D image or CHW image stack")
    planes = image[np.newaxis, ...] if image.ndim == 2 else image
    channels = int(planes.shape[0])
    levels = np.full(channels, np.nan, dtype=np.float64)
    dispersion = np.full(channels, np.nan, dtype=np.float64)
    counts = np.zeros(channels, dtype=np.int64)
    if channels == 0:
        return levels, dispersion, counts
    flat = planes.reshape(channels, -1)
    if flat.shape[1] == 0:
        return levels, dispersion, counts

    # In linked mode the mask is shared; independent mode uses the same
    # estimator on one channel at a time. Retained samples are already finite.
    group = channels if pixel_channel_mode == "linked" else 1
    for start in range(0, channels, group):
        rows = slice(start, start + group)
        data = flat[rows]
        common = np.all(np.isfinite(data), axis=0)
        if not common.any():
            continue
        values = np.ascontiguousarray(data if common.all() else data[:, common], dtype=np.float64)
        keep = _rejection_mask(values, method, sigma_low, sigma_high, iterations)
        count = int(np.count_nonzero(keep))
        if not count:
            continue
        counts[rows] = count
        selected = values if count == values.shape[1] else values[:, keep]
        center = np.median(selected, axis=1)
        levels[rows] = center if statistic == "median" else selected.mean(axis=1)
        dispersion[rows] = _MAD_TO_SIGMA * np.median(np.abs(selected - center[:, None]), axis=1, overwrite_input=True)
    return levels, dispersion, counts


def measure_region(
    pixels: Pixels,
    *,
    method: str = "mad",
    sigma_low: float = 3.0,
    sigma_high: float = 2.5,
    iterations: int = 3,
    statistic: str = "median",
    min_fraction: float = 0.5,
) -> tuple[np.ndarray, int]:
    """Measure per-channel statistics from a shared common-pixel mask."""
    _validate_rejection(method, sigma_low, sigma_high, iterations, statistic)
    if not (np.isfinite(min_fraction) and 0.0 <= min_fraction <= 1.0):
        raise ValueError(f"Background minimum fraction must be finite and in [0, 1], got {min_fraction}")

    levels, _, counts = measure_region_details(
        pixels,
        method=method,
        sigma_low=sigma_low,
        sigma_high=sigma_high,
        iterations=iterations,
        statistic=statistic,
        pixel_channel_mode="linked",
    )
    image = np.asarray(pixels)
    planes = image[np.newaxis, ...] if image.ndim == 2 else image
    channels = int(planes.shape[0])
    total = int(np.prod(planes.shape[1:], dtype=np.int64))
    count = int(counts[0]) if channels else 0
    if not count or count / total < min_fraction:
        return np.full(channels, np.nan, dtype=np.float64), count
    return levels, count
