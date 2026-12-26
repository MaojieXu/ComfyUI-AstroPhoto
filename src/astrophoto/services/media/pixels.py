"""Display pixels in top-down, packed row order."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class PixelFrameBuffer:
    """Carry packed grayscale or interleaved RGB rows in the route's display format.

    Asset and matrix previews use uint8 samples. File-backed node previews
    use little-endian uint16 samples. Both expose their payload as bytes.
    """

    image_width_pixels: int
    image_height_pixels: int
    image_channel_count: Literal[1, 3]
    packed_pixel_bytes: bytes | memoryview
