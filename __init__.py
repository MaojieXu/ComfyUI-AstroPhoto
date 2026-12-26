"""ComfyUI V3 entry point for AstroPhoto."""

import sys
from pathlib import Path

from comfy_api.latest import ComfyExtension, io

_EXTENSION_SOURCE_DIRECTORY = str(Path(__file__).resolve().parent / "src")
if _EXTENSION_SOURCE_DIRECTORY not in sys.path:
    sys.path.insert(0, _EXTENSION_SOURCE_DIRECTORY)

WEB_DIRECTORY = "./js"


class AstroPhotoExtension(ComfyExtension):
    """Expose the node catalog assembled for this ComfyUI host."""

    _registered_node_types: tuple[type[io.ComfyNode], ...] = ()

    async def on_load(self) -> None:
        """Prepare the node catalog before publishing the application to ComfyUI."""
        from astrophoto.host.extension import load_host_extension
        from astrophoto.host.nodes.registry import load_host_node_types

        self._registered_node_types = load_host_extension(node_catalog_factory=load_host_node_types).host_node_types

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        """Return a separate list for the host's registration pass."""
        return list(self._registered_node_types)


async def comfy_entrypoint() -> AstroPhotoExtension:
    """Create the extension instance for ComfyUI discovery."""
    return AstroPhotoExtension()


__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
