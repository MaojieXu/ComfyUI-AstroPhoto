"""Fixed display policy, independent of import and processing settings."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PreviewSettings:
    max_edge: int = 512
    quality: int = 80
    cache_bytes: int = 32 * 1024 * 1024
    percentiles: tuple[float, float] = (0.5, 99.8)
    stretch: float = 15.0
