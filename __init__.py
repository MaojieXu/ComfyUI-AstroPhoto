"""ComfyUI extension entry point. MCP is independently launched."""

import os
import sys
from pathlib import Path

_SRC_DIRECTORY = str(Path(__file__).resolve().parent / "src")
if _SRC_DIRECTORY not in sys.path:
    sys.path.insert(0, _SRC_DIRECTORY)

from astrophoto.host.extension import AstroPhotoExtension
from astrophoto.software.bundles import get_software_bundles

WEB_DIRECTORY = "./js_new" if os.environ.get("ASTROPHOTO_FRONTEND") == "new" else "./js"


async def comfy_entrypoint() -> AstroPhotoExtension:
    return AstroPhotoExtension(node_bundles=get_software_bundles())


__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
