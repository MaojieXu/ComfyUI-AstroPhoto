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
    from astrophoto.nodes import register
    from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
    from astrophoto_software.basic_nodes.nodes.resources.bundle import core_nodes
    from astrophoto_software.siril.adapter import driver, session
    from astrophoto_software.siril.bundle import SirilBundle

    app = host[_HOST_APPLICATION_KEY]
    for key in ("errors.INVALID_REQUEST", "dialogs.select_source"):
        english, chinese = translate_public_message(key), translate_public_message(key, "zh-CN")
        assert english and chinese and english != chinese and key not in (english, chinese)
    assert {"AstroPhotoCollectResult", "AstroPhotoCollectFolder"} <= app.node_types
    assert len(await extension.get_node_list()) == len(app.node_types) + 1  # Internal preview target.
    assert (BasicNodesBundle.id, core_nodes.id, SirilBundle.id) == ("basic_nodes", "core", "siril")
    assert callable(driver.detect) and callable(driver.validate) and callable(session.run)
    registered = register(core_nodes, BasicNodesBundle, SirilBundle)
    assert {"core", "basic_nodes", "siril"} <= {registration.bundle.id for registration in registered}
    catalog = build_operation_catalog(app)
    assert {"assets", "equipment", "workflow", "node_preview"} == {item["name"] for item in catalog.list_available_categories()}
    create_mcp_server(catalog)
    _check_import_origins(root)


if __name__ == "__main__":
    asyncio.run(main())
