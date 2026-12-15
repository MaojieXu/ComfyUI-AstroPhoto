"""Exercise bound MCP tools against the same live WebSocket and tickets as the public routes."""

import asyncio
import base64
from contextlib import asynccontextmanager
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from astropy.io import fits
from fastmcp import Client
from PIL import Image

from astrophoto.core.config import AppConfig
from astrophoto.core.errors import StorageError
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.host.services import HostServices
from astrophoto.mcp.runtime.connections import ConnectionRegistry
from astrophoto.mcp.server import create_server
from astrophoto.workflow.canvas.routes import canvas_routes

BASE = "/astrophoto/v1/canvas"
AGENT = {"X-AstroPhoto-Agent": "1"}
URL = "http://127.0.0.1:8188"


def _host(root):
    runtime = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", root))
    runtime.trusted_local = True
    runtime.routes_registered = True
    return runtime


@asynccontextmanager
async def _agent(runtime, registry=None):

    services = HostServices(runtime, URL)
    server = create_server(URL, connections=registry,
                           services=services)
    async with Client(server) as agent:
        async def invoke(name, **args):
            return await agent.call_tool("call_tool", {"name": name, "arguments": args}, raise_on_error=False)

        yield invoke


@asynccontextmanager
async def _page(runtime):
    app = web.Application()
    for spec in canvas_routes(runtime):
        app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)
    async with TestClient(TestServer(app)) as http:
        origin = {"Origin": str(http.make_url("/").origin())}
        async with http.ws_connect(BASE + "/socket?scoped_nodes=4", headers=origin) as page:
            session = (await page.receive_json())["session_id"]
            yield http, page, session


async def _reply(page, operation, action, **fields):
    pending = asyncio.ensure_future(operation)
    try:
        message = await page.receive_json(timeout=3)
        assert message["action"] == action
        await page.send_json({"command_id": message["command_id"], "state": "completed", **fields})
        return await pending
    finally:
        if not pending.done():
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)


def test_canvas_tools_use_live_page_without_open_library_http_or_queue(tmp_path):
    """A page owns the selected graph and edits only produce a single update command."""
    runtime = _host(tmp_path)
    registry = ConnectionRegistry()

    async def run():
        async with _agent(runtime, registry) as call, _page(runtime) as (http, page, session):
            target = str(uuid4())
            revision = str(uuid4())
            scope = {"session_id": session, "target_id": target}
            summary = await _reply(page, call("canvas_list_sessions"), "inspect", target_id=target)
            assert summary.data["sessions"][0]["session_id"] == session
            graph = await _reply(page, call("canvas_get", **scope), "inspect", target_id=target, revision=revision)
            assert graph.data["revision"] == revision
            found = await _reply(page, call("canvas_find_nodes", **scope, node_id=1), "find", nodes=[{"id": 1}])
            assert found.data["nodes"] == [{"id": 1}]
            item = {"node_type": "Example", "title": "Example", "category": "Common",
                    "source": "custom_nodes.AstroPhoto", "addable": True}
            search = await _reply(page, call("node_search", query="Ex"), "node_search",
                                  items=[item], count=1, next_cursor=None)
            assert search.data["items"] == [item]
            description = await _reply(page, call("node_describe", node_type="Example"),
                                       "node_describe", **item)
            assert description.data["node_type"] == "Example"

            command = str(uuid4())
            update = dict(canvas_id=target, command_id=command, node_id=1, parameters={"linked": True})
            listing = [dict(canvas_id=target, name="A", active=True, modified=True)]
            pending = asyncio.create_task(call("node_update", **update))
            location = await page.receive_json(timeout=3)
            assert location["action"] == "draft_list"
            await page.send_json(dict(command_id=location["command_id"], state="completed", canvases=listing))
            applied = await _reply(page, pending, "draft_update", canvas_id=target, node_id=1,
                                   revision=str(uuid4()), render="local", parameters=update["parameters"])
            assert applied.data["command_id"] == command
            assert registry.canvas_changes() == [scope]
            assert (await call("canvas_command_status", command_id=command)).data == applied.data
            stored = await http.get(BASE + "/commands/" + command, headers=AGENT)
            assert stored.status == 200 and await stored.json() == applied.data
            assert (await _reply(page, call("node_update", **update), "draft_list", canvases=listing)).data == applied.data

            graphs = await _reply(page, call("canvas_list_subgraphs", **scope), "canvas_list_subgraphs",
                                  graphs=[{"graph_id": "root"}])
            assert graphs.data["graphs"] == [{"graph_id": "root"}]
            request, new_target = str(uuid4()), str(uuid4())
            opened = await _reply(page, call("canvas_open_subgraph", **scope, graph_id="root", request_id=request),
                                  "canvas_open_subgraph", target_id=new_target, revision=str(uuid4()))
            assert opened.data["target_id"] == new_target and opened.data["command_id"] == request
            actions = [ticket.payload["action"] for ticket in runtime.canvas.commands.values()]
            assert actions == ["inspect", "inspect", "find", "node_search", "node_describe", "draft_list", "draft_update", "draft_list",
                               "canvas_list_subgraphs", "canvas_open_subgraph"]
            assert runtime.storage is None

    asyncio.run(run())


def test_http_ticket_shared_with_mcp_and_isolated_on_restart(tmp_path):
    """Repeated registration preserves all three owners and a fresh runtime shares none."""
    runtime = _host(tmp_path)
    command = str(uuid4())

    async def run():
        async with _page(runtime) as (http, page, session), _agent(runtime) as call:
            envelope = {"session_id": session, "command_id": command, "payload": {"action": "inspect"}}
            post = http.post(BASE + "/commands", json=envelope, headers=AGENT)
            response = await _reply(page, post, "inspect", nodes=[1])
            assert response.status == 200
            owners = runtime.canvas, runtime.node_tuning, runtime.workflow_execution
            runtime.workflow_execution.cancelled_pending[command] = None
            canvas_routes(runtime)
            assert runtime.canvas is owners[0] and runtime.node_tuning is owners[1]
            assert runtime.workflow_execution is owners[2]
            assert command in runtime.workflow_execution.cancelled_pending
            assert (await call("canvas_command_status", command_id=command)).data == await response.json()
            other = _host(tmp_path)
            canvas_routes(other)
            assert other.canvas is not owners[0] and other.node_tuning is not owners[1]
            assert other.workflow_execution is not owners[2] and not other.workflow_execution.cancelled_pending
            async with _agent(other) as restart:
                unknown = await restart("canvas_command_status", command_id=command)
                assert unknown.is_error and "CANVAS_COMMAND_UNKNOWN" in unknown.content[0].text
                assert (await restart("canvas_list_sessions")).data["sessions"] == []

    asyncio.run(run())


def test_http_node_comparison_reuses_input_and_returns_real_png(tmp_path):
    """Compare a synthetic FITS through HTTP using a real browser socket substitute."""
    runtime = _host(tmp_path / "library")
    source = tmp_path / "input.fit"
    fits.writeto(source, np.arange(512, dtype=np.float32).reshape(16, 32) / 512)
    initialize_storage_runtime(runtime)
    job = SimpleNamespace(id=str(uuid4()), state="ready", result={"aligned": False})
    current = BytesIO()
    Image.new("L", (32, 16), 123).save(current, format="PNG")

    def render(job_id, view):
        assert job_id == job.id and view == "full"
        return {"width": 32, "height": 16}, current.getvalue()

    previews = SimpleNamespace(current_job=lambda *_: job, current_view=render)
    runtime.processing_bundle = SimpleNamespace(previews=previews)

    async def run():
        async with _page(runtime) as (http, page, session):
            node = dict(session_id=session, target_id=str(uuid4()), node_id=4)
            fields = dict(node_id=4, target_id=node["target_id"], private_source=str(source),
                          private_result_scope=str(uuid4()), preview_capability=True, parameters={"linked": True})
            post = http.post(BASE + "/commands", headers=AGENT, json=dict(session_id=session,
                command_id=str(uuid4()), payload=dict(action="node_inspect", target_id=node["target_id"], node_id=4)))
            inspected = await (await _reply(page, post, "node_inspect", **fields)).json()
            assert inspected["current_result"]["result_id"] == job.id
            assert "private_source" not in inspected
            selection = {**node, "input_ref": inspected["input_ref"]}
            post = http.post(BASE + "/node/compare", headers=AGENT, json=selection)
            response = await _reply(page, post, "node_inspect", **fields)
            assert response.status == 200
            reference = await response.json()
            assert reference["result_id"] == job.id
            assert [item["side"] for item in reference["images"]] == ["input", "current"]
            for image in reference["images"]:
                with Image.open(BytesIO(base64.b64decode(image["data"]))) as png:
                    assert png.size == (32, 16)
                    png.verify()
            post = http.post(BASE + "/node/compare", headers=AGENT, json=dict(**selection, view="tl"))
            partial = await (await _reply(page, post, "node_inspect", **fields)).json()
            assert partial["error"]["code"] == "PREVIEW_UNALIGNED_USE_FULL"

    try:
        asyncio.run(run())
    finally:
        runtime.storage.close()


def test_offline_and_invalid_commands_do_not_fall_back_or_allocate_tickets(tmp_path):
    """Offline and invalid requests preserve failure identities without a loopback retry."""
    runtime = _host(tmp_path)
    runtime.workflow_root = tmp_path
    canvas_routes(runtime)

    async def run():
        session, target, command = (str(uuid4()) for _ in range(3))
        scope = {"session_id": session, "target_id": target}
        async with _agent(runtime) as call:
            for name, args in [
                ("canvas_get", {}), ("canvas_find_nodes", scope),
                ("node_search", {"query": ""}),
                ("node_describe", {"node_type": "Example"}),
                ("node_update", dict(canvas_id=target, command_id=command, node_id=1, parameters={"a": 1})),
                ("canvas_list_subgraphs", scope),
                ("canvas_open_subgraph", dict(**scope, graph_id="root", request_id=command)),
                ("node_inspect", dict(canvas_id=target, node_id=1)),
                ("node_preview", dict(canvas_id=target, node_id=1, port="result")),
            ]:
                failure = await call(name, **args)
                assert failure.is_error and "CANVAS_UNAVAILABLE" in failure.content[0].text, name
            assert (await call("canvas_list_sessions")).data["sessions"] == []
            failure = await call("node_compare", **scope, node_id=1, input_ref=str(uuid4()))
            assert failure.is_error and "INPUT_REFERENCE_EXPIRED" not in failure.content[0].text
            failure = await call("canvas_command_status", command_id=command)
            assert failure.is_error and "CANVAS_COMMAND_UNKNOWN" in failure.content[0].text
        services = HostServices(runtime, URL)
        with pytest.raises(StorageError, match="STORAGE_UNAVAILABLE"):
            await services.canvas.output(str(uuid4()))
        with pytest.raises(StorageError, match="INVALID_REQUEST"):
            await services.canvas.output("not-an-id")
        with pytest.raises(StorageError, match="INVALID_WORKFLOW_PATH"):
            await services.canvas.dispatch(session, {"action": "workflow_get", "path": "../bad.json"}, command)
        assert not runtime.canvas.commands

    asyncio.run(run())


def test_workflow_selection_and_dispatch_share_the_live_page(tmp_path):
    """Implicit selection inspects the page before listing files."""
    runtime = _host(tmp_path)
    runtime.workflow_root = tmp_path

    async def run():
        async with _page(runtime) as (client, page, session), _agent(runtime) as call:
            task = asyncio.create_task(call("workflow_list"))
            for action in ("inspect", "workflow_list"):
                command = await page.receive_json(timeout=3)
                assert command["action"] == action
                await page.send_json({"command_id": command["command_id"], "state": "completed",
                                      "items": [], "next_cursor": None})
            assert (await task).data["items"] == []

    asyncio.run(run())

def test_draft_routing_skips_old_pages_and_blocks_cross_page_overwrite(tmp_path):
    runtime = _host(tmp_path)
    runtime.workflow_root = tmp_path
    canvas_id = str(uuid4())
    tabs = [{"canvas_id": canvas_id, "active": True, "name": "A", "modified": True}]

    async def run():
        async with _page(runtime) as (http, page, session), _agent(runtime) as call:
            origin = {"Origin": str(http.make_url("/").origin())}
            async with http.ws_connect(BASE + "/socket?scoped_nodes=2", headers=origin) as old:
                await old.receive_json()
                listing = await _reply(page, call("workflow_canvases"), "draft_list", canvases=tabs)
                assert listing.data == {"canvases": tabs, "warning_code": "CANVAS_REFRESH_REQUIRED", "skipped_pages": 1}
                result = await _reply(page, call("node_search", query=""), "node_search",
                                      items=[], count=0, next_cursor=None)
                assert result.data["count"] == 0
                command = str(uuid4())
                refused = await _reply(page, call("workflow_save_as", canvas_id=canvas_id, command_id=command,
                                                  path="other.json", overwrite=True), "draft_list", canvases=tabs)
                assert refused.is_error and "WORKFLOW_PAGE_AMBIGUOUS" in refused.content[0].text
                assert command not in runtime.canvas.commands
                await page.close()
                failure = await call("workflow_canvases")
                assert failure.is_error and "CANVAS_REFRESH_REQUIRED" in failure.content[0].text

    asyncio.run(run())


@pytest.mark.parametrize("overwrite", [True, False])
def test_saved_file_survives_lost_tab_revision(tmp_path, overwrite):
    runtime = _host(tmp_path)
    runtime.workflow_root = tmp_path
    canvas_id, command = str(uuid4()), str(uuid4())

    async def run():
        async with _page(runtime) as (_, page, session), _agent(runtime) as call:
            async with asyncio.TaskGroup() as group:
                task = group.create_task(call("workflow_save_as", canvas_id=canvas_id, command_id=command,
                                            path="demo.json", overwrite=overwrite))
                lookup = await page.receive_json(timeout=3)
                assert lookup["action"] == "draft_list"
                await page.send_json(dict(command_id=lookup["command_id"], state="completed", canvases=[
                    dict(canvas_id=canvas_id, active=True, name="demo", modified=True)]))
                write = await page.receive_json(timeout=3)
                assert write["action"] == "draft_save_as" and write["overwrite"] is overwrite
                await page.send_json(dict(command_id=command, state="partial", canvas_id=canvas_id,
                                          path="demo.json", file_revision="a" * 64, sync_state="failed",
                                          error="WORKFLOW_SYNC_FAILED"))
                result = (await task).data
                assert result["state"] == "partial" and result["file_revision"] == "a" * 64
                assert (await call("canvas_command_status", command_id=command)).data == result

    asyncio.run(run())
