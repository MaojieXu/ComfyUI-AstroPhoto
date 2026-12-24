"""Decode raw FITS samples for node computation and display."""

from dataclasses import dataclass
from math import isfinite
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray


class SampleHeader(Protocol):
    """Describe the header lookups used by the sample scaling policy."""

    def __getitem__(self, key: str) -> Any: ...
    def get(self, key: str, default: object = None) -> Any: ...


@dataclass(frozen=True, slots=True)
class SampleScale:
    """Hold the coefficients for converting stored FITS samples to working pixels."""

    scale: float
    zero: float
    blank: int | None

    def apply(self, pixels: NDArray[np.generic]) -> NDArray[np.float64]:
        """Apply the sample transform using double precision."""
        values = pixels.astype(np.float64)
        if self.scale != 1.0 or self.zero != 0.0:
            with np.errstate(invalid="ignore", over="ignore"):
                values *= self.scale
                values += self.zero
        if self.blank is not None:
            values[pixels == self.blank] = np.nan
        return values

    def working_pixels(self, pixels: NDArray[np.generic]) -> NDArray[np.float32]:
        """Limit float64 scratch space when preparing full-resolution images."""
        if self.scale == 1 and self.zero == 0 and self.blank is None:
            return pixels.astype(np.float32, copy=False)
        result = np.empty(pixels.shape, dtype=np.float32)
        rows = max(1, (16 << 20) // (8 * pixels.shape[-1] * (pixels.shape[0] if pixels.ndim == 3 else 1)))
        for start in range(0, pixels.shape[-2], rows):
            result[..., start : start + rows, :] = self.apply(pixels[..., start : start + rows, :])
        return result


def sample_scale(header: SampleHeader, *, low: float = 0.0, divisor: float = 1.0) -> SampleScale:
    """Build an explicit transform from FITS header coefficients and display units."""
    scale = float(header.get("BSCALE", 1))
    zero = float(header.get("BZERO", 0))
    blank = header.get("BLANK") if int(header["BITPIX"]) > 0 else None
    return SampleScale(
        (scale if isfinite(scale) else 0.0) / divisor,
        ((zero if isfinite(zero) else 0.0) - low) / divisor,
        int(blank) if blank is not None else None,
    )


def working_divisor(header: SampleHeader) -> float:
    """Normalize ordinary unsigned camera codes, preserving calibrated samples."""
    if str(header.get("BUNIT", "")).strip().lower() not in ("", "adu", "count", "counts"):
        return 1.0
    if header.get("BSCALE", 1) != 1:
        return 1.0
    zero = header.get("BZERO", 0)
    if header["BITPIX"] == 8 and zero == 0:
        return 255.0
    if header["BITPIX"] == 16 and zero == 32768:
        return 65535.0
    return 1.0


def working_scale(header: SampleHeader) -> SampleScale:
    """Select the working pixel transform for the source encoding."""
    return sample_scale(header, divisor=working_divisor(header))
