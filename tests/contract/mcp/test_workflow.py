import asyncio
from concurrent.futures import ThreadPoolExecutor
from queue import Queue

import pytest
from fastmcp import Client
from pydantic import ValidationError
from tests.support.equipment import LOCAL, RUNTIME, application, request
from tests.support.http import client_for

from astrophoto.api.registry import build_routes
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server
from astrophoto.schemas.workflow import Batch, Change, Connect, Node, Page, Reply, Update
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
                tools = await client.call_tool("list_category_tools", {"category": "workflow"})
                listed = {x["name"]: x for x in tools.structured_content["tools"]}
                assert len(listed) == 20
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
                assert (await task).structured_content["data"] == result["data"]
                await request(http, headers, "POST", "/workflow/reply", 204, json=receipt)

    asyncio.run(exercise())


def test_route_only_to_one_online_page_and_match_reply():
    sent = Queue()
    online = {"a", "b"}
    bridge = WorkflowBridge(lambda event, msg, sid: sent.put((msg, sid)), online.__contains__)
    for sid in online:
        bridge.register(sid)
    assert bridge.call("list_canvas", Page()).error == "SELECT_CLIENT"
    assert sent.empty()
    with ThreadPoolExecutor() as worker:
        pending = worker.submit(bridge.call, "list_canvas", Page(client_id="a"))
        msg, sid = sent.get(timeout=2)
        assert sid == "a" and msg["arguments"] == {}
        bridge.reply(Reply.model_validate({"client_id": "b", "request_id": msg["request_id"], "result": {"ok": True}}))
        assert not pending.done()
        bridge.close()
        assert pending.result(timeout=1).error == "RESULT_UNCONFIRMED"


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
