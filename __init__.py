"""ComfyUI V3 entry point for AstroPhoto."""

import sys
from pathlib import Path

from comfy_api.latest import ComfyExtension, io

_SRC_DIRECTORY = str(Path(__file__).resolve().parent / "src")
if _SRC_DIRECTORY not in sys.path:
    sys.path.insert(0, _SRC_DIRECTORY)

WEB_DIRECTORY = "./js_new"


class AstroPhotoExtension(ComfyExtension):
    async def on_load(self) -> None:
        from astrophoto_new.host.extension import load_extension

        load_extension()

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return []


async def comfy_entrypoint() -> AstroPhotoExtension:
    return AstroPhotoExtension()


__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
