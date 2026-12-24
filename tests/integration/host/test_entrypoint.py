"""Exercise the thin entry with host API doubles and a real aiohttp application."""

import asyncio
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiohttp import ClientSession, web
from tests.support.listener import available_port


@pytest.fixture
def fake_host(monkeypatch, tmp_path):
    host = web.Application()
    server = SimpleNamespace(app=host, routes=web.RouteTableDef(), send_sync=lambda event, data: None)
    args = SimpleNamespace(listen="127.0.0.1", port=available_port(), multi_user=False, enable_cors_header=None)
    monkeypatch.setitem(sys.modules, "comfy_api.latest", SimpleNamespace(ComfyExtension=object, io=SimpleNamespace(ComfyNode=object)))
    monkeypatch.setitem(sys.modules, "comfy.cli_args", SimpleNamespace(args=args))
    monkeypatch.setitem(sys.modules, "server", SimpleNamespace(PromptServer=SimpleNamespace(instance=server)))
    monkeypatch.setitem(sys.modules, "folder_paths", SimpleNamespace(get_system_user_directory=lambda name: tmp_path / name))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    return server, args


def load_entry(path):
    spec = spec_from_file_location("test_v3_extension", path)
    assert spec and spec.loader
    entry = module_from_spec(spec)
    spec.loader.exec_module(entry)
    return entry


def test_v3_entrypoint_requires_explicit_home_and_loads_once(tmp_path, monkeypatch, fake_host):
    host = fake_host[0].app
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    entry = load_entry(Path(__file__).parents[2] / "support/host/extension/__init__.py")

    async def exercise():
        extension = await entry.comfy_entrypoint()
        with pytest.raises(RuntimeError, match="isolated"):
            await extension.on_load()
        assert not host.cleanup_ctx
        monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
        with pytest.raises(RuntimeError, match="isolated"):
            await extension.on_load()
        monkeypatch.setattr(entry, "TEST_ROOT", tmp_path)
        root = tmp_path / "run" / ".astrophoto"
        monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(root))
        await extension.on_load()
        await (await entry.comfy_entrypoint()).on_load()
        assert await extension.get_node_list() == []
        assert len(host.cleanup_ctx) == 1
        runner = web.AppRunner(host)
        await runner.setup()
        try:
            assert (root / "logs").is_dir()
        finally:
            await runner.cleanup()

    asyncio.run(exercise())


def test_project_entry_registers_core_nodes(tmp_path, monkeypatch, fake_host):
    from dataclasses import replace

    from tests.support.nodes.examples import examples, source

    from astrophoto_software import registry as bundles

    installed = replace(examples, id="fixture", nodes=(replace(source, node_id="FixtureSource"),))
    monkeypatch.setattr(bundles, "installed_bundles", lambda: (installed,))
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
    entry = load_entry(Path(__file__).parents[3] / "__init__.py")

    async def exercise():
        """Load the trusted host catalog and check the core registration."""
        extension = await entry.comfy_entrypoint()
        await extension.on_load()
        names = [node.__name__ for node in await extension.get_node_list()]
        assert "PreviewTarget" in names and "FixtureSource" in names

    asyncio.run(exercise())


def test_project_entry_skips_core_resources_on_untrusted_host(tmp_path, monkeypatch, fake_host):
    from dataclasses import replace

    from tests.support.nodes.examples import examples, source

    from astrophoto.host import extension as host_extension
    from astrophoto_software import registry as bundles

    entry = load_entry(Path(__file__).parents[3] / "__init__.py")
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
    installed = replace(examples, id="fixture", nodes=(replace(source, node_id="FixtureSource"),))
    monkeypatch.setattr(bundles, "installed_bundles", lambda: (installed,))
    monkeypatch.setattr(host_extension, "trusted_deployment", lambda *args, **kwargs: False)
    app = host_extension.load_extension()

    async def exercise():
        """Check resource exclusion at the untrusted entry point."""
        extension = await entry.comfy_entrypoint()
        await extension.on_load()
        assert app.node_types == {"FixtureSource"}
        assert set(app.software.software_items_by_id) == {"fixture"}
        assert [node.__name__ for node in await extension.get_node_list()] == ["FixtureSource"]

    asyncio.run(exercise())


def test_project_entry_reserves_host_port_before_site_start(tmp_path, monkeypatch, fake_host):
    from astrophoto_software import registry as bundles

    monkeypatch.setattr(bundles, "installed_bundles", lambda: ())
    server, args = fake_host
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(args.port))
    entry = load_entry(Path(__file__).parents[3] / "__init__.py")
    assert entry.WEB_DIRECTORY == "./js"

    async def exercise():
        extension = await entry.comfy_entrypoint()
        await extension.on_load()
        await (await entry.comfy_entrypoint()).on_load()
        assert len(server.app.cleanup_ctx) == 1
        server.app.add_routes(server.routes)
        runner = web.AppRunner(server.app)
        await runner.setup()
        try:
            site = web.TCPSite(runner, args.listen, args.port)
            await site.start()
            base = f"http://{args.listen}:{args.port}/astrophoto/v1"
            async with ClientSession() as session:
                headers = {"X-AstroPhoto-Local": "1"}
                status = await (await session.get(base + "/status", headers=headers)).json()
                assert status["storage"]["status"] == "ready"
                assert status["mcp"] == {"status": "failed", "reason_code": "port_in_use"}
                headers.update({"X-AstroPhoto-Runtime-ID": status["runtime_id"], "Sec-Fetch-Site": "same-origin"})
                retry = await (await session.post(base + "/mcp/retry", json={}, headers=headers)).json()
                assert retry["mcp"] == status["mcp"]
                assert retry["capabilities"] == status["capabilities"]
                for key in ("equipment", "equipment_setups", "assets", "asset_import", "tasks"):
                    assert status["capabilities"][key] == {"available": True}
                details = await (await session.get(base + "/mcp", headers=headers)).json()
                assert details["error"] == {"code": "PORT_IN_USE", "port": args.port}
                assert details["url"] is None
                assert (await session.get(base + "/test/probe", headers=headers)).status == 404
        finally:
            await runner.cleanup()

    asyncio.run(exercise())
