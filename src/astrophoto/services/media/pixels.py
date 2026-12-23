"""Display pixels in top-down, packed row order."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class PixelFrame:
    width: int
    height: int
    channels: Literal[1, 3]
    data: bytes | memoryview
