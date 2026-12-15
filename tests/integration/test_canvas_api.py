import asyncio
import base64
from contextlib import nullcontext
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

from aiohttp import WSServerHandshakeError, web
from aiohttp.test_utils import TestClient, TestServer
import pytest
from astropy.io import fits
import numpy as np
from PIL import Image

from astrophoto.app import AstroPhotoRuntime
from astrophoto.workflow.canvas.routes import canvas_routes
from astrophoto_software.siril import previews
from astrophoto_software.siril.bundle import SirilBundle


def test_workflow_concurrent_create_publishes_only_one_complete_file(tmp_path):
    async def run():
        app = web.Application()
        runtime = SimpleNamespace(trusted_local=True, storage=None, workflow_root=tmp_path / "workflows")
        for spec in canvas_routes(runtime):
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)
        async with TestClient(TestServer(app)) as client:
            headers = {"X-AstroPhoto-Local": "1"}
            contents = ['{"nodes":[1]}', '{"nodes":[2]}']
            responses = await asyncio.gather(*(
                client.post("/astrophoto/v1/canvas/workflows", headers=headers,
                            json={"path": "nested/same.json", "content": content})
                for content in contents
            ))
            assert sorted(response.status for response in responses) == [200, 409]
            winner = next(index for index, response in enumerate(responses) if response.status == 200)
            assert (runtime.workflow_root / "nested/same.json").read_text(encoding="utf-8") == contents[winner]
            assert list((runtime.workflow_root / "nested").iterdir()) == [runtime.workflow_root / "nested/same.json"]
            conflict = await client.post("/astrophoto/v1/canvas/workflows", headers=headers,
                                         json={"path": "nested/same.json", "content": "replacement"})
            assert conflict.status == 409
            assert (runtime.workflow_root / "nested/same.json").read_text(encoding="utf-8") == contents[winner]
            invalid = await client.post("/astrophoto/v1/canvas/workflows", headers=headers,
                                        json={"path": "../outside.json", "content": "x"})
            assert invalid.status == 400
    asyncio.run(run())


@pytest.mark.parametrize("failure", [ValueError, TypeError, KeyError])
def test_workflow_create_separates_bad_input_from_internal_errors(tmp_path, monkeypatch, caplog, failure):
    from astrophoto.workflow.canvas import routes as canvas

    def broken(*_args):
        raise failure("private implementation failure")

    async def run():
        runtime = SimpleNamespace(trusted_local=True, storage=None, workflow_root=tmp_path)
        app = web.Application()
        for spec in canvas_routes(runtime):
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)
        async with TestClient(TestServer(app)) as client:
            path = "/astrophoto/v1/canvas/workflows"
            headers = {"X-AstroPhoto-Local": "1"}
            malformed = await client.post(path, headers=headers, data="{bad json")
            assert malformed.status == 400 and (await malformed.json())["error"]["code"] == "INVALID_CANVAS_REQUEST"
            invalid_text = await client.post(path, headers=headers, json={"path": "valid.json", "content": "\ud800"})
            assert invalid_text.status == 400 and (await invalid_text.json())["error"]["code"] == "INVALID_CANVAS_REQUEST"
            monkeypatch.setattr(canvas, "create_workflow_file", broken)
            response = await client.post(path, headers=headers, json={"path": "valid.json", "content": "{}"})
            result = await response.json()
            assert response.status == 500 and result["error"]["code"] == "INTERNAL_STORAGE_ERROR"
            assert "private implementation failure" not in str(result)
            assert "private implementation failure" in caplog.text

    asyncio.run(run())


def test_formal_output_metadata_requires_local_agent_and_resolves_registered_file(tmp_path):
    output_id = str(uuid4())
    image = tmp_path / "stretched.fit"
    image.write_bytes(b"FITS")

    def resolve(identifier):
        from astrophoto.core.errors import StorageError
        if identifier != output_id:
            raise StorageError("OUTPUT_NOT_FOUND")
        return image

    async def run():
        app = web.Application()
        runtime = SimpleNamespace(trusted_local=True,
                                  storage=SimpleNamespace(library=SimpleNamespace(resolve_output=resolve)))
        for spec in canvas_routes(runtime):
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)
        async with TestClient(TestServer(app)) as client:
            path = "/astrophoto/v1/canvas/outputs/" + output_id
            assert (await client.get(path)).status == 403
            response = await client.get(path, headers={"X-AstroPhoto-Agent": "1"})
            assert await response.json() == {"output_id": output_id, "path": str(image),
                                             "filename": image.name, "size": 4}
            missing = await client.get("/astrophoto/v1/canvas/outputs/" + str(uuid4()),
                                       headers={"X-AstroPhoto-Agent": "1"})
            assert missing.status == 404
    asyncio.run(run())


def test_canvas_reply_is_bound_to_the_target_and_edit_id_is_replayable():
    async def run():
        app = web.Application()
        runtime = SimpleNamespace(trusted_local=True, storage=None)
        for spec in canvas_routes(runtime):
            app.router.add_route(spec.method, '/astrophoto/v1' + spec.path, spec.action)
        base = '/astrophoto/v1/canvas'
        agent = {"X-AstroPhoto-Agent": "1"}
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url('/').origin())}
            with pytest.raises(WSServerHandshakeError, match='403'):
                await client.ws_connect(base + '/socket', headers={"Origin": "http://localhost:42"})
            assert (await client.get(base + '/sessions', headers={**agent, **origin})).status == 403
            async with client.ws_connect(base + '/socket', headers=origin) as primary, (
                client.ws_connect(base + '/socket', headers=origin)
            ) as other:
                session = (await primary.receive_json())['session_id']
                other_session = (await other.receive_json())['session_id']
                assert session != other_session
                ident = str(uuid4())
                body = {"session_id": session, "command_id": ident, "payload": {"action": "inspect"}}
                pending = asyncio.create_task(client.post(base + '/commands', headers=agent, json=body))
                message = await primary.receive_json(timeout=2)
                assert message['command_id'] == ident
                assert 'expires_at' in message
                await other.send_json({"command_id": ident, "state": "completed", "nodes": ["wrong"]})
                await primary.send_json({"command_id": ident, "state": "completed", "nodes": []})
                response = await pending
                receipt = await response.json()
                assert receipt == {"command_id": ident, "state": "completed", "nodes": [], "session_id": session}
                repeat = await client.post(base + '/commands', headers=agent, json=body)
                assert await repeat.json() == receipt
                conflict = await client.post(base + '/commands', headers=agent,
                                             json={**body, "payload": {"action": "find"}})
                assert conflict.status == 409
                stored = await client.get(base + '/commands/' + ident, headers=agent)
                assert await stored.json() == receipt
    asyncio.run(run())


def test_canvas_transport_oserror_keeps_unconfirmed_receipt_without_resending():
    from astrophoto.workflow.canvas.service import CanvasBroker

    class Page:
        closed = False
        sends = 0

        async def send_json(self, _payload):
            self.sends += 1
            raise OSError("injected transport failure")

    async def run():
        page = Page()
        broker = CanvasBroker(SimpleNamespace(pages={"session": page}))
        command = str(uuid4())
        payload = {"action": "apply", "commands": []}
        first = await broker.dispatch("session", payload, command)
        second = await broker.dispatch("session", payload, command)
        assert first == second == {"state": "unconfirmed", "session_id": "session", "command_id": command}
        assert page.sends == 1

    asyncio.run(run())


def test_scoped_node_commands_require_current_browser_capability():
    async def run():
        app = web.Application()
        for spec in canvas_routes(SimpleNamespace(trusted_local=True, storage=None)):
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)
        base = "/astrophoto/v1/canvas"
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url("/").origin())}
            agent = {"X-AstroPhoto-Agent": "1"}
            async with (client.ws_connect(base + "/socket?scoped_nodes=2", headers=origin) as old_page,
                        client.ws_connect(base + "/socket?scoped_nodes=3", headers=origin) as current_page):
                old = (await old_page.receive_json())["session_id"]
                current = (await current_page.receive_json())["session_id"]

                async def post(session, payload):
                    return await client.post(base + "/commands", headers=agent, json={
                        "session_id": session, "command_id": str(uuid4()), "payload": payload,
                    })

                for payload in (
                    {"action": "node_search", "query": ""},
                    {"action": "node_describe", "node_type": "EmptyImage"},
                    {"action": "apply", "commands": [{"action": "add_node", "node_type": "EmptyImage"}]},
                ):
                    result = await post(old, payload)
                    assert result.status == 409
                    assert (await result.json())["error"]["code"] == "CANVAS_REFRESH_REQUIRED"
                for page, session, payload in (
                    (current_page, current, {"action": "node_search", "query": ""}),
                    (old_page, old, {"action": "apply", "target_id": str(uuid4()), "expected_revision": str(uuid4()),
                                     "commands": [{"action": "remove_node", "node_id": 1}]}),
                ):
                    pending = asyncio.create_task(post(session, payload))
                    command = await page.receive_json(timeout=2)
                    assert command["action"] == payload["action"]
                    assert command.get("commands") == payload.get("commands")
                    reply = {"command_id": command["command_id"], "state": "completed"}
                    if command["action"] == "apply":
                        reply.update(target_id=command["target_id"], revision=str(uuid4()),
                                     results=[{"index": 0, "action": "remove_node"}])
                    await page.send_json(reply)
                    assert (await (await pending).json())["state"] == "completed"

    asyncio.run(run())


def test_node_inspect_internal_failure_returns_rejected_receipt_without_disconnect(monkeypatch, caplog):
    from astrophoto.workflow.preview.inspection import NodeTuning

    async def broken_inspect(*_args):
        raise ValueError("private diagnostic")

    monkeypatch.setattr(NodeTuning, "inspect", broken_inspect)

    async def run():
        app = web.Application()
        for spec in canvas_routes(SimpleNamespace(trusted_local=True, storage=None)):
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)
        base = "/astrophoto/v1/canvas"
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url('/').origin())}
            async with client.ws_connect(base + "/socket", headers=origin) as page:
                session = (await page.receive_json())["session_id"]
                command_id = str(uuid4())
                request = {"session_id": session, "command_id": command_id, "payload": {
                    "action": "node_inspect", "target_id": str(uuid4()), "node_id": 1}}
                pending = asyncio.create_task(client.post(base + "/commands", headers={"X-AstroPhoto-Agent": "1"}, json=request))
                message = await page.receive_json(timeout=2)
                await page.send_json({"command_id": message["command_id"], "state": "completed"})
                result = await (await pending).json()
                assert result["state"] == "rejected" and result["error"] == "INTERNAL_STORAGE_ERROR"
                assert "private diagnostic" not in str(result)
                sessions = await (await client.get(base + "/sessions", headers={"X-AstroPhoto-Agent": "1"})).json()
                assert session in sessions["sessions"]
                assert command_id in caplog.text and "private diagnostic" in caplog.text

    asyncio.run(run())


def test_workflow_list_rejects_invalid_page_without_hiding_entries_or_disconnecting(tmp_path, monkeypatch):
    from astrophoto.host import workflow_files

    runtime = SimpleNamespace(trusted_local=True, storage=None, workflow_root=tmp_path)
    async def run():
        app = web.Application()
        for spec in canvas_routes(runtime):
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)
        base = "/astrophoto/v1/canvas"
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url('/').origin())}
            async with client.ws_connect(base + "/socket", headers=origin) as page:
                session = (await page.receive_json())["session_id"]

                async def listing(items, cursor=None, *, limit=50, include_cursor=True):
                    command = {"session_id": session, "command_id": str(uuid4()),
                               "payload": {"action": "workflow_list", "limit": limit}}
                    pending = asyncio.create_task(client.post(base + "/commands", headers={"X-AstroPhoto-Agent": "1"}, json=command))
                    sent = await page.receive_json(timeout=2)
                    reply = {"command_id": sent["command_id"], "state": "completed", "items": items}
                    if include_cursor:
                        reply["next_cursor"] = cursor
                    await page.send_json(reply)
                    return await (await pending).json()

                good = [{"path": "valid.json", "name": "valid.json"}]
                result = await listing(good, "valid.json", limit=1)
                assert result["state"] == "completed" and result["items"] == good and result["next_cursor"] == "valid.json"
                for bad in ([*good, {"path": "../outside.json"}], [*good, None], None):
                    result = await listing(bad)
                    assert result["state"] == "rejected" and result["error"] == "WORKFLOW_LIST_INVALID"
                    assert "items" not in result and "next_cursor" not in result
                for result in (await listing(good, "other.json", limit=1), await listing(good, "valid.json"),
                               await listing(good, include_cursor=False), await listing(good * 2, limit=1)):
                    assert result["state"] == "rejected" and result["error"] == "WORKFLOW_LIST_INVALID"
                with monkeypatch.context() as patch:
                    patch.setattr(runtime, "workflow_root", None)
                    result = await listing([])
                    assert result["state"] == "rejected" and result["error"] == "WORKFLOW_LIBRARY_UNAVAILABLE"
                with monkeypatch.context() as patch:
                    def unavailable(_path):
                        raise OSError("private filesystem failure")
                    patch.setattr(workflow_files, "checked_path", unavailable)
                    result = await listing(good)
                    assert result["state"] == "rejected" and result["error"] == "WORKFLOW_LIBRARY_UNAVAILABLE"
                    assert "private filesystem failure" not in str(result)
                assert (await listing(good))["state"] == "completed"

    asyncio.run(run())


@pytest.mark.parametrize("fields", [
    {"limit": True}, {"limit": "1"}, {"limit": 0}, {"limit": 101},
    {"query": None}, {"query": ""}, {"query": "x" * 241},
    {"cursor": []}, {"cursor": ""}, {"cursor": "x" * 241},
])
def test_workflow_list_rejects_invalid_pagination_before_dispatch(tmp_path, fields):
    async def run():
        runtime = SimpleNamespace(trusted_local=True, storage=None, workflow_root=tmp_path)
        app = web.Application()
        for spec in canvas_routes(runtime):
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)
        async with TestClient(TestServer(app)) as client:
            response = await client.post("/astrophoto/v1/canvas/commands", headers={"X-AstroPhoto-Agent": "1"}, json={
                "session_id": str(uuid4()), "command_id": str(uuid4()),
                "payload": {"action": "workflow_list", **fields},
            })
            assert response.status == 400
            assert (await response.json())["error"]["code"] == "INVALID_CANVAS_REQUEST"

    asyncio.run(run())


@pytest.mark.parametrize(("state", "details"), [
    ("partial", {"sync_state": "failed", "error": "WORKFLOW_SYNC_FAILED", "file_revision": "a" * 64}),
    ("unconfirmed", {"error": "WORKFLOW_RESULT_UNCONFIRMED", "intended_file_revision": "a" * 64}),
])
def test_workflow_file_receipt_survives_broker(tmp_path, state, details):
    async def run():
        app = web.Application()
        runtime = SimpleNamespace(trusted_local=True, storage=None, workflow_root=tmp_path)
        for spec in canvas_routes(runtime):
            app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)
        base = "/astrophoto/v1/canvas"
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url('/').origin())}
            async with client.ws_connect(base + "/socket", headers=origin) as page:
                session = (await page.receive_json())["session_id"]
                command_id = str(uuid4())
                pending = asyncio.create_task(client.post(base + "/commands", headers={"X-AstroPhoto-Agent": "1"}, json={
                    "session_id": session, "command_id": command_id,
                    "payload": {"action": "workflow_import", "path": "saved.json", "workflow": {}},
                }))
                message = await page.receive_json(timeout=2)
                await page.send_json({"command_id": message["command_id"], "state": state, "path": "saved.json", **details})
                result = await (await pending).json()
                assert result["state"] == state and result["path"] == "saved.json"
                assert all(result[key] == value for key, value in details.items())
                assert result["command_id"] == command_id

    asyncio.run(run())


def test_agent_tunes_and_reads_current_canvas_result(tmp_path, monkeypatch):
    source = tmp_path / "oriented.fit"
    original = np.zeros((600, 1200), dtype=np.float32)
    original[:80, :80] = 0.25
    fits.writeto(source, original, fits.Header({"ROWORDER": "TOP-DOWN"}))
    bundle = SirilBundle()
    runtime = SimpleNamespace(trusted_local=True, processing_bundle=bundle)
    runtime.storage = AstroPhotoRuntime.initialize(tmp_path / "data", {}, processing_bundle=bundle)
    bundle.lifecycle.set_enabled(True, lambda: None, busy=bundle.busy)
    config = {"version": "test", "fingerprint": [1]}
    monkeypatch.setattr(bundle.software, "current", lambda: config)
    monkeypatch.setattr(bundle.previews._memory, "available", lambda *_: nullcontext(None))
    monkeypatch.setattr(bundle.previews._memory, "prepare", lambda *_: None)
    calls = []

    def stretch(path, _config, values, working, checkpoint, **_kwargs):
        checkpoint()
        calls.append((path, values))
        output = working / "stretched.fit"
        fits.writeto(output, (fits.getdata(path) + values["targetbg"]).astype(np.float32), fits.getheader(path))
        return output, "simulated"

    monkeypatch.setattr(previews, "stretch", stretch)
    app = web.Application()
    for spec in canvas_routes(runtime):
        app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, spec.action)

    async def exercise():
        agent = {"X-AstroPhoto-Agent": "1"}
        base = "/astrophoto/v1/canvas"
        async with TestClient(TestServer(app)) as client:
            origin = {"Origin": str(client.make_url("/").origin())}
            async with client.ws_connect(base + "/socket", headers=origin) as page:
                session = (await page.receive_json())["session_id"]
                target = {"session_id": session, "target_id": str(uuid4()), "node_id": 8}
                revision = str(uuid4())
                scope = str(uuid4())
                parameters = {"shadowsclip": -2.8, "targetbg": 0.25, "linked": True}

                async def browser():
                    async for value in page:
                        message = value.json()
                        result = {"command_id": message["command_id"], "state": "completed"}
                        if message["action"] == "node_inspect":
                            assert message["node_id"] == target["node_id"]
                            result.update(node_id=8, target_id=target["target_id"], revision=revision,
                                          private_source=str(source), private_result_scope=scope,
                                          preview_capability=True, parameters=parameters)
                        else:
                            assert message["action"] == "apply"
                            assert message["commands"] == [{"action": "set_parameters", "node_id": 8,
                                "values": {"targetbg": .4}}]
                            parameters.update(targetbg=.4)
                            bundle.previews.start(scope, str(source), dict(parameters))
                            result.update(applied=True, target_id=target["target_id"], revision=str(uuid4()),
                                          results=[{"index": 0, **message["commands"][0]}])
                        await page.send_json(result)

                relay = asyncio.create_task(browser())
                try:
                    command = {"session_id": session, "command_id": str(uuid4()), "payload": {
                        "action": "node_inspect", "target_id": target["target_id"], "node_id": 8}}
                    async def inspect():
                        return await (await client.post(base + "/commands", headers=agent,
                            json={**command, "command_id": str(uuid4())})).json()

                    inspected = await inspect()
                    assert inspected["input_state"] == "available" and "private_source" not in inspected
                    assert inspected["current_result_state"] == "missing"
                    selection = {**target, "input_ref": inspected["input_ref"]}

                    async def node(operation, **payload):
                        response = await client.post(base + "/node/" + operation, headers=agent, json=payload)
                        return await response.json()

                    baseline = await node("compare", **selection)
                    assert len(baseline["images"]) == 1
                    assert baseline["images"][0]["geometry"]["rendered_size"] == [1024, 512]
                    update = {**command, "command_id": str(uuid4()), "payload": {
                        "action": "apply", "target_id": target["target_id"], "expected_revision": revision,
                        "commands": [{"action": "set_parameters", "node_id": 8, "values": {"targetbg": .4}}]}}
                    assert (await (await client.post(base + "/commands", headers=agent, json=update)).json())["applied"]
                    for _ in range(120):
                        status = await inspect()
                        if status["current_result_state"] not in {"queued", "running"}:
                            break
                        await asyncio.sleep(.025)
                    assert status["current_result_state"] == "ready", status
                    assert len(calls) == 1 and calls[0][0] == source
                    comparison = await node("compare", **selection, view="tl")
                    assert [image["side"] for image in comparison["images"]] == ["input", "current"]
                    pixels = []
                    for item in comparison["images"]:
                        assert item["geometry"]["region"] == [0, 0, 512, 512]
                        image = Image.open(BytesIO(base64.b64decode(item["data"])))
                        assert image.size == (512, 512)
                        pixels.append(image.getpixel((0, 0)))
                    # The input side shows the display curve, so a linear level becomes near white;
                    # the current result is already stretched by the processor and renders linearly.
                    assert comparison["images"][0]["geometry"]["display"] == "normal"
                    assert pixels[0] > 200
                    assert pixels[1] == 166
                    fits.writeto(source, original + .1, overwrite=True)
                    assert (await node("compare", **selection))["error"]["code"] == "SOURCE_CHANGED"
                finally:
                    relay.cancel()
                    await asyncio.gather(relay, return_exceptions=True)

    try:
        asyncio.run(exercise())
    finally:
        runtime.storage.close()
