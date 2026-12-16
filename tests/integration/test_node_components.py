import asyncio
from importlib import import_module
from io import BytesIO
from uuid import uuid4

import numpy as np
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from astropy.io import fits
from PIL import Image


def test_declared_folder_and_selection_reuse_frames(extension):
    import base64
    import json
    from astrophoto.nodes.registry import NODE_DEFINITIONS

    api = import_module("astrophoto.api.routes")
    boot = import_module("astrophoto.host.bootstrap")
    runtime = boot.bootstrap(lambda: True, boot.AppConfig("test", "0.0.1", extension.home / "data"))
    runtime.trusted_local = True
    runtime.previews = {r.node_id: r for r in NODE_DEFINITIONS}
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
                              "port": "folder_path", "frame": frame, "members_only": members}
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
                for node, count in (("1", 3), ("2", 2)):
                    first = await preview(node)
                    assert len(first["frames"]) == count
                    second = await preview(node, frame=first["frames"][1]["id"])
                    assert second["version"] != first["version"]
                    assert (await preview(node, frame=first["frame"]))["version"] == first["version"]
                await page.send_json({"cache_snapshot": {"revision": 2, "tabs": {}}})
                assert (await page.receive_json(timeout=3))["cache_result"]["error"] is None
                assert not (runtime.storage.node_results.root / f"tab-{tab}").exists()

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()
