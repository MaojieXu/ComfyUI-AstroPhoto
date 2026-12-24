"""Binary browser response for packed grayscale and RGB previews."""

from collections.abc import AsyncIterator

from aiohttp import web

from ..services.media.pixels import PixelFrameBuffer


async def _chunks(data: memoryview) -> AsyncIterator[memoryview]:
    # Bound each write so aiohttp can apply backpressure between slices.
    size = 1024 * 1024
    for offset in range(0, len(data), size):
        yield data[offset : offset + size]


def pixel_response(frame: PixelFrameBuffer, headers: dict[str, str] | None = None) -> web.Response:
    data = frame.packed_pixel_bytes
    return web.Response(
        body=_chunks(data) if isinstance(data, memoryview) else data,
        content_type="application/octet-stream",
        headers={
            "X-AstroPhoto-Width": str(frame.image_width_pixels),
            "X-AstroPhoto-Height": str(frame.image_height_pixels),
            "X-AstroPhoto-Channels": str(frame.image_channel_count),
            **(headers or {}),
            "Content-Length": str(len(data)),
        },
    )
