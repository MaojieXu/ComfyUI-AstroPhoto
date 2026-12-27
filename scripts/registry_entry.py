"""Run with python -I -B in a clean, extracted Registry package."""

import asyncio
import os
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web


async def _load_installed_extension(root: Path):
    """Boot the extracted extension against an isolated host substitute."""
    os.environ["ASTROPHOTO_DATA_HOME"] = str(root.parent / "data" / ".astrophoto")
    host = web.Application()
    server = SimpleNamespace(app=host, routes=web.RouteTableDef(), send_sync=lambda *args: None)
    args = SimpleNamespace(listen="127.0.0.1", port=8188, multi_user=False, enable_cors_header=None)
    sys.modules["comfy_api.latest"] = SimpleNamespace(ComfyExtension=object, io=SimpleNamespace(ComfyNode=object))
    sys.modules["comfy.cli_args"] = SimpleNamespace(args=args)
    sys.modules["folder_paths"] = SimpleNamespace(get_system_user_directory=lambda name: root.parent / "user" / name)
    sys.modules["server"] = SimpleNamespace(PromptServer=SimpleNamespace(instance=server))
    entry = runpy.run_path(str(root / "__init__.py"))
    assert (root / entry["WEB_DIRECTORY"]).resolve() == root / "js"
    extension = await entry["comfy_entrypoint"]()
    assert await extension.get_node_list() == []
    await extension.on_load()
    assert host.cleanup_ctx and len(server.routes)
    return host, extension


def _check_import_origins(root: Path) -> None:
    """Reject any runtime module accidentally loaded from the development tree."""
    for name, module in tuple(sys.modules.items()):
        top = name.split(".", 1)[0]
        location = getattr(module, "__file__", None)
        if top in {"astrophoto", "astrophoto_software"} and location is not None:
            assert Path(location).resolve().is_relative_to((root / "src" / top).resolve()), name


async def main() -> None:
    """Verify bundled translations, node registration and MCP discovery in isolation."""
    root = Path.cwd().resolve()
    host, extension = await _load_installed_extension(root)

    from astrophoto.core.i18n import translate_public_message
    from astrophoto.host.extension import _HOST_APPLICATION_KEY
    from astrophoto.mcp.registry import build_operation_catalog
    from astrophoto.mcp.server import create_mcp_server
    from astrophoto.nodes import register_software_bundles
    from astrophoto_software.basic_nodes.bundle import BASIC_NODES_BUNDLE
    from astrophoto_software.core_nodes.bundle import CORE_RESOURCE_BUNDLE
    from astrophoto_software.pixinsight.bundle import PIXINSIGHT_SOFTWARE_BUNDLE
    from astrophoto_software.siril.adapter import driver, session
    from astrophoto_software.siril.bundle import SIRIL_SOFTWARE_BUNDLE

    app = host[_HOST_APPLICATION_KEY]
    for key in ("errors.INVALID_REQUEST", "dialogs.select_source"):
        english, chinese = translate_public_message(key), translate_public_message(key, "zh-CN")
        assert english and chinese and english != chinese and key not in (english, chinese)
    assert {"AstroPhotoCollectResult", "AstroPhotoPixInsightLRGBCombination"} <= app.registered_node_types
    assert len(await extension.get_node_list()) == len(app.registered_node_types) + 1  # Internal preview target.
    assert (
        BASIC_NODES_BUNDLE.registered_software_identifier,
        CORE_RESOURCE_BUNDLE.registered_software_identifier,
        SIRIL_SOFTWARE_BUNDLE.registered_software_identifier,
    ) == ("basic_nodes", "core", "siril")
    assert callable(driver.detect_siril_executable) and callable(driver.validate_siril_executable) and callable(session.run_siril_commands)
    registered = register_software_bundles(CORE_RESOURCE_BUNDLE, BASIC_NODES_BUNDLE, SIRIL_SOFTWARE_BUNDLE, PIXINSIGHT_SOFTWARE_BUNDLE)
    assert {"core", "basic_nodes", "siril", "pixinsight"} <= {
        registration.software_bundle_definition.registered_software_identifier for registration in registered
    }
    catalog = build_operation_catalog(app)
    assert {"assets", "equipment", "workflow", "node_preview"} == {item["name"] for item in catalog.list_available_categories()}
    create_mcp_server(catalog)
    _check_import_origins(root)


if __name__ == "__main__":
    asyncio.run(main())
