"""Isolated V3 entry point. Only load with a dedicated test data home."""

import os
from pathlib import Path

from comfy_api.latest import ComfyExtension, io

from astrophoto.core.filesystem.paths import resolve_checked_path
from astrophoto.host import extension

TEST_ROOT = Path(extension.__file__).parents[3] / ".artifact/tests/e2e"

# ComfyUI reads this module attribute before calling on_load().
if os.environ.get("ASTROPHOTO_TEST_WEB") == "1":
    WEB_DIRECTORY = "./web"


class IsolatedExtension(ComfyExtension):
    async def on_load(self) -> None:
        if not os.environ.get("ASTROPHOTO_DATA_HOME", "").strip():
            raise RuntimeError("An explicit isolated data home is required")
        root = resolve_checked_path(os.environ["ASTROPHOTO_DATA_HOME"])
        if root.name != ".astrophoto" or root.parent.parent != TEST_ROOT:
            raise RuntimeError("Expected a dedicated isolated test root")
        if os.environ.get("ASTROPHOTO_TEST_A04") == "1":
            from tests.support.probe import Probe

            extension.load_extension(services=Probe, listener_factory=None)
        elif os.environ.get("ASTROPHOTO_TEST_LISTENER") == "1":
            if os.environ.get("ASTROPHOTO_MCP_PORT") not in {"8766", "18766"}:
                raise RuntimeError("Expected dedicated listener port")
            if os.environ.get("ASTROPHOTO_TEST_PROBE") == "1":
                from tests.support.probe import Probe
                from tests.support.probe_adapters import probe_catalog, probe_routes

                extension.load_extension(services=Probe, routes=probe_routes(), catalog=probe_catalog)
            else:
                extension.load_extension()
        else:
            extension.load_extension(listener_factory=None)

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return []


async def comfy_entrypoint() -> ComfyExtension:
    return IsolatedExtension()
