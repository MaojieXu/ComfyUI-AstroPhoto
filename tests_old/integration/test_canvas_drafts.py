"""T01-T06: real MCP, HostServices and broker, with a stateful WebSocket page."""

import asyncio
from copy import deepcopy
from uuid import uuid4

from tests.integration.test_canvas_direct import _agent, _host, _page


def test_draft_read_replace_patch_named_write_and_replay(tmp_path):
    runtime = _host(tmp_path)
    a, b = str(uuid4()), str(uuid4())
    docs = {tab: dict(version=0.4, nodes=[], links=[]) for tab in (a, b)}
    edits = []
    tabs = [dict(canvas_id=tab, active=tab == a, name="same.json", modified=True) for tab in docs]

    async def respond(ws):
        async for frame in ws:
            msg = frame.json()
            action = msg["action"]
            receipt = dict(state="completed", command_id=msg["command_id"], revision=str(uuid4()))
            if action == "draft_list":
                await ws.send_json(dict(receipt, canvases=tabs))
                continue
            tab = msg["canvas_id"]
            receipt.update(canvas_id=tab)
            if tab != a:
                await ws.send_json(dict(receipt, state="rejected", error="CANVAS_TARGET_CHANGED"))
                continue
            if action == "draft_get":
                receipt.update(workflow=docs[tab])
            elif action == "draft_inspect":
                receipt.update(nodes=[dict(id=row["id"], type=row["type"]) for row in docs[a]["nodes"]], edges=[])
            else:
                edits.append(action)
                receipt.update(render="local")
                if action == "draft_replace":
                    docs[a] = msg["workflow"]
                    receipt.update(render="load")
                elif action == "draft_patch":
                    op, = msg["patch"]
                    assert (op["op"], op["path"]) == ("replace", "/nodes/1/pos/0")
                    docs[a]["nodes"][1]["pos"][0] = op["value"]
                else:
                    assert action == "draft_update" and msg["node_id"] == 12
                    docs[a]["nodes"][1]["widgets_values"][0] = msg["parameters"]["selection"]
                    receipt.update(node_id=12, parameters=msg["parameters"])
            await ws.send_json(receipt)

    async def exercise(call):
        assert (await call("workflow_canvases")).data["canvases"] == tabs
        assert (await call("workflow_get", canvas_id=a)).data["workflow"] == docs[a]
        doc = dict(version=0.4, links=[], nodes=[
            dict(id=j, type="AstroPhotoExtractFile", pos=[30, 20], widgets_values=[value])
            for j, value in [(27, "a.fit"), (12, "b.fit")]])
        expected = deepcopy(doc)
        replace = dict(canvas_id=a, command_id=str(uuid4()), workflow=doc)
        assert (await call("workflow_replace", **replace)).data["render"] == "load"
        patch = [dict(op="replace", path="/nodes/1/pos/0", value=500)]
        result = await call("workflow_patch", canvas_id=a, command_id=str(uuid4()), patch=patch)
        assert result.data["render"] == "local"
        expected["nodes"][1]["pos"][0] = 500
        update = dict(canvas_id=a, node_id=12, command_id=str(uuid4()), parameters={"selection": "c.fit"})
        first = await call("node_update", **update)
        assert first.data["parameters"] == {"selection": "c.fit"}
        assert (await call("node_update", **update)).data == first.data
        expected["nodes"][1]["widgets_values"][0] = "c.fit"
        assert (await call("workflow_get", canvas_id=a)).data["workflow"] == expected
        summary = (await call("workflow_inspect", canvas_id=a)).data
        assert "workflow" not in summary and [row["id"] for row in summary["nodes"]] == [27, 12]
        for tool, args in [("workflow_replace", dict(workflow=doc)), ("workflow_patch", dict(patch=patch)),
                           ("node_update", dict(node_id=12, parameters={"selection": "d.fit"}))]:
            denied = await call(tool, canvas_id=b, command_id=str(uuid4()), **args)
            assert "CANVAS_TARGET_CHANGED" in str(denied.content)
        assert edits == ["draft_replace", "draft_patch", "draft_update"]
        assert docs[b]["nodes"] == [] and docs[a] == expected
        assert runtime.storage is None

    async def run():
        async with _agent(runtime) as call, _page(runtime) as (_, ws, _):
            relay = asyncio.create_task(respond(ws))
            try:
                await asyncio.wait_for(exercise(call), 20)
            finally:
                relay.cancel()
                try:
                    await relay
                except asyncio.CancelledError:
                    pass

    asyncio.run(run())
