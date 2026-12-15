"""ComfyUI extension entry point. MCP is independently launched."""

import sys
from pathlib import Path

_SRC_DIRECTORY = str(Path(__file__).resolve().parent / "src")
if _SRC_DIRECTORY not in sys.path:
    sys.path.insert(0, _SRC_DIRECTORY)

from astrophoto.host.extension import AstroPhotoExtension

WEB_DIRECTORY = "./js"


async def comfy_entrypoint() -> AstroPhotoExtension:
    return AstroPhotoExtension()


__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
