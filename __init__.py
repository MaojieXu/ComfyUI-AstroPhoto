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

        app = load_extension()
        if app.settings.data_home == Path(__file__).resolve().parent / ".artifact/dev-home/.astrophoto":
            from astrophoto.host.cache_test_node import AstroPhotoCacheRead, AstroPhotoCacheTest

            from astrophoto.host.sdk_examples import examples
            from astrophoto.host.sdk_nodes import build_node, preview_target
            from astrophoto.node_sdk import register

            AstroPhotoCacheTest.app = AstroPhotoCacheRead.app = app
            self._nodes = (
                AstroPhotoCacheTest,
                AstroPhotoCacheRead,
                *(build_node(app, entry) for entry in register(examples)),
                preview_target(app),
            )
        app.node_types = frozenset(node.define_schema().node_id for node in self._nodes)

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return list(self._nodes)


async def comfy_entrypoint() -> AstroPhotoExtension:
    return AstroPhotoExtension()


__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
