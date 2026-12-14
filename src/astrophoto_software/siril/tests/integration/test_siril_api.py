"""Native aiohttp routes and live asset/cache paths in a temporary Data Root."""

import asyncio
from uuid import uuid4

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from astropy.io import fits
import numpy as np

from astrophoto.api.routes import register_routes
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.core.config import AppConfig
from astrophoto.database.models import Asset, AssetLocation
from astrophoto_software.siril.bundle import SirilBundle
from astrophoto_software.siril.commands import catalogue
from astrophoto_software.siril.processing import parameters

BASE = "/astrophoto/v1"
LOCAL = {"X-AstroPhoto-Local": "1"}


def test_siril_extension_configure_enable_and_clear(tmp_path, monkeypatch):
    from astrophoto_software.siril import software

    data = tmp_path / "data"
    cli = tmp_path / "siril-cli.exe"
    identity = [1, 2, 3]
    monkeypatch.setattr(software, "executable", lambda _: (cli, identity))
    monkeypatch.setattr(
        software.SoftwareService, "probe",
        lambda self, path: {"path": path, "version": "1.4.5", "fingerprint": identity, "verified_at": "test"},
    )
    bundle = SirilBundle()
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", data), processing_bundle=bundle)
    initialize_storage_runtime(runtime)
    runtime.trusted_local = True
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)
    directory = data / "extensions/siril"
    siril = BASE + "/software/siril"

    async def exercise():
        async with TestClient(TestServer(app), headers=LOCAL) as client:
            assert not directory.exists() and bundle.previews is None
            rejected = await client.put(siril + "/enabled", json={"enabled": True})
            assert (await rejected.json())["error"]["code"] == "SIRIL_NOT_CONFIGURED"
            configured = await client.put(siril, json={"path": str(cli)})
            assert configured.status == 200
            state = await configured.json()
            assert state["state"] == "ready" and not state["enabled"]
            assert not directory.exists() and bundle.previews is None

            enabled = await client.put(siril + "/enabled", json={"enabled": True})
            assert enabled.status == 200 and (await enabled.json())["enabled"]
            assert all((directory / name).is_dir() for name in ("logs", "settings", "resources"))
            previews = bundle.previews
            assert previews is not None
            repeated = await client.put(siril + "/enabled", json={"enabled": True})
            assert repeated.status == 200 and bundle.previews is previews

            with runtime.storage.formal_processing:
                busy = await client.delete(siril)
                assert busy.status == 423 and (await busy.json())["error"]["code"] == "SIRIL_BUSY"
                assert bundle.previews is previews
            still_configured = await client.get(siril)
            assert (await still_configured.json())["enabled"]

            cleared = await client.delete(siril)
            assert cleared.status == 200
            state = await cleared.json()
            assert state["state"] == "SIRIL_NOT_CONFIGURED" and not state["enabled"]
            assert bundle.previews is None and directory.is_dir()

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()


def test_reconnecting_enabled_siril_recovers_preview_after_reopen(tmp_path, monkeypatch):
    from astrophoto_software.siril import software

    data = tmp_path / "data"
    old_cli = tmp_path / "old" / "siril-cli.exe"
    new_cli = tmp_path / "new" / "siril-cli.exe"
    fingerprints = {old_cli: [1, 2, 3], new_cli: [4, 5, 6]}

    def executable(value):
        from pathlib import Path
        path = Path(value)
        if path not in fingerprints:
            raise software.errors.StorageError("SIRIL_EXECUTABLE_INVALID")
        return path, fingerprints[path]

    def probe(self, value):
        path, identity = executable(value)
        return {"path": str(path), "version": "1.4.5", "fingerprint": identity, "verified_at": "test"}

    monkeypatch.setattr(software, "executable", executable)
    monkeypatch.setattr(software.SoftwareService, "probe", probe)
    bundle = SirilBundle()
    config = AppConfig("test", "0.0.1", data)
    runtime = bootstrap(lambda: True, config, processing_bundle=bundle)
    initialize_storage_runtime(runtime)
    try:
        bundle.software.save(str(old_cli))
        bundle.software.set_enabled(True)
        assert bundle.require_previews() is not None
    finally:
        runtime.lifecycle.close()
    del fingerprints[old_cli]

    runtime = bootstrap(lambda: True, config, processing_bundle=bundle)
    initialize_storage_runtime(runtime)
    runtime.trusted_local = True
    app = web.Application()
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app.add_routes(routes)
    siril = BASE + "/software/siril"

    def fail_to_save(*_args):
        raise software.errors.StorageError("INTERNAL_STORAGE_ERROR")

    async def exercise():
        async with TestClient(TestServer(app), headers=LOCAL) as client:
            before = await (await client.get(siril)).json()
            assert before["enabled"] and before["state"] == "SIRIL_EXECUTABLE_INVALID"
            assert bundle.previews is None

            with monkeypatch.context() as patch:
                patch.setattr(software.storage_config, "write_storage_settings", fail_to_save)
                rejected = await client.put(siril, json={"path": str(new_cli)})
                assert rejected.status == 500
                assert bundle.previews is None and not bundle.lifecycle.active
            assert (await (await client.get(siril)).json())["path"] == str(old_cli)

            connected = await client.put(siril, json={"path": str(new_cli)})
            assert connected.status == 200
            state = await connected.json()
            assert state["state"] == "ready" and state["enabled"]
            previews = bundle.require_previews()
            repeated = await client.put(siril, json={"path": str(new_cli)})
            assert repeated.status == 200 and bundle.require_previews() is previews

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()


def test_scientific_api_access_source_and_cache(tmp_path):
    app = web.Application()
    bundle = SirilBundle()
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "data"), processing_bundle=bundle)
    initialize_storage_runtime(runtime)
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app.add_routes(routes)
    sample = runtime.storage.root / "storage/objects/images/sample/external frame.fit"
    sample.parent.mkdir(parents=True)
    fits.writeto(sample, np.arange(100, dtype=np.uint16).reshape(10, 10))
    asset_id = str(uuid4())
    with runtime.storage.db.session() as db:
        db.add(Asset(id=asset_id, name=sample.name, size_bytes=sample.stat().st_size, mtime_ns=sample.stat().st_mtime_ns))
        db.flush()
        db.add(AssetLocation(id=str(uuid4()), asset_id=asset_id, workspace_id=runtime.storage.initial_workspace_id,
                             relative_key="objects/images/sample/external frame.fit"))

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            siril = BASE + "/software/siril"
            assert (await client.get(siril, headers=LOCAL)).status == 403
            runtime.trusted_local = True
            assert (await client.put(siril, json={"path": "bad"}, headers={**LOCAL, "Origin": "https://elsewhere.invalid"})).status == 403
            status = await client.get(siril, headers=LOCAL)
            assert (await status.json())["state"] == "SIRIL_NOT_CONFIGURED"
            catalog = await (await client.get(siril + "/commands", headers=LOCAL)).json()
            assert catalog["version"] == "1.4.5"
            assert catalog["commands"] == catalogue()["commands"]
            commands = {row["id"]: row for row in catalog["commands"]}
            assert {"load", "load_seq", "seqsubsky"}.isdisjoint(commands)
            assert commands["gauss"]["node_id"] == "AstroPhotoSiril_gauss"
            assert commands["neg"]["node_id"] == "AstroPhotoSiril_neg"
            assert commands["satu"]["node_id"] == "AstroPhotoSiril_satu"
            assert "sequence files" in commands["stack"]["requires"]
            assert commands["crop"]["category_zh"] == "04 跨阶段图像处理/01 几何与构图"
            assert "seqcrop" in commands["crop"]["search_aliases"]
            unknown = await client.post(BASE + "/previews/siril/nonexistent", headers=LOCAL, json={})
            assert (await unknown.json())["error"]["code"] == "SIRIL_COMMAND_NOT_AVAILABLE"
            invalid = await client.put(siril, headers=LOCAL, json={"path": "./program.exe"})
            assert (await invalid.json())["error"]["code"] == "SIRIL_EXECUTABLE_INVALID"
            invalid = await client.put(siril + "/enabled", headers=LOCAL, json={"enabled": "false"})
            assert (await invalid.json())["error"]["code"] == "INVALID_REQUEST"
            listing = await client.get(BASE + "/fits/assets", headers=LOCAL)
            assert (await listing.json())["assets"] == [{"id": asset_id, "name": sample.name}]
            body = {"asset_id": asset_id, "owner": str(uuid4()),
                    "parameters": parameters({"shadowsclip": -2.8, "targetbg": .25, "linked": True}, 3)}
            invalid = await client.post(BASE + "/previews/siril/autostretch", headers=LOCAL,
                                        json={**body, "input_factor": "2"})
            assert (await invalid.json())["error"]["code"] == "INVALID_PREVIEW_RESOLUTION"
            invalid = await client.post(BASE + "/previews/siril/autostretch", headers=LOCAL,
                                        json={**body, "display_factor": 3})
            assert (await invalid.json())["error"]["code"] == "INVALID_PREVIEW_RESOLUTION"
            invalid = await client.post(BASE + "/previews/siril/autostretch", headers=LOCAL,
                                        json={**body, "display_linked": "false"})
            assert (await invalid.json())["error"]["code"] == "INVALID_REQUEST"
            assert (await client.post(BASE + "/previews/autostretch", headers=LOCAL, json=body)).status == 404
            result = await client.post(BASE + "/previews/siril/autostretch", headers=LOCAL, json=body)
            assert result.status == 422
            assert (await result.json())["error"]["code"] == "SIRIL_NOT_CONFIGURED"

    try:
        asyncio.run(exercise())
    finally:
        runtime.storage.close()


def test_generic_scientific_nodes_and_routes_without_siril(extension, tmp_path):
    frame = tmp_path / "generic.fit"
    fits.writeto(frame, np.arange(100, dtype=np.uint16).reshape(10, 10))

    async def exercise():
        plugin = extension.module.AstroPhotoExtension()
        await plugin.on_load()
        plugin.runtime.lifecycle.open()
        await asyncio.to_thread(plugin.runtime.lifecycle.wait)
        plugin.runtime.trusted_local = True
        source, folder, collection, extract, collect_result = await plugin.get_node_list()
        extension.registry["AstroPhotoFileSource"] = source
        assert [node.define_schema().node_id for node in (source, folder, collection, extract, collect_result)] == [
            "AstroPhotoFileSource", "AstroPhotoFolderSource", "AstroPhotoAggregate", "AstroPhotoExtractFiles",
            "AstroPhotoCollectResult",
        ]
        assert source.execute(source=str(frame)).result == (str(frame),)
        app = web.Application()
        app.add_routes(extension.routes)
        try:
            async with TestClient(TestServer(app)) as client:
                status = await (await client.get(BASE + "/status")).json()
                capabilities = status["capabilities"]
                assert capabilities["storage"]["available"] and capabilities["equipment"]["available"]
                assert capabilities["software"] == capabilities["processing"] == {
                    "available": False, "reason": "not_implemented",
                }
                assert (await client.get(BASE + "/software/siril", headers=LOCAL)).status == 404
                assert (await client.post(BASE + "/previews/siril/autostretch", headers=LOCAL, json={})).status == 404
                routes = BASE + "/fits/assets"
                assert (await client.get(routes)).status == 403
                listing = await client.get(routes, headers=LOCAL)
                assert listing.status == 200 and (await listing.json())["assets"] == []

                settings = BASE + "/previews/settings"
                response = await client.get(settings, headers=LOCAL)
                assert response.status == 200
                before = await response.json()
                assert "input_factor" not in before
                change = {"expected_revision": before["revision"],
                          "canvas": {"width": 600, "max_height": 400}, "default_factor": 16}
                assert (await client.put(settings, json=change)).status == 403
                saved = await client.put(settings, headers=LOCAL, json=change)
                assert saved.status == 200 and (await saved.json())["revision"] == before["revision"] + 1
                assert (await client.put(settings, headers=LOCAL, json=change)).status == 409
                after = await (await client.get(settings, headers=LOCAL)).json()
                assert after["canvas"] == change["canvas"]
                assert after["default_factor"] == 16
                invalid = {"expected_revision": after["revision"],
                           "canvas": {"width": 1, "max_height": 400}}
                assert (await client.put(settings, headers=LOCAL, json=invalid)).status == 422
        finally:
            plugin.runtime.storage.operations.pool.shutdown()

    asyncio.run(exercise())



def test_formal_output_feeds_downstream_previews_before_and_after_collection(tmp_path, monkeypatch):
    from shutil import copyfile

    from astrophoto_software.siril import previews, processing
    from astrophoto_software.siril.commands import COMMANDS

    bundle = SirilBundle()
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "data"), processing_bundle=bundle)
    initialize_storage_runtime(runtime)
    runtime.trusted_local = True
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)

    def copy_frame(path, _config, _params, working, _checkpoint, **_options):
        output = working / "test.fit"
        copyfile(path, output)
        return output, "test-source-digest"

    monkeypatch.setattr(bundle.software, "current", lambda **_: {"verified_at": "test", "fingerprint": [], "version": "1.4.5"})
    bundle.lifecycle.set_enabled(True, lambda: None, busy=bundle.busy)
    monkeypatch.setattr(processing, "stretch", copy_frame)
    monkeypatch.setattr(previews, "stretch", copy_frame)
    source = tmp_path / "source.fit"
    fits.writeto(source, np.arange(100, dtype=np.uint16).reshape(10, 10))
    params = {"sigma": 1.5}

    async def preview(client, upstream, formal=None):
        body = {"image_path": str(upstream), "owner": str(uuid4()), "parameters": params}
        if formal:
            body["formal_id"] = formal
        response = await client.post(BASE + "/previews/siril/gauss", headers=LOCAL, json=body)
        assert response.status == 202
        job = BASE + "/previews/jobs/" + (await response.json())["job_id"]
        for _ in range(150):
            result = await (await client.get(job, headers=LOCAL)).json()
            if result["state"] in {"ready", "failed"}:
                break
            await asyncio.sleep(.025)
        assert result["state"] == "ready" and result["before"] and result["after"], result
        assert bool(result.get("formal")) == bool(formal)

    async def exercise():
        storage = runtime.storage
        upstream, upstream_id, _ = processing.formal_run(
            storage, bundle.software, str(source), params, lambda: None, lambda _: None, command=COMMANDS["gauss"],
        )
        with storage.db.session() as session:
            assert session.get(Asset, upstream_id) is None
        _, downstream_id, identity = processing.formal_run(
            storage, bundle.software, str(upstream), params, lambda: None, lambda _: None, command=COMMANDS["gauss"],
        )
        assert identity == upstream_id
        async with TestClient(TestServer(app)) as client:
            await preview(client, upstream)
            await preview(client, upstream, downstream_id)
            collected = await client.post(BASE + "/library/assets", headers={**LOCAL, "Sec-Fetch-Site": "same-origin"},
                                          json={"output_id": upstream_id})
            assert collected.status == 201
            assert (await collected.json())["id"] == upstream_id
            await preview(client, upstream, downstream_id)

    try:
        asyncio.run(exercise())
    finally:
        runtime.storage.close()


def test_autostretch_v3_shares_full_size_result_with_collection_and_export(extension, tmp_path, monkeypatch):
    import os
    import sys
    from pathlib import Path
    from types import ModuleType, SimpleNamespace

    import pytest

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    comfy = ModuleType("comfy")
    comfy.__path__ = []
    management = ModuleType("comfy.model_management")
    management.throw_exception_if_processing_interrupted = lambda: None
    monkeypatch.setitem(sys.modules, "comfy", comfy)
    monkeypatch.setitem(sys.modules, "comfy.model_management", management)
    host_output = tmp_path / "output"
    host_output.mkdir()
    monkeypatch.setattr(sys.modules["folder_paths"], "get_output_directory", lambda: str(host_output), raising=False)
    monkeypatch.setattr(sys.modules["server"].PromptServer.instance, "send_sync", lambda _name, _data: None, raising=False)
    source = tmp_path / "source.fit"
    fits.writeto(source, np.linspace(.04, .3, 64 * 40, dtype=np.float32).reshape(40, 64))
    original = source.read_bytes()

    async def exercise():
        plugin = await extension.module.comfy_entrypoint()
        await plugin.on_load()
        plugin.runtime.trusted_local = True
        plugin.runtime.lifecycle.open()
        await asyncio.to_thread(plugin.runtime.lifecycle.wait)
        plugin.processing_bundle.software.save(cli)
        plugin.processing_bundle.software.set_enabled(True)
        nodes = {node.define_schema().node_id: node for node in await plugin.get_node_list()}
        stretch = nodes["AstroPhotoSirilAutoStretch"]
        collect = nodes["AstroPhotoCollectResult"]
        export = nodes["AstroPhotoSiril_export"]
        for index, node in enumerate((stretch, export)):
            monkeypatch.setattr(node, "hidden", SimpleNamespace(unique_id=str(index), extra_pnginfo=None), raising=False)
        prompt = str(uuid4())
        provider = extension.host.cache_provider
        provider.on_prompt_start(prompt)
        try:
            result = stretch.execute(str(source), astrophoto_result_scope=str(uuid4()))
            path, formal = result.result
            assert result.ui["astrophoto_paths"] == [path, None]
            collected = collect.execute(formal)
            asset_id, = collected.result
            assert collected.ui["astrophoto_asset_id"] == [asset_id]
            exported, = export.execute(path, filename="stretch", astrophoto_result_scope=str(uuid4())).result
            storage = plugin.runtime.storage
            managed = storage.assets.resolve_asset(asset_id)
            assert managed != Path(path)
            assert Path(exported).parent == host_output
            assert managed.read_bytes() == Path(path).read_bytes() == Path(exported).read_bytes()
            assert fits.getdata(managed).shape == (40, 64)
            assert source.read_bytes() == original
            with storage.db.session() as session:
                assert session.get(Asset, asset_id) is not None
        finally:
            provider.on_prompt_end(prompt)

    asyncio.run(exercise())
