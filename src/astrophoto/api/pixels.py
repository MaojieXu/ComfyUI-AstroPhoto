"""Binary browser response for packed grayscale and RGB previews."""

from aiohttp import web

from ..services.media.pixels import PixelFrame


def pixel_response(frame: PixelFrame, headers: dict[str, str] | None = None) -> web.Response:
    return web.Response(
        body=frame.data,
        content_type="application/octet-stream",
        headers={
            "X-AstroPhoto-Width": str(frame.width),
            "X-AstroPhoto-Height": str(frame.height),
            "X-AstroPhoto-Channels": str(frame.channels),
            **(headers or {}),
        },
    )
