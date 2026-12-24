import asyncio

from fastmcp import Client
from tests.support.application import LOCAL, RUNTIME, application
from tests.support.http import client_for, request
from tests.support.mcp import category_definitions
from tests.support.media import create_asset_file, create_two_frame_sequence

from astrophoto.api.registry import build_routes
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server
from astrophoto.schemas.workflow import Reply
from astrophoto.services.workflow import WorkflowClientRouterService


def test_live_contract(tmp_path):
    async def exercise():
        async with application(tmp_path) as app:
            loop = asyncio.get_running_loop()
            messages = asyncio.Queue()
            app.workflow = WorkflowClientRouterService(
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
        """Check which selection reaches the workflow bridge."""
        async with application(tmp_path) as app:
            with app.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.library_media_runtime
                asset_id, first, second, version, _ = create_two_frame_sequence(media.database_transaction_manager, media)
                image_id, image_file, _ = create_asset_file(media.database_transaction_manager, media.managed_media_paths, name="Single")
                instance_id = binding.library_instance_identifier
            sent = []

            def send(_event, msg, sid):
                sent.append((sid, msg["operation"], msg["arguments"]))
                data = {"workflows": [{"canvas_id": 7}]} if msg["operation"] == "list_canvas" else {"node_id": 0}
                bridge.receive_workflow_reply(
                    Reply.model_validate({"client_id": sid, "request_id": msg["request_id"], "result": {"ok": True, "data": data}})
                )

            bridge = app.workflow = WorkflowClientRouterService(send, lambda sid: True)
            bridge.register_workflow_client("page")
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
                    page, name, args = sent[-1]
                    node_type = args["type"]
                    assert isinstance(node_type, str) and node_type
                    assert reply["data"] == {
                        "node_id": 0,
                        "node_type": node_type,
                        "title": item["name"],
                        "asset_id": asset_id,
                        "file_id": file_id,
                    }
                    assert (page, name, args["canvas_id"], args["position"]) == ("page", "add_node", 7, [4, 5])
                    assert args["title"] == item["name"]
                    assert args["parameters"] == {"source": f"asset:{instance_id}:{asset_id}:{file_id}"}
                image = await call("add_asset_node", canvas_id=canvas_id, asset_id=image_id)
                page, name, args = sent[-1]
                image_type = args["type"]
                assert isinstance(image_type, str) and image_type
                assert image["data"] == {
                    "node_id": 0,
                    "node_type": image_type,
                    "title": "Single",
                    "asset_id": image_id,
                }
                assert (page, name, args["canvas_id"]) == ("page", "add_node", 7)
                assert args["title"] == "Single"
                assert args["parameters"] == {"source": f"asset:{instance_id}:{image_id}"}

                sent.clear()
                rejected = await call("add_asset_node", canvas_id=canvas_id, asset_id=asset_id, file_id=image_file)
                assert rejected["error"]["code"] == "RESOURCE_NOT_FOUND"
                assert (await call("add_asset_node", canvas_id=canvas_id + 1, asset_id=asset_id))["error"] == "CANVAS_NOT_FOUND"
                assert not sent

    asyncio.run(exercise())
