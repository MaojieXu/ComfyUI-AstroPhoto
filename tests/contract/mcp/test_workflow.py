import asyncio
from concurrent.futures import ThreadPoolExecutor
from queue import Queue

import pytest
from fastmcp import Client
from pydantic import ValidationError
from tests.integration.services.media.helpers import create_asset_file, create_two_frame_sequence
from tests.support.equipment import LOCAL, RUNTIME, application, request
from tests.support.http import client_for
from tests.support.mcp import category_definitions

from astrophoto.api.registry import build_routes
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server
from astrophoto.schemas.workflow import Batch, Change, Close, Connect, Node, Page, Reply, Update
from astrophoto.services.workflow import WorkflowBridge


def test_live_contract(tmp_path):
    async def exercise():
        async with application(tmp_path) as app:
            loop = asyncio.get_running_loop()
            messages = asyncio.Queue()
            app.workflow = WorkflowBridge(
                lambda event, data, sid: loop.call_soon_threadsafe(messages.put_nowait, (event, data, sid)),
                lambda sid: sid == "page",
            )
            routes = build_routes(app, groups=[])
            headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, "Sec-Fetch-Site": "same-origin"}
            async with client_for(*routes, runtime=app.runtime) as http, Client(create_server(build_catalog(app))) as client:
                listed = {x["name"]: x for x in await category_definitions(client, "workflow")}
                assert len(listed) == 21
                args = {"name": "list_canvas", "arguments": {}}
                offline = await client.call_tool("call_tool", args)
                assert offline.structured_content["error"] == "FRONTEND_OFFLINE"
                await request(http, headers, "POST", "/workflow/register", 204, json={"client_id": "page"})
                task = asyncio.create_task(client.call_tool("call_tool", args))
                event, data, sid = await asyncio.wait_for(messages.get(), 3)
                assert (event, data["operation"], sid) == ("astrophoto.workflow", "list_canvas", "page")
                result = {"ok": True, "data": {"workflows": [{"canvas_id": 7, "saved": False}]}}
                receipt = {"request_id": data["request_id"], "client_id": sid, "result": result}
                await request(http, headers, "POST", "/workflow/reply", 204, json=receipt)
                workflows = (await task).structured_content["data"]["workflows"]
                canvas = workflows[0]["canvas_id"]
                assert type(canvas) is int and canvas > 0
                assert workflows == [{"canvas_id": canvas, "saved": False}]
                task = asyncio.create_task(client.call_tool("call_tool", {"name": "get_workflow", "arguments": {"canvas_id": canvas}}))
                _, msg, _ = await asyncio.wait_for(messages.get(), 3)
                assert msg["arguments"] == {"canvas_id": 7}
                receipt["request_id"] = msg["request_id"]
                receipt["result"] = {"ok": True, "data": {"canvas_id": 7, "workflow": {"id": "native"}}}
                await request(http, headers, "POST", "/workflow/reply", 204, json=receipt)
                assert (await task).structured_content["data"] == {"canvas_id": canvas, "workflow": {"id": "native"}}

    asyncio.run(exercise())


def test_add_asset_node_resolves_selection_before_dispatch(tmp_path):
    async def exercise():
        async with application(tmp_path) as app:
            with app.storage.acquire() as binding:
                media = binding.services.media
                asset_id, first, second, version, _ = create_two_frame_sequence(media.database, media)
                image_id, image_file, _ = create_asset_file(media.database, media.files, name="Single")
                instance_id = binding.instance_id
            sent = []

            def send(_event, msg, sid):
                sent.append((sid, msg["operation"], msg["arguments"]))
                data = {"workflows": [{"canvas_id": 7}]} if msg["operation"] == "list_canvas" else {"node_id": 0}
                bridge.reply(
                    Reply.model_validate({"client_id": sid, "request_id": msg["request_id"], "result": {"ok": True, "data": data}})
                )

            bridge = app.workflow = WorkflowBridge(send, lambda sid: True)
            bridge.register("page")
            async with Client(create_server(build_catalog(app))) as client:

                async def call(name, **args):
                    reply = await client.call_tool("call_tool", {"name": name, "arguments": args}, raise_on_error=False)
                    return reply.structured_content

                listed = {item["name"]: item for item in await category_definitions(client, "workflow")}
                operation = listed["add_asset_node"]
                assert operation["annotations"]["readOnlyHint"] is False
                assert set(operation["inputSchema"]["required"]) == {"canvas_id", "asset_id"}
                canvas_id = (await call("list_canvas"))["data"]["workflows"][0]["canvas_id"]
                files = (await call("asset_files", asset_id=asset_id, expected_version=version))["items"]
                for item, file_id in zip(files, (first, second), strict=True):
                    assert item["file_id"] == file_id
                    reply = await call("add_asset_node", canvas_id=canvas_id, asset_id=asset_id, file_id=file_id, position=[4, 5])
                    assert reply["data"] == {
                        "node_id": 0,
                        "node_type": "AstroPhotoFileSource",
                        "title": item["name"],
                        "asset_id": asset_id,
                        "file_id": file_id,
                    }
                    page, name, args = sent[-1]
                    assert (page, name, args["canvas_id"], args["position"]) == ("page", "add_node", 7, [4, 5])
                    assert args["parameters"] == {"source": f"asset:{instance_id}:{asset_id}:{file_id}"}
                image = await call("add_asset_node", canvas_id=canvas_id, asset_id=image_id)
                assert image["data"] == {"node_id": 0, "node_type": "AstroPhotoFileSource", "title": "Single", "asset_id": image_id}
                assert sent[-1][2]["parameters"] == {"source": f"asset:{instance_id}:{image_id}"}

                sent.clear()
                rejected = await call("add_asset_node", canvas_id=canvas_id, asset_id=asset_id, file_id=image_file)
                assert rejected["error"]["code"] == "RESOURCE_NOT_FOUND"
                assert (await call("add_asset_node", canvas_id=canvas_id + 1, asset_id=asset_id))["error"] == "CANVAS_NOT_FOUND"
                assert not sent

    asyncio.run(exercise())


def test_route_only_to_one_online_page_and_match_reply():
    sent = Queue()
    online = {"a", "b"}
    bridge = WorkflowBridge(lambda event, msg, sid: sent.put((msg, sid)), online.__contains__)
    for sid in sorted(online):
        bridge.register(sid)
    selection = bridge.call("list_canvas", Page())
    assert selection.error == "SELECT_CLIENT"
    first, second = selection.data["clients"]
    assert 0 < first < second
    assert sent.empty()
    with ThreadPoolExecutor() as worker:
        pending = worker.submit(bridge.call, "list_canvas", Page(client_id=first))
        msg, sid = sent.get(timeout=2)
        assert sid == "a" and msg["arguments"] == {}
        bridge.reply(Reply.model_validate({"client_id": "b", "request_id": msg["request_id"], "result": {"ok": True}}))
        assert not pending.done()
        bridge.close()
        assert pending.result(timeout=1).error == "RESULT_UNCONFIRMED"


def test_restart_rejects_old_page_and_canvas_before_dispatch(monkeypatch):
    starts = iter((100, 200))
    monkeypatch.setattr("astrophoto.services.workflow.randbits", lambda bits: next(starts))
    sent = []

    def start(native):
        def send(event, message, sid):
            sent.append(message["operation"])
            result = {"ok": True, "data": {"workflows": [{"canvas_id": native}]}}
            bridge.reply(Reply.model_validate({"client_id": sid, "request_id": message["request_id"], "result": result}))

        bridge = WorkflowBridge(send, lambda sid: True)
        bridge.register("page")
        canvas = bridge.call("list_canvas", Page()).data["workflows"][0]["canvas_id"]
        return bridge, canvas

    old, old_canvas = start(7)
    old.register("second")
    old_page = old.call("list_canvas", Page()).data["clients"][0]
    old.close()

    current, canvas = start(8)
    sent.clear()
    assert current.call("list_canvas", Page(client_id=old_page)).error == "SELECT_CLIENT"
    assert current.call("close_workflow", Close(canvas_id=old_canvas, discard_changes=True)).error == "CANVAS_NOT_FOUND"
    assert not sent
    assert current.call("list_canvas", Page()).data["workflows"] == [{"canvas_id": canvas}]


def test_timeout_never_replays(monkeypatch):
    monkeypatch.setattr("astrophoto.services.workflow.WORKFLOW_TIMEOUT_SECONDS", 0)
    sent = []
    bridge = WorkflowBridge(lambda event, msg, sid: sent.append(msg), lambda sid: True)
    bridge.register("a")
    assert bridge.call("create_workflow", Page()).error == "RESULT_UNCONFIRMED"
    assert len(sent) == 1


def test_native_zero_is_valid_for_graph_nodes_but_not_canvas_ids():
    args = {"canvas_id": 1, "node_id": 0}
    assert Node.model_validate(args).node_id == 0
    assert Change.model_validate(args).node_id == 0
    assert Connect(canvas_id=1, source_node_id=0, target_node_id=2, source_slot=0, target_slot=0).source_node_id == 0
    operations = [
        {"op": "update_node", "node_id": 0},
        {"op": "connect", "from": [0, 0], "to": ["second", 0]},
        {"op": "delete_node", "node_id": 0},
    ]
    batch = Batch.model_validate({"canvas_id": 1, "operations": operations})
    assert batch.model_dump(mode="json", by_alias=True, exclude_unset=True)["operations"] == operations
    graph = {"version": 0.4, "nodes": [{"id": 0, "type": "Demo", "pos": [1, 2]}], "links": []}
    assert Update.model_validate({"canvas_id": 1, "workflow": graph}).model_dump(exclude_unset=True)["workflow"] == graph
    with pytest.raises(ValidationError):
        Node(canvas_id=0, node_id=0)
    for bad in (-1, 2**53, True):
        with pytest.raises(ValidationError):
            Node.model_validate({"canvas_id": 1, "node_id": bad})
        with pytest.raises(ValidationError):
            Update.model_validate({"canvas_id": 1, "workflow": {**graph, "nodes": [{"id": bad, "type": "Demo"}]}})


def test_json_roundtrip_preserves_extensions_and_batch_alias():
    graph = {"version": 0.4, "nodes": [], "links": [], "extra": {"custom": [True, None]}}
    update = Update.model_validate({"canvas_id": 7, "workflow": graph})
    assert update.model_dump(exclude_unset=True)["workflow"] == graph
    operations = [{"op": "connect", "from": ["first", 0], "to": [2, 1]}]
    batch = Batch.model_validate({"canvas_id": 7, "operations": operations})
    assert batch.model_dump(mode="json", by_alias=True)["operations"] == operations
    with pytest.raises(ValidationError):
        Update.model_validate({"canvas_id": 7, "workflow": graph, "name": "second"})
    with pytest.raises(ValidationError):
        Update.model_validate({"canvas_id": 7, "name": "../other"})
