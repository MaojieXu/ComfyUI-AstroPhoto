"""ComfyUI V3 entry point for AstroPhoto."""

import sys
from pathlib import Path

from comfy_api.latest import ComfyExtension, io

_SRC_DIRECTORY = str(Path(__file__).resolve().parent / "src")
if _SRC_DIRECTORY not in sys.path:
    sys.path.insert(0, _SRC_DIRECTORY)

WEB_DIRECTORY = "./js"


class AstroPhotoExtension(ComfyExtension):
    _nodes: tuple[type[io.ComfyNode], ...] = ()

    async def on_load(self) -> None:
        from astrophoto.host.extension import load_extension

        from astrophoto.host.nodes.registry import load_nodes

        self._nodes = load_nodes(load_extension(), Path(__file__).resolve().parent)

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return list(self._nodes)


async def comfy_entrypoint() -> AstroPhotoExtension:
    return AstroPhotoExtension()


__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
