"""Stream packed eight-bit previews or sixteen-bit little-endian file pixels."""

from collections.abc import AsyncIterator

from aiohttp import web

from ..services.media.pixels import PixelFrameBuffer
from .router import NativeHttpResponse

PIXEL_STREAM_CHUNK_BYTES = 1024 * 1024


async def _stream_pixel_chunks(packed_pixel_bytes: bytes | memoryview) -> AsyncIterator[memoryview]:
    """Yield bounded memory views for one packed pixel payload.

    Args:
        packed_pixel_bytes: Packed row-ordered pixel payload to stream.

    Yields:
        Read-only memory views bounded to one megabyte each.
    """
    # Bound each write so aiohttp can apply backpressure between slices.
    packed_pixel_view = memoryview(packed_pixel_bytes)
    for chunk_byte_offset in range(0, len(packed_pixel_view), PIXEL_STREAM_CHUNK_BYTES):
        yield packed_pixel_view[chunk_byte_offset : chunk_byte_offset + PIXEL_STREAM_CHUNK_BYTES]


async def write_pixel_response(
    incoming_http_request: web.Request,
    native_http_response: NativeHttpResponse,
    pixel_frame_buffer: PixelFrameBuffer,
    additional_response_headers: dict[str, str] | None = None,
) -> web.StreamResponse:
    """Prepare and completely send one packed browser pixel stream.

    Args:
        incoming_http_request: Current aiohttp request receiving the pixel body.
        native_http_response: Native response context attaching correlation headers.
        pixel_frame_buffer: Packed pixel payload and its public dimensions.
        additional_response_headers: Optional native pixel metadata headers.

    Returns:
        Prepared stream response whose complete body has been sent.
    """
    packed_pixel_bytes = memoryview(pixel_frame_buffer.packed_pixel_bytes)
    pixel_response_headers = {
        "X-AstroPhoto-Width": str(pixel_frame_buffer.image_width_pixels),
        "X-AstroPhoto-Height": str(pixel_frame_buffer.image_height_pixels),
        "X-AstroPhoto-Channels": str(pixel_frame_buffer.image_channel_count),
        **(additional_response_headers or {}),
        "Content-Length": str(len(packed_pixel_bytes)),
    }
    pixel_stream_response = web.StreamResponse(status=200, headers=pixel_response_headers)
    pixel_stream_response.content_type = "application/octet-stream"
    await native_http_response.prepare_stream_response(incoming_http_request, pixel_stream_response)
    async for packed_pixel_chunk in _stream_pixel_chunks(packed_pixel_bytes):
        await pixel_stream_response.write(packed_pixel_chunk)
    await pixel_stream_response.write_eof()
    return pixel_stream_response
