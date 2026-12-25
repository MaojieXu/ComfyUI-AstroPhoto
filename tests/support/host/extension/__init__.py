"""Isolated V3 entry point. Only load with a dedicated test data home."""

import os
from pathlib import Path

from comfy_api.latest import ComfyExtension, io

from astrophoto.core.filesystem.paths import resolve_checked_path
from astrophoto.host import extension

ISOLATED_HOST_TEST_ROOT_PATH = Path(extension.__file__).parents[3] / ".artifact/tests/e2e"

# ComfyUI reads this module attribute before calling on_load().
if os.environ.get("ASTROPHOTO_TEST_WEB") == "1":
    globals()["WEB_DIRECTORY"] = "./web"


class IsolatedTestHostExtension(ComfyExtension):
    """Provide a loadable host extension restricted to isolated test roots."""

    async def on_load(self) -> None:
        """Validate isolation and load the configured test probe or listener."""
        if not os.environ.get("ASTROPHOTO_DATA_HOME", "").strip():
            raise RuntimeError("An explicit isolated data home is required")
        isolated_root_path = resolve_checked_path(os.environ["ASTROPHOTO_DATA_HOME"])
        if (
            isolated_root_path.name != ".astrophoto"
            or isolated_root_path.parent.parent != ISOLATED_HOST_TEST_ROOT_PATH
        ):
            raise RuntimeError("Expected a dedicated isolated test root")
        if os.environ.get("ASTROPHOTO_TEST_A04") == "1":
            from tests.support.probe import IsolatedProbeService

            extension.load_host_extension(library_services_factory=IsolatedProbeService, mcp_listener_factory=None)
        elif os.environ.get("ASTROPHOTO_TEST_LISTENER") == "1":
            if os.environ.get("ASTROPHOTO_MCP_PORT") not in {"8766", "18766"}:
                raise RuntimeError("Expected dedicated listener port")
            if os.environ.get("ASTROPHOTO_TEST_PROBE") == "1":
                from tests.support.probe import IsolatedProbeService
                from tests.support.probe_adapters import build_probe_http_routes, build_probe_operation_catalog

                extension.load_host_extension(
                    library_services_factory=IsolatedProbeService,
                    configured_route_entries=build_probe_http_routes(),
                    extension_catalog_factory=build_probe_operation_catalog,
                )
            else:
                extension.load_host_extension()
        else:
            extension.load_host_extension(mcp_listener_factory=None)

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        """Return no public nodes from the isolated test extension."""
        return []


async def create_isolated_test_extension() -> ComfyExtension:
    """Create the isolated test extension entry point."""
    return IsolatedTestHostExtension()


# ComfyUI discovers this exact module attribute when loading the isolated extension.
globals()["comfy_entrypoint"] = create_isolated_test_extension
