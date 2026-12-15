"""Exercise selection and draft restoration through FastMCP and a real WebSocket."""

import asyncio
import base64
from io import BytesIO
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.host.bootstrap import initialize_storage_runtime
from astrophoto.nodes.registry import NODE_DEFINITIONS
from astrophoto_software.test.bundle import TestBundle as Bundle
from tests.integration.test_canvas_direct import _agent, _host, _page


def decode(reply, expected):
    assert not reply.is_error, reply.content[0].text
    blocks = [item for item in reply.content if item.type == "image"]
    meta = reply.structured_content
    assert len(blocks) == len(expected) == len(meta["images"])
    for block, value, row in zip(blocks, expected, meta["images"], strict=True):
        assert block.mime_type == "image/png" and "data" not in row
        with Image.open(BytesIO(base64.b64decode(block.data, validate=True))) as png:
            assert png.size == (6, 4)
            np.testing.assert_allclose(np.asarray(png), value, atol=1)
    if len(expected) == 2:
        assert "图 1 = best" in reply.content[0].text and "图 2 = current" in reply.content[0].text
        assert [row["side"] for row in meta["images"]] == ["best", "current"]
        assert [row["version"] for row in meta["images"]] == [meta["best"], meta["current"]]
    return meta


@pytest.mark.parametrize("outcome", ["confirmed", "lost", "switched"])
def test_visual_loop_restores_only_requested_fields(tmp_path, outcome):
    source = tmp_path / "light.fit"
    fits.writeto(source, np.full((8, 12), .1, dtype="float32"))
    runtime = _host(tmp_path / "data")
    runtime.previews = {entry.node_id: entry for entry in (*NODE_DEFINITIONS, *Bundle.registrations)}
    initialize_storage_runtime(runtime)
    tab = str(uuid4())
    revision = str(uuid4())
    runtime.storage.node_results.sync_page("page", 1, {tab: ["1", "12", "15"]})
    params = {"factor": 2.0}
    writes = []

    async def respond(page):
        sequence = 0
        async for message in page:
            command = message.json()
            action = command["action"]
            reply = dict(command_id=command["command_id"], state="completed", canvas_id=tab, revision=revision)
            if action == "draft_list":
                reply.update(canvases=[dict(canvas_id=tab, name="A", modified=True, active=True)])
            elif action == "draft_node":
                reply.update(node_id=12, parameters=params, editable_parameters=["factor"],
                             preview_ports=[dict(direction="output", port="result")])
            elif action == "draft_update":
                writes.append(command["parameters"])
                params.update(command["parameters"])
                reply.update(node_id=12, render="local", parameters=command["parameters"])
                if outcome == "lost" and len(writes) == 4:
                    reply.update(state="unconfirmed")
            else:
                assert action == "draft_preview"
                if len(writes) == 4 and outcome == "switched":
                    await page.send_json(dict(command_id=command["command_id"], state="rejected",
                                              error="CANVAS_TARGET_CHANGED"))
                    continue
                sequence += 1
                reply.update(node_id=command["node_id"], sequence=sequence, binning=2, graph={
                    "1": dict(type="AstroPhotoFileSource", inputs=dict(source=str(source))),
                    "12": dict(type="TestMultiplyPixels", inputs=dict(image=dict(node="1", port="file_path"), **params)),
                    "15": dict(type="TestResult", inputs=dict(image=dict(node="12", port="result"))),
                })
            await page.send_json(reply)

    async def exercise(call):
        node = dict(canvas_id=tab, node_id=12)
        target = dict(**node, port="result")
        info = await call("node_inspect", **node)
        assert info.data["preview_ports"][0]["count"] == 1
        assert not runtime.storage.node_results.declared_preview.cache.current
        first = decode(await call("node_preview", **target, stretch="none"), [51])
        frame = first["frame_id"]
        assert first["best"] == first["current"] and first["current"].startswith("result:")
        assert decode(await call("node_compare", **target), [])["state"] == "same_version"
        old = {}
        for factor, choice, values in [(3., "accept_current", [51, 77]), (4., "keep_best", [77, 102]),
                                        (3.5, "undecided", [77, 89])]:
            update = await call("node_update", **node, command_id=str(uuid4()), parameters={"factor": factor})
            assert update.data["parameters"] == params
            pair = decode(await call("node_compare", **target, frame_id=frame, stretch="none"), values)
            assert pair["images"][1]["parameters"] == params
            args = dict(**target, frame_id=frame, best=pair["best"], current=pair["current"])
            wrong = await call("node_decide", **{**args, "port": "rejection_map"}, choice="accept_current")
            assert wrong.is_error and "PREVIEW_STALE" in wrong.content[0].text
            if factor == 4:
                assert (await call("node_decide", **old, choice="accept_current")).is_error
                forwarded = decode(await call("node_preview", canvas_id=tab, node_id=15, port="image",
                                              direction="input", stretch="none"), [102])
                assert not forwarded["comparable"]
                assert (await call("node_decide", **args, choice="cancel")).data["finished"] is False
            decision = await call("node_decide", **args, choice=choice)
            assert not decision.is_error, decision.content
            assert decision.data["parameters"] == {"factor": 3}
            old = args
        end = dict(choice="keep_best", finish=True, tuned_parameters=["factor"], command_id=str(uuid4()))
        conflict = await call("node_decide", **args, **{**end, "command_id": update.data["command_id"]})
        assert conflict.data["write"] == conflict.data["state"] == "rejected"
        assert conflict.data["error"] == "COMMAND_ID_CONFLICT" and len(writes) == 3
        restored = await call("node_decide", **args, **end)
        assert not restored.is_error, restored.content
        assert restored.data["finished"] == (outcome == "confirmed")
        if outcome == "switched":
            assert restored.data["state"] == restored.data["write"] == "completed"
            assert restored.data["error"] == "CANVAS_TARGET_CHANGED"
            assert restored.data["stage"] == "verify_restore" and len(writes) == 4
            return
        if outcome == "lost":
            receipt = await call("canvas_command_status", command_id=end["command_id"])
            assert receipt.data["state"] == "unconfirmed"
            actual = decode(await call("node_preview", **target, stretch="none"), [77])
            assert actual["best"] == actual["current"]
            args.update(current=actual["current"])
            restored = await call("node_decide", **args, **end)
            assert restored.data["write"] == "skipped"
        assert restored.data["finished"] and restored.data["current"] == restored.data["best"]
        assert params == {"factor": 3} and len(writes) == 4
        assert (await call("node_inspect", **node)).data["parameters"] == params

    async def run():
        async with _agent(runtime) as call, _page(runtime) as (_, page, _):
            relay = asyncio.create_task(respond(page))
            try:
                await asyncio.wait_for(exercise(call), 20)
            finally:
                relay.cancel()
                try:
                    await relay
                except asyncio.CancelledError:
                    pass

    try:
        asyncio.run(run())
    finally:
        runtime.storage.close()


@pytest.mark.parametrize("error,code", [(FileNotFoundError, "SOURCE_NOT_FOUND"), (PermissionError, "SOURCE_UNREADABLE")])
def test_inspect_keeps_parameters_when_folder_scan_fails(tmp_path, monkeypatch, error, code):
    from pathlib import Path
    from astrophoto.host.services.canvas import CanvasCalls
    from astrophoto.mcp.api.canvas import inspect_node

    folder = tmp_path / "lights"
    folder.mkdir()
    runtime = _host(tmp_path / "data")
    initialize_storage_runtime(runtime)
    runtime.previews = {entry.node_id: entry for entry in (*NODE_DEFINITIONS, *Bundle.registrations)}
    tab, revision = str(uuid4()), str(uuid4())
    runtime.storage.node_results.sync_page("page", 1, {tab: ["1", "2"]})
    canvas = CanvasCalls(runtime)
    params = {"factor": 2.0}
    ports = [dict(direction="output", port="result")]

    async def online(canvas_id, action, command_id=None, **fields):
        reply = dict(state="completed", session_id=str(uuid4()), command_id=command_id, revision=revision)
        if action == "draft_node":
            return dict(reply, parameters=params, preview_ports=ports)
        assert action == "draft_preview"
        return dict(reply, sequence=1, binning=2, graph={
            "1": dict(type="AstroPhotoFolderSource", inputs=dict(source=str(folder))),
            "2": dict(type="TestMultiplyPixelsBatch", inputs=dict(image=dict(node="1", port="folder_path"), **params)),
        })

    original = Path.iterdir

    def fail(path):
        if path == folder:
            raise error(2, "injected folder error")
        return original(path)

    monkeypatch.setattr(canvas, "online", online)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(Path, "iterdir", fail)
            info = asyncio.run(inspect_node(canvas, tab, 2))
        assert info["parameters"] == params
        assert info["preview_ports"] == [{**ports[0], "count_error": code}]
    finally:
        runtime.lifecycle.close()
