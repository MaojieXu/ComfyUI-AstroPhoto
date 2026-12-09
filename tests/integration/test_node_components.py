import asyncio
from importlib import import_module
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
from aiohttp import WSMsgType, web
from aiohttp.test_utils import TestClient, TestServer
from astropy.io import fits
from PIL import Image


async def read_preview(response):
    """Return the declared geometry and PNG body of a preview response."""
    assert response.status == 200, await response.text()
    assert response.headers["Content-Type"] == "image/png"
    return (int(response.headers["X-Preview-Width"]), int(response.headers["X-Preview-Height"]),
            int(response.headers["X-Preview-Channels"]), await response.read())


def test_average_node_registers_executes_and_exposes_one_line_preview(extension, monkeypatch):
    from comfy_api import latest

    package = extension.module.__name__
    components = import_module(f"{package}.astrophoto.workflow.node_definition")

    class Output:
        def __init__(self, *args, ui=None, expand=None):
            self.args, self.ui, self.expand = args, ui, expand
            self.block_execution = None

    seen = []
    file = {"filename": "preview.png", "subfolder": "", "type": "temp"}

    def preview(image):
        seen.append(image)
        return SimpleNamespace(as_dict=lambda: {"images": [file]})

    monkeypatch.setattr(latest.io, "NodeOutput", Output)
    monkeypatch.setattr(latest, "ui", SimpleNamespace(PreviewImage=preview), raising=False)

    def average_images(a, b, c):
        return (a + b + c) / 3

    declaration = components.NodeDefinition(
        node_id="AstroPhotoAverageImages",
        inputs=tuple(components.Input(name, "IMAGE") for name in ("a", "b", "c")),
        outputs=(components.Output("image", "IMAGE"),),
        backend=average_images,
        preview=components.Preview.output("image"),
    )
    node = declaration.load()
    schema = node.define_schema()
    assert schema.node_id == declaration.node_id
    assert schema.is_output_node
    assert [port.id for port in schema.inputs] == ["a", "b", "c"]
    assert [port.io_type for port in schema.inputs] == ["IMAGE"] * 3
    assert schema.outputs[0].io_type == "IMAGE"
    values = tuple(np.full((1, 4, 4, 3), level) for level in (0, 0.5, 1))
    result = node.execute(*values)
    np.testing.assert_array_equal(result.args[0], values[1])
    assert seen[0] is result.args[0]
    assert result.ui == {"astrophoto_preview_images": [file]}


def test_display_preview_loads_fits_and_returns_original_coordinates(extension, tmp_path):
    package = extension.module.__name__
    api = import_module(f"{package}.astrophoto.api.routes")
    boot = import_module(f"{package}.astrophoto.host.bootstrap")
    components = import_module(f"{package}.astrophoto.workflow.node_definition")
    declaration = components.NodeDefinition(
        node_id="SelectRegion",
        inputs=(components.Input("frame", "IMAGE_PATH"), components.Input("region", "String"),
                components.Input("position", "String")),
        backend=lambda **_inputs: None,
        preview=components.Preview.input("frame", rectangle="region", point="position"),
    )
    runtime = boot.bootstrap(lambda: True, boot.AppConfig("test", "0.0.1", tmp_path / "data"))
    runtime.previews = {declaration.node_id: declaration}
    runtime.trusted_local = True
    api.register_routes(extension.routes, runtime)
    app = web.Application()
    app.add_routes(extension.routes)
    source = tmp_path / "source.fits"
    data = np.linspace(0.12, 0.21, 2048 * 1024, dtype=np.float32).reshape(1024, 2048)
    fits.writeto(source, data)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            headers = {"X-AstroPhoto-Local": "1"}
            root = api.BASE + "/node-components"
            response = await client.get(root + "/widgets", headers=headers)
            assert response.status == 200
            assert (await response.json())["nodes"] == [
                {"node_type": "SelectRegion", "mode": "input", "port": "frame",
                 "rectangle": "region", "point": "position", "output_port": None},
            ]
            boot.initialize_storage_runtime(runtime)
            width, height, _, png = await read_preview(
                await client.post(root + "/fits-preview", headers=headers, json={"image_path": str(source)}))
            assert (width, height) == (2048, 1024)
            with Image.open(BytesIO(png)) as image:
                assert image.width < width
                assert image.width == image.height * 2
            options = {"image_path": str(source), "display_factor": 16, "display_linked": False}
            previews = []
            for enabled in (True, False):
                _, _, channels, png = await read_preview(await client.post(
                    root + "/fits-preview", headers=headers, json={**options, "display_auto_stretch": enabled}))
                assert channels == 1
                with Image.open(BytesIO(png)) as image:
                    assert image.size == (128, 64)
                    previews.append(image.tobytes())
            assert previews[0] != previews[1]
            response = await client.post(root + "/fits-preview", json={"image_path": str(source)})
            assert response.status == 403
            assert (await response.json())["error"]["code"] == "UNAUTHORIZED_STORAGE_OPERATION"
            response = await client.post(root + "/fits-preview", headers=headers,
                                         json={"image_path": str(source), "display_factor": 3})
            assert response.status == 422
            assert (await response.json())["error"]["code"] == "INVALID_REQUEST"
            np.testing.assert_array_equal(fits.getdata(source), data)

    asyncio.run(exercise())


def test_file_source_cache_reuses_linear_frames_and_retires_by_tab(extension, tmp_path, monkeypatch):
    package = extension.module.__name__
    api = import_module(f"{package}.astrophoto.api.routes")
    boot = import_module(f"{package}.astrophoto.host.bootstrap")
    source_node = import_module(f"{package}.extension.core.nodes.file_source").FILE_SOURCE
    runtime = boot.bootstrap(lambda: True, boot.AppConfig("test", "0.0.1", tmp_path / "data"))
    runtime.trusted_local = True
    runtime.previews = {source_node.node_id: source_node}
    boot.initialize_storage_runtime(runtime)
    store = runtime.storage.node_results
    api.register_routes(extension.routes, runtime)
    app = web.Application()
    app.add_routes(extension.routes)
    websocket_response = web.WebSocketResponse

    def fast_heartbeat(**options):
        return websocket_response(**{**options, "heartbeat": 0.5})

    source = tmp_path / "source.fits"
    pixels = np.linspace(0.1, 0.25, 131 * 75, dtype=np.float32).reshape(75, 131)
    fits.writeto(source, pixels)
    tab, other = str(uuid4()), str(uuid4())
    root, keep = (store.root / f"tab-{key}" for key in (tab, other))
    node = root / "node-1"

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url("/").origin())}
            async with client.ws_connect(api.BASE + "/canvas/socket", headers=origin) as page:
                await page.receive_json(timeout=3)

                async def snapshot(revision, tabs):
                    await page.send_json({"cache_snapshot": {"revision": revision, "tabs": tabs}})
                    assert (await page.receive_json(timeout=3)) == {"cache_result": {"revision": revision, "error": None}}

                await snapshot(1, {tab: ["1", "2"], other: ["9"]})
                assert node.is_dir()
                unused = root / "node-2"
                assert unused.is_dir()
                assert not (unused / "preview").exists()
                options = {"image_path": str(source), "cache_node": {"tab_id": tab, "node_id": "1",
                           "node_type": source_node.node_id}}
                variants = []
                for factor in (1, 2, 4, 8, 16):
                    for mode in (("none", "normal", "strong") if factor == 16 else ("normal",)):
                        width, height, _, png = await read_preview(await client.post(
                            api.BASE + "/node-components/fits-preview", headers=origin,
                            json={**options, "display_factor": factor, "display_stretch_mode": mode}))
                        with Image.open(BytesIO(png)) as image:
                            assert image.size == (width, height)
                            assert abs(image.width - 131 / factor) < 1 and abs(image.height - 75 / factor) < 1
                            if factor == 16:
                                variants.append(image.tobytes())
                        path = next((node / "preview/input/source").glob("*/image.fit"))
                        assert list((node / "preview").rglob("*.fit")) == [path]
                        revisions = path.stat().st_mtime_ns
                        if mode == "none":
                            first = revisions
                        elif factor == 16:
                            assert revisions == first
                assert len(set(variants)) == 3
                assert not (node / "outputs").exists()
                np.testing.assert_array_equal(fits.getdata(source), pixels)

                fits.writeto(source, pixels * 2, overwrite=True)
                response = await client.post(api.BASE + "/node-components/fits-preview", headers=origin,
                                             json={**options, "display_factor": 16, "display_stretch_mode": "none"})
                assert response.status == 200, await response.text()
                path = next((node / "preview/input/source").glob("*/image.fit"))
                assert [path.stat().st_mtime_ns] != first
                assert list((node / "preview").rglob("*.fit")) == [path]

                await snapshot(2, {tab: ["1"], other: ["9"]})
                assert not unused.exists()
                with store.use(f"tab-{tab}/node-1"):
                    await snapshot(3, {other: ["9"]})
                    assert node.is_dir()
                    assert keep.is_dir()
                assert not root.exists()
                assert keep.is_dir()
            async with asyncio.timeout(3):
                while keep.exists():
                    await asyncio.sleep(0.01)
            monkeypatch.setattr(web, "WebSocketResponse", fast_heartbeat)
            expired = str(uuid4())
            hung = store.root / f"tab-{expired}"
            async with client.ws_connect(api.BASE + "/canvas/socket", headers=origin, autoping=False) as page:
                await page.receive_json(timeout=3)
                await page.send_json({"cache_snapshot": {"revision": 1, "tabs": {expired: ["1"]}}})
                assert (await page.receive_json(timeout=3))["cache_result"]["error"] is None
                assert hung.is_dir()
                assert (await page.receive(timeout=3)).type == WSMsgType.PING
                async with asyncio.timeout(3):
                    while hung.exists():
                        await asyncio.sleep(0.01)

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()


def test_folder_preview_caches_each_viewed_image_and_keeps_the_last_eight(extension, monkeypatch):
    api = import_module(f"{extension.module.__name__}.astrophoto.api.routes")
    boot = import_module(f"{extension.module.__name__}.astrophoto.host.bootstrap")
    folder_node = import_module(f"{extension.module.__name__}.extension.core.nodes.folder_source").FOLDER_SOURCE
    runtime = boot.bootstrap(lambda: True, boot.AppConfig("test", "0.0.1", extension.home / "data"))
    runtime.trusted_local = True
    runtime.previews = {folder_node.node_id: folder_node}
    boot.initialize_storage_runtime(runtime)
    store = runtime.storage.node_results
    api.register_routes(extension.routes, runtime)
    app = web.Application()
    app.add_routes(extension.routes)

    frames = extension.home / "frames"
    frames.mkdir()
    sources = []
    for index in range(10):
        source = frames / f"frame{index}.fits"
        fits.writeto(source, np.linspace(0.1, 0.25 + index / 100, 64 * 40, dtype=np.float32).reshape(40, 64))
        sources.append(source)
    tab = str(uuid4())
    node = store.root / f"tab-{tab}" / "node-1"
    entry = node / "preview/input/source"

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url("/").origin())}
            async with client.ws_connect(api.BASE + "/canvas/socket", headers=origin) as page:
                await page.receive_json(timeout=3)
                await page.send_json({"cache_snapshot": {"revision": 1, "tabs": {tab: ["1"]}}})
                assert (await page.receive_json(timeout=3))["cache_result"]["error"] is None

                async def preview(source):
                    response = await client.post(api.BASE + "/node-components/fits-preview", headers=origin, json={
                        "image_path": str(source), "display_factor": 2,
                        "cache_node": {"tab_id": tab, "node_id": "1", "node_type": folder_node.node_id}})
                    await read_preview(response)
                    return {path.parent.name: path.stat().st_mtime_ns for path in entry.glob("*/image.fit")}

                first = await preview(sources[0])
                assert len(first) == 1
                assert first == await preview(sources[0]), "the same image must reuse its cached linear file"

                second = await preview(sources[1])
                assert len(second) == 2, "viewing another image adds one entry"
                assert {key: second[key] for key in first} == first, "the previous image keeps its cache"
                assert (entry / next(iter(first)) / "meta.json").is_file()

                for source in sources[2:]:
                    await preview(source)
                kept = {path.parent.name for path in entry.glob("*/image.fit")}
                assert len(kept) == 8, "one port keeps the eight most recently viewed images"
                assert next(iter(second)) not in kept or next(iter(first)) not in kept

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()

def test_extract_files_reuses_its_per_file_preview_cache(extension, monkeypatch):
    api = import_module(f"{extension.module.__name__}.astrophoto.api.routes")
    boot = import_module(f"{extension.module.__name__}.astrophoto.host.bootstrap")
    extract = import_module(f"{extension.module.__name__}.extension.core.nodes.extract_files").EXTRACT_FILES
    runtime = boot.bootstrap(lambda: True, boot.AppConfig("test", "0.0.1", extension.home / "data2"))
    runtime.trusted_local = True
    runtime.previews = {extract.node_id: extract}
    boot.initialize_storage_runtime(runtime)
    store = runtime.storage.node_results
    api.register_routes(extension.routes, runtime)
    app = web.Application()
    app.add_routes(extension.routes)

    folder = extension.home / "extract"
    folder.mkdir()
    first, second = folder / "one.fits", folder / "two.fits"
    for index, path in enumerate((first, second)):
        fits.writeto(path, np.linspace(0.1, 0.3 + index / 10, 64 * 40, dtype=np.float32).reshape(40, 64))
    tab = str(uuid4())
    entry = store.root / f"tab-{tab}" / "node-1" / "preview/input/folder_path"

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url("/").origin())}
            async with client.ws_connect(api.BASE + "/canvas/socket", headers=origin) as page:
                await page.receive_json(timeout=3)
                await page.send_json({"cache_snapshot": {"revision": 1, "tabs": {tab: ["1"]}}})
                assert (await page.receive_json(timeout=3))["cache_result"]["error"] is None

                async def preview(source):
                    response = await client.post(api.BASE + "/node-components/fits-preview", headers=origin, json={
                        "image_path": str(source), "display_factor": 2,
                        "cache_node": {"tab_id": tab, "node_id": "1", "node_type": extract.node_id}})
                    await read_preview(response)
                    return {path.parent.name: path.stat().st_mtime_ns for path in entry.glob("*/image.fit")}

                one = await preview(first)
                assert len(one) == 1
                assert one == await preview(first)
                both = await preview(second)
                assert len(both) == 2 and set(one) <= set(both)

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()
