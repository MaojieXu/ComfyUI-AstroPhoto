"""PT3.3: exercise real providers and wire identities through an isolated draft."""

import asyncio
from contextlib import asynccontextmanager
from io import BytesIO
from base64 import b64decode
from uuid import uuid4

import numpy as np
from astropy.io import fits
from PIL import Image

from astrophoto.host.bootstrap import initialize_storage_runtime
from astrophoto.nodes.registry import NODE_DEFINITIONS
from astrophoto_software.test.bundle import TestBundle as Bundle, PreviewBundle
from tests.integration.test_canvas_direct import _agent, _host, _page


def images(reply, count):
    assert not reply.is_error, reply.content
    blocks = [item for item in reply.content if item.type == "image"]
    assert len(blocks) == len(reply.structured_content["images"]) == count
    result = []
    for item in blocks:
        assert item.mime_type == "image/png"
        with Image.open(BytesIO(b64decode(item.data, validate=True))) as png:
            assert png.format == "PNG"
            result.append(np.array(png))
    return result


@asynccontextmanager
async def live(root, graph, params, ports, *, binning=2):
    runtime = _host(root / "db")
    entries = (*NODE_DEFINITIONS, *Bundle.registrations, *PreviewBundle.registrations)
    runtime.previews = {entry.node_id: entry for entry in entries}
    initialize_storage_runtime(runtime)
    tab = str(uuid4())
    runtime.storage.node_results.sync_page("test", 1, {tab: list(graph)})
    writes = []

    async def serve(page):
        sequence = 0
        revision = str(uuid4())
        async for frame in page:
            msg = frame.json()
            reply = dict(command_id=msg["command_id"], state="completed", canvas_id=tab)
            if msg["action"] == "draft_list":
                reply.update(canvases=[dict(canvas_id=tab, name="temporary", active=True, modified=True)])
            elif msg["action"] == "draft_preview":
                sequence += 1
                reply.update(node_id=msg["node_id"], graph=graph, sequence=sequence, binning=binning)
            elif msg["action"] == "draft_node":
                reply.update(node_id=12, parameters=params, editable_parameters=list(params),
                             preview_ports=[dict(direction="output", port=p) for p in ports])
            elif msg["action"] == "draft_get":
                reply.update(workflow={"nodes": [dict(id=12, widgets_values_named=params, pos=[42, 17])]})
            else:
                assert msg["action"] == "draft_update" and msg["node_id"] == 12
                writes.append(msg["parameters"])
                params.update(msg["parameters"])
                graph["12"]["inputs"].update(params)
                revision = str(uuid4())
                reply.update(node_id=12, render="local", parameters=msg["parameters"])
            await page.send_json(dict(reply, revision=revision))

    try:
        async with _agent(runtime) as call, _page(runtime) as (_, ws, _), asyncio.timeout(40):
            relay = asyncio.create_task(serve(ws))
            try:
                yield call, tab, writes, runtime
            finally:
                relay.cancel()
                try:
                    await relay
                except asyncio.CancelledError:
                    pass
    finally:
        runtime.lifecycle.close()


def test_real_sigma_versions_are_not_transferable(tmp_path):
    folder = tmp_path / "frames"
    folder.mkdir()
    for index, value in enumerate([1, 2, 3, 4, 7]):
        fits.writeto(folder / f"{index}.fit", np.full((8, 12), value / 10, dtype="f4"))
    params = dict(sigma_high=3., sigma_low=3., max_iterations=1)
    graph = {
        "1": dict(type="AstroPhotoFolderSource", inputs=dict(source=str(folder))),
        "2": dict(type="AstroPhotoExtractFiles", inputs=dict(folder_path=dict(node="1", port="folder_path"),
                                                             selection='["0.fit","1.fit","2.fit","3.fit","4.fit"]')),
        "12": dict(type="TestSigmaClippingStack", inputs=dict(frames=dict(node="2", port="folder_path"), **params)),
    }

    async def run():
        ports = ["result", "rejection_map"]
        async with live(tmp_path, graph, params, ports) as (call, tab, writes, runtime):
            node = dict(canvas_id=tab, node_id=12)
            versions = []
            for port, value in zip(ports, [87, 0], strict=True):
                first = await call("node_preview", **node, port=port, stretch="none")
                np.testing.assert_allclose(images(first, 1)[0], value, atol=1)
                versions.append(first.structured_content["best"])
            assert versions[0].split(":")[1] == versions[1].split(":")[1]
            update = await call("node_update", **node, command_id=str(uuid4()), parameters={"sigma_high": 2.})
            assert update.data["state"] == "completed"
            pair = await call("node_compare", **node, port="result", stretch="none")
            for png, expected in zip(images(pair, 2), (87, 64), strict=True):
                np.testing.assert_allclose(png, expected, atol=1)
            meta = pair.structured_content
            decision = dict(**node, port="result", choice="accept_current",
                            **{k: meta[k] for k in ("frame_id", "best", "current")})
            wrong = meta["current"].replace("result:", "rejection_map:")
            cache = runtime.storage.node_results.declared_preview.cache
            before = dict(cache.best)
            for fields in [dict(port="rejection_map"), dict(best=versions[1]), dict(current=wrong),
                           dict(best=versions[1], current=wrong), dict(current="result:" + "0"*32)]:
                failed = await call("node_decide", **{**decision, **fields})
                code = "SOURCE_CHANGED" if fields.get("current") == "result:" + "0"*32 else "PREVIEW_STALE"
                assert failed.is_error and code in failed.content[0].text
                assert cache.best == before
            assert not (await call("node_decide", **decision)).is_error
            other = await call("node_compare", **node, port="rejection_map", stretch="none")
            assert other.structured_content["best"] == versions[1]
            assert other.structured_content["current"] == wrong
            for png, expected in zip(images(other, 2), (0, 51), strict=True):
                np.testing.assert_allclose(png, expected, atol=1)
            assert writes == [{"sigma_high": 2.}]

    asyncio.run(run())


def test_gaussian_restore_only_strength(tmp_path):
    path = tmp_path / "random.fit"
    data = np.random.default_rng(34).uniform(0, 1, (96, 128)).astype("f4")
    fits.writeto(path, data)
    params = dict(sigma=1.5, strength=0.3)
    graph = {"1": dict(type="AstroPhotoFileSource", inputs=dict(source=str(path))),
             "12": dict(type="TestGaussianDenoise", inputs=dict(image=dict(node="1", port="file_path"), **params))}

    async def run():
        async with live(tmp_path, graph, params, ["result"]) as (call, tab, writes, runtime):
            target = dict(canvas_id=tab, node_id=12, port="result")
            blank = await call("node_compare", **target)
            assert not images(blank, 0) and blank.structured_content["state"] == "baseline_required"
            first = await call("node_preview", **target, stretch="none")
            winner, = images(first, 1)
            for strength, choice in [(0.45, "accept_current"), (0.55, "keep_best"), (0.50, "undecided")]:
                reply = await call("node_update", canvas_id=tab, node_id=12, parameters={"strength": strength},
                                   command_id=str(uuid4()))
                assert reply.data["parameters"] == {"strength": strength}
                pair = await call("node_compare", **target, stretch="none")
                old, current = images(pair, 2)
                np.testing.assert_array_equal(old, winner)
                assert not np.array_equal(current, old)
                args = {key: pair.structured_content[key] for key in ("frame_id", "best", "current")}
                if choice == "accept_current":
                    winner = current
                decision = await call("node_decide", **target, **args, choice=choice)
                assert decision.data["parameters"] == {"sigma": 1.5, "strength": 0.45}
            finish = await call("node_decide", **target, **args, choice="keep_best", finish=True,
                                tuned_parameters=["strength"], command_id=str(uuid4()))
            assert finish.data["finished"] and finish.data["current"] == finish.data["best"]
            assert writes == [{"strength": v} for v in (0.45, 0.55, 0.5, 0.45)]
            draft = (await call("workflow_get", canvas_id=tab)).data["workflow"]
            assert draft["nodes"][0] == dict(id=12, widgets_values_named=dict(sigma=1.5, strength=0.45), pos=[42, 17])
            check = await call("node_preview", **target, stretch="none")
            np.testing.assert_array_equal(images(check, 1)[0], winner)
            cache = runtime.storage.node_results.declared_preview.cache
            version, = cache.best.values()
            assert version in cache.current.values()
            assert fits.getdata(version.paths["result"]).shape == (48, 64)

    asyncio.run(run())
