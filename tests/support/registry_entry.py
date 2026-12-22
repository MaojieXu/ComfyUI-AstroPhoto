"""Run with python -I -B in a clean, extracted Registry package."""

import asyncio
import os
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web


async def main() -> None:
    root = Path.cwd().resolve()
    os.environ["ASTROPHOTO_DATA_HOME"] = str(root.parent / "data" / ".astrophoto")
    host = web.Application()
    server = SimpleNamespace(app=host, routes=web.RouteTableDef(), send_sync=lambda *args: None)
    args = SimpleNamespace(listen="127.0.0.1", port=8188, multi_user=False, enable_cors_header=None)
    sys.modules["comfy_api.latest"] = SimpleNamespace(ComfyExtension=object, io=SimpleNamespace(ComfyNode=object))
    sys.modules["comfy.cli_args"] = SimpleNamespace(args=args)
    sys.modules["folder_paths"] = SimpleNamespace(get_system_user_directory=lambda name: root.parent / "user" / name)
    sys.modules["server"] = SimpleNamespace(PromptServer=SimpleNamespace(instance=server))
    entry = runpy.run_path("__init__.py")
    assert (root / entry["WEB_DIRECTORY"]).resolve() == root / "js"
    extension = await entry["comfy_entrypoint"]()
    assert await extension.get_node_list() == []
    await extension.on_load()
    assert host.cleanup_ctx and len(server.routes)
    from astrophoto.host.extension import _APPLICATION
    from astrophoto.mcp.registry import build_catalog
    from astrophoto.mcp.server import create_server

    app = host[_APPLICATION]
    assert {"AstroPhotoCollectResult", "AstroPhotoCollectFolder"} <= app.node_types
    assert len(await extension.get_node_list()) == len(app.node_types) + 1  # Internal preview target.
    catalog = build_catalog(app)
    assert {"assets", "equipment", "workflow", "node_preview"} == {item["name"] for item in catalog.available()}
    create_server(catalog)
    for name, module in tuple(sys.modules.items()):
        if name.split(".", 1)[0] == "astrophoto" and getattr(module, "__file__", None):
            assert Path(module.__file__).resolve().is_relative_to(root / "src" / "astrophoto"), name


if __name__ == "__main__":
    asyncio.run(main())
