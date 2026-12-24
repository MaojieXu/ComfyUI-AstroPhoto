"""Display pixels in top-down, packed row order."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class PixelFrameBuffer:
    """Store packed eight-bit display pixels in top-down row order."""

    image_width_pixels: int
    image_height_pixels: int
    image_channel_count: Literal[1, 3]
    packed_pixel_bytes: bytes | memoryview
