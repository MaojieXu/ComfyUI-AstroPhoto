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
        node_types: set[str] = set()
        if app.runtime.trusted_local:
            from astrophoto.host.sdk_nodes import build_node, preview_target
            from astrophoto.node_sdk import register
            from astrophoto.node_sdk.core_nodes import core_nodes

            core = register(core_nodes)
            self._nodes = (*(build_node(app, entry) for entry in core), preview_target(app))
            node_types.update(entry.node.node_id for entry in core)
        if app.settings.data_home == Path(__file__).resolve().parent / ".artifact/dev-home/.astrophoto":
            from astrophoto.host.cache_test_node import AstroPhotoCacheRead, AstroPhotoCacheTest

            from astrophoto.host.bundles import installed_bundles
            from astrophoto.host.sdk_examples import examples
            from astrophoto.host.sdk_geometry import geometry_examples
            from astrophoto.host.sdk_nodes import build_node
            from astrophoto.node_sdk import register

            AstroPhotoCacheTest.app = AstroPhotoCacheRead.app = app
            bundles = installed_bundles()
            entries = register(examples, geometry_examples, *bundles)
            node_types.update(entry.node.node_id for entry in entries)
            node_types.update(node.define_schema().node_id for node in (AstroPhotoCacheTest, AstroPhotoCacheRead))
            app.software.install(bundles, entries)
            self._nodes = (
                *self._nodes,
                AstroPhotoCacheTest,
                AstroPhotoCacheRead,
                *(build_node(app, entry) for entry in entries),
            )
        app.node_types = frozenset(node_types)

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return list(self._nodes)


async def comfy_entrypoint() -> AstroPhotoExtension:
    return AstroPhotoExtension()


__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
