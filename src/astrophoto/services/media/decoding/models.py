"""Media facts, import decisions and conversion results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from ....domain.assets import AssetMediaType, PixelRepresentation

MediaAction = Literal["copy", "to_fits", "to_npy", "to_ser", "blocked"]
ImportStatus = Literal["supported", "conditional", "unsupported"]


@dataclass(frozen=True, slots=True)
class MediaFacts:
    file_format: str
    size_bytes: int
    width: int | None
    height: int | None
    channels: int | None
    pixel_representation: PixelRepresentation
    bit_depth: int | None
    sample_type: str | None
    media_properties: dict[str, object]
    nonstandard_scaling: bool = False

    @property
    def estimated_decoded_bytes(self) -> int | None:
        if self.width is None or self.height is None or self.channels is None or self.bit_depth is None or self.sample_type is None:
            return None
        try:
            sample_bytes = np.dtype(self.sample_type).itemsize
        except TypeError:
            return None
        return self.width * self.height * self.channels * max(sample_bytes, (self.bit_depth + 7) // 8)


@dataclass(frozen=True, slots=True)
class ProbeResult:
    action: MediaAction
    source_format: str
    internal_format: str | None
    pixel_representation: PixelRepresentation | None
    source_bit_depth: int | None
    linearity: str | None
    media_properties: dict[str, object]
    estimated_output_bytes: int | None
    warnings: tuple[str, ...]
    blockers: tuple[str, ...]
    facts: MediaFacts | None
    can_copy_fits: bool = False

    @property
    def supported(self) -> bool:
        return self.action != "blocked" and not self.blockers

    @property
    def estimated_decoded_bytes(self) -> int | None:
        return self.facts.estimated_decoded_bytes if self.facts else None


@dataclass(frozen=True, slots=True)
class ConversionResult:
    facts: MediaFacts
    conversion: dict[str, object]


@dataclass(frozen=True, slots=True)
class DecoderCapability:
    source_format: str
    media_type: AssetMediaType
    probe: bool
    import_status: ImportStatus
    internal_format: str | None
    representations: tuple[str, ...]
    limitations: tuple[str, ...]


class MediaDecodeError(ValueError):
    """A media input is malformed or cannot be represented under this contract."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def blocked(source_format: str, reason: str) -> ProbeResult:
    return ProbeResult("blocked", source_format, None, None, None, None, {}, None, (), (reason,), None)
