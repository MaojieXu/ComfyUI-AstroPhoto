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

    components = import_module("astrophoto.workflow.node_definition")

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
    api = import_module("astrophoto.api.routes")
    boot = import_module("astrophoto.host.bootstrap")
    components = import_module("astrophoto.workflow.node_definition")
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
    api = import_module("astrophoto.api.routes")
    boot = import_module("astrophoto.host.bootstrap")
    source_node = next(item for item in import_module("astrophoto.nodes.registry").CORE_BUNDLE.registrations
                       if item.node_id == "AstroPhotoFileSource")
    assert source_node.node is import_module("astrophoto.nodes.file_source").NODE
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

                before = fits.getdata(path).copy()
                fits.writeto(source, pixels * 2, overwrite=True)
                response = await client.post(api.BASE + "/node-components/fits-preview", headers=origin,
                                             json={**options, "display_factor": 16, "display_stretch_mode": "none"})
                assert response.status == 200, await response.text()
                path = next((node / "preview/input/source").glob("*/image.fit"))
                np.testing.assert_allclose(fits.getdata(path), before * 2)
                assert list((node / "preview").rglob("*.fit")) == [path]

                await snapshot(2, {tab: ["1"], other: ["9"]})
                assert not unused.exists()
                with store.use(f"tab-{tab}/node-1"):
                    await snapshot(3, {other: ["9"]})
                    assert node.is_dir()
                    assert keep.is_dir()
                assert not root.exists()
                assert keep.is_dir()
            async with asyncio.timeout(10):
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


def test_crop_http_placement_and_agent_result_are_distinct(extension):
    """Only the Inspector needs the input canvas. The agent receives a true crop."""
    import base64
    from astrophoto.nodes.registry import NODE_DEFINITIONS
    from astrophoto_software.test.bundle import PreviewBundle
    from tests.integration.test_canvas_direct import _agent, _host
    from astrophoto.host.bootstrap import initialize_storage_runtime
    from astrophoto.api.routes import BASE, register_routes

    runtime = _host(extension.home / "crop-data")
    runtime.previews = {entry.node_id: entry for entry in (*NODE_DEFINITIONS, *PreviewBundle.registrations)}
    initialize_storage_runtime(runtime)
    register_routes(extension.routes, runtime)
    app = web.Application()
    app.add_routes(extension.routes)
    source = extension.home / "crop.fit"
    fits.writeto(source, np.linspace(0, 1, 768, dtype="f4").reshape(24, 32), fits.Header({"ROWORDER": "TOP-DOWN"}))
    tab = str(uuid4())
    graph = {"1": dict(type="AstroPhotoFileSource", inputs=dict(source=str(source))),
             "2": dict(type="TestCrop", inputs=dict(image=dict(node="1", port="file_path"), area=[3, 1, 20, 12]))}

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url("/").origin())}
            async with client.ws_connect(BASE + "/canvas/socket?scoped_nodes=4", headers=origin) as page:
                await page.receive_json(timeout=3)
                await page.send_json({"cache_snapshot": {"revision": 1, "tabs": {tab: list(graph)}}})
                assert (await page.receive_json(timeout=3))["cache_result"]["error"] is None
                response = await client.post(BASE + "/node-components/preview", headers=origin, json={
                    "tab": tab, "sequence": 1, "binning": 2, "graph": graph,
                    "target": dict(node="2", direction="output", port="result", compare_input="image", mode="none")})
                assert response.status == 200, await response.text()
                pair = await response.json()
                single = await client.post(BASE + "/node-components/preview", headers=origin, json={
                    "tab": tab, "sequence": 1, "binning": 2, "graph": graph,
                    "target": dict(node="2", direction="input", port="image", mode="none")})
                assert single.status == 200, await single.text()
                input_version = (await single.json())["version"]
                assert input_version and input_version != pair["version"]
                assert pair["placement"] == dict(input_version=input_version, input_original=[32, 24], input_dimensions=[16, 12], rect=[1, 0, 11, 7])
                assert pair["dimensions"] == [11, 7] and pair["original"] == [20, 12] and not pair["aligned"]
                with Image.open(BytesIO(base64.b64decode(pair["before"]))) as before:
                    expected = np.array(before)[0:7, 1:12]
                with Image.open(BytesIO(base64.b64decode(pair["image"]))) as result:
                    np.testing.assert_array_equal(np.array(result), expected)
                async with _agent(runtime) as call:
                    pending = asyncio.create_task(call("node_preview", canvas_id=tab, node_id=2, port="result", stretch="none"))
                    for action in ("draft_list", "draft_preview"):
                        request = await page.receive_json(timeout=3)
                        assert request["action"] == action
                        payload = (dict(canvases=[dict(canvas_id=tab, active=True, modified=True, name="test")])
                                   if action == "draft_list" else
                                   dict(canvas_id=tab, revision=str(uuid4()), node_id=2, graph=graph, binning=2, sequence=2))
                        await page.send_json(dict(command_id=request["command_id"], state="completed", **payload))
                    reply = await pending
                    assert not reply.is_error and "placement" not in reply.structured_content
                    block, = [b for b in reply.content if b.type == "image"]
                    with Image.open(BytesIO(base64.b64decode(block.data))) as png:
                        np.testing.assert_array_equal(np.array(png), expected)
    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()


def test_declared_folder_and_selection_reuse_frames(extension):
    import base64
    import json
    from astrophoto.nodes.registry import NODE_DEFINITIONS
    from astrophoto_software.test.bundle import TestBundle

    api = import_module("astrophoto.api.routes")
    boot = import_module("astrophoto.host.bootstrap")
    runtime = boot.bootstrap(lambda: True, boot.AppConfig("test", "0.0.1", extension.home / "data"))
    runtime.trusted_local = True
    runtime.previews = {r.node_id: r for r in (*NODE_DEFINITIONS, *TestBundle.registrations)}
    boot.initialize_storage_runtime(runtime)
    api.register_routes(extension.routes, runtime)
    app = web.Application()
    app.add_routes(extension.routes)
    folder = extension.home / "frames"
    folder.mkdir()
    (folder / "notes.txt").write_text("notes")
    (folder / "catalog.json").write_text("{}")
    names = ["one.fit", "two.fit", "other.fit"]
    for index, name in enumerate(names):
        fits.writeto(folder / name, np.arange(64, dtype="float32").reshape(8, 8) + index)
    tab = str(uuid4())
    graph = {
        "1": {"type": "AstroPhotoFolderSource", "inputs": {"source": str(folder)}},
        "2": {"type": "AstroPhotoExtractFiles", "inputs": {
            "folder_path": {"node": "1", "port": "folder_path"}, "selection": json.dumps(names[:2])}},
        "4": {"type": "AstroPhotoExtractFile", "inputs": {
            "folder_path": {"node": "1", "port": "folder_path"}, "selection": "notes.txt"}},
        "3": {"type": "TestMultiplyPixelsBatch", "inputs": {
            "image": {"node": "1", "port": "folder_path"}, "factor": 2}},
    }

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url("/").origin())}
            async with client.ws_connect(api.BASE + "/canvas/socket?scoped_nodes=4", headers=origin) as page:
                await page.receive_json(timeout=3)
                await page.send_json({"cache_snapshot": {"revision": 1, "tabs": {tab: list(graph)}}})
                assert (await page.receive_json(timeout=3))["cache_result"]["error"] is None

                async def preview(node, *, frame=None, members=False):
                    target = {"node": node, "direction": "input" if members else "output",
                              "port": "result" if node == "3" else "folder_path", "frame": frame, "members_only": members}
                    response = await client.post(api.BASE + "/node-components/preview", headers=origin, json={
                        "tab": tab, "binning": 2, "graph": graph, "target": target})
                    assert response.status == 200, await response.text()
                    body = await response.json()
                    if members:
                        assert not body.get("image")
                    else:
                        with Image.open(BytesIO(base64.b64decode(body["image"]))) as image:
                            assert image.size == (4, 4)
                            image.load()
                    return body

                assert (await preview("2", members=True))["total"] == 5
                assert (await preview("4", members=True))["total"] == 3
                assert (await preview("1"))["file_count"] == 5
                invalid = await client.post(api.BASE + "/node-components/preview", headers=origin, json={
                    "tab": tab, "binning": 2, "graph": graph,
                    "target": {"node": "4", "direction": "output", "port": "file_path"}})
                assert invalid.status == 422, await invalid.text()
                muted = {**graph, "3": {"type": "TestMultiplyPixelsBatch", "inputs": {"factor": 2}}}
                gap = await client.post(api.BASE + "/node-components/preview", headers=origin, json={
                    "tab": tab, "binning": 2, "graph": muted,
                    "target": {"node": "3", "direction": "output", "port": "result"}})
                assert gap.status == 404, await gap.text()
                details = (await gap.json())["error"]["details"]
                assert (details["missing_node"], details["missing_port"]) == ("3", "image")
                for node, count in (("1", 3), ("2", 2), ("3", 3)):
                    first = await preview(node)
                    assert len(first["frames"]) == count
                    second = await preview(node, frame=first["frames"][1]["id"])
                    assert second["version"] != first["version"]
                    assert (await preview(node, frame=first["frame"]))["version"] == first["version"]
                from tests.integration.test_canvas_direct import _agent

                async with _agent(runtime) as call:
                    for sequence, index in enumerate((0, 2), 1):
                        operation = asyncio.create_task(call("node_preview", canvas_id=tab, node_id=3,
                                                             port="result", index=index))
                        locate = await page.receive_json(timeout=3)
                        assert locate["action"] == "draft_list"
                        await page.send_json(dict(state="completed", command_id=locate["command_id"],
                                                  canvases=[dict(canvas_id=tab, name="A", active=True, modified=False)]))
                        read = await page.receive_json(timeout=3)
                        assert read["action"] == "draft_preview"
                        await page.send_json(dict(state="completed", command_id=read["command_id"], canvas_id=tab,
                                                  revision=str(uuid4()), sequence=sequence, node_id=3, graph=graph, binning=2))
                        observed = (await operation).structured_content
                        assert observed["index"] == index and observed["count"] == 3
                        if index == 0:
                            assert observed["current"] == "result:" + first["version"]
                        shared = await preview("3", frame=observed["frame_id"])
                        assert "result:" + shared["version"] == observed["current"]
                await page.send_json({"cache_snapshot": {"revision": 2, "tabs": {}}})
                assert (await page.receive_json(timeout=3))["cache_result"]["error"] is None
                assert not (runtime.storage.node_results.root / f"tab-{tab}").exists()

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()
