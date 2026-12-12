"""Regression checks for canvas wire limits, page errors and ticket identity."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import httpx
import pytest
from aiohttp.test_utils import make_mocked_request

from astrophoto.core.errors import StorageError
from astrophoto.workflow.canvas import routes, service


def envelope(action, **fields):
    return {"session_id": str(uuid4()), "command_id": str(uuid4()), "payload": {"action": action, **fields}}


@pytest.mark.parametrize("part", [None, b"{", b"NaN", b"1e999"])
def test_truncated_or_invalid_body_does_not_create_a_ticket(part):
    raw = json.dumps(envelope("inspect", value="marker")).encode().replace(b'"marker"', part) if part else None

    async def run():
        reader = AsyncMock()
        if raw is None:
            reader.readexactly.side_effect = asyncio.IncompleteReadError(b"{", 3)
        else:
            reader.readexactly.return_value = raw
        request = make_mocked_request("POST", "/canvas/commands", headers={
            "Content-Length": str(len(raw) if raw else 3), "Host": "127.0.0.1", "X-AstroPhoto-Agent": "1",
        }, payload=reader).clone(remote="127.0.0.1")
        broker = service.CanvasBroker(None)
        response = await routes.agent(request, runtime=SimpleNamespace(trusted_local=True),
                                      broker=broker, tuning=None, action="command")
        reader.readexactly.assert_awaited_once()
        assert response.status == 400 and json.loads(response.body)["error"]["code"] == "INVALID_CANVAS_REQUEST"
        assert broker.commands == {}
    asyncio.run(run())


@pytest.mark.parametrize("action,limit", [("find", 256 * 1024), ("workflow_import", 4 * 1024 * 1024)])
@pytest.mark.parametrize("unit", ["x", "中", "\U0001f31f"])
def test_direct_limit_matches_compact_utf8_envelope(tmp_path, action, limit, unit):
    body = envelope(action, path="test.json", content="") if action == "workflow_import" else envelope(action, query="")
    field = "content" if action == "workflow_import" else "query"
    url = "http://localhost/canvas/commands"
    count, tail = divmod(limit - len(httpx.Request("POST", url, json=body).content), len(unit.encode()))
    body["payload"][field] = unit * count + "x" * tail
    assert len(httpx.Request("POST", url, json=body).content) == limit
    runtime = SimpleNamespace(workflow_root=tmp_path)
    broker = AsyncMock()
    asyncio.run(service.dispatch_command(runtime, broker, body))
    broker.dispatch.assert_awaited_once()
    body["payload"][field] += "x"
    with pytest.raises(service.CanvasError, match="CANVAS_REQUEST_TOO_LARGE") as exc:
        asyncio.run(service.dispatch_command(runtime, broker, body))
    assert exc.value.status == 413
    broker.dispatch.assert_awaited_once()


@pytest.mark.parametrize("number", ["NaN", "1e400", "-1e400"])
def test_nonfinite_coordinate_rejected_before_dispatch(number):
    from astrophoto.mcp.tools.canvas import Add

    edit = Add(action="add_node", node_type="Example", position=[number, 0])
    body = envelope("apply", commands=[edit.model_dump(mode="json")])
    broker = service.CanvasBroker(None)
    with pytest.raises(service.CanvasError, match="INVALID_REQUEST"):
        asyncio.run(service.dispatch_command(None, broker, body))
    assert not broker.commands


@pytest.mark.parametrize("error", ["bad data: /private.fit", "", "X" * 81, None, [], {"code": []}, {}])
def test_invalid_page_failure_does_not_leak_into_comparison(error):
    assert service.receipt_error({"state": "rejected", "error": error}) == "INVALID_RESPONSE"


@pytest.mark.parametrize("reply,expected", [
    ({"state": "unconfirmed"}, "RESULT_UNCONFIRMED"),
    ({"state": "rejected", "error": {"code": "CANVAS_TARGET_CHANGED"}}, "CANVAS_TARGET_CHANGED"),
    ({"state": "rejected", "error": "sensitive text"}, "INVALID_RESPONSE"),
    ({"state": "rejected", "error": ["bad"]}, "INVALID_RESPONSE"),
])
def test_compare_propagates_only_valid_error_codes(reply, expected):
    async def compare(request, live):
        return await live(request)

    body = {"session_id": str(uuid4()), "target_id": str(uuid4()), "node_id": 1, "input_ref": str(uuid4())}
    broker = SimpleNamespace(dispatch=AsyncMock(return_value=reply))
    with pytest.raises(StorageError) as failure:
        asyncio.run(service.compare_node(broker, SimpleNamespace(compare=compare), body))
    assert failure.value.code == expected
    assert "sensitive" not in str(failure.value)


@pytest.mark.parametrize("flag", [True, False])
def test_replay_distinguishes_nested_boolean_and_number(flag):
    async def run():
        page = SimpleNamespace(closed=False, send_json=AsyncMock())
        broker = service.CanvasBroker(SimpleNamespace(pages={"page": page}))
        page.send_json.side_effect = lambda data: broker.finish("page", data["command_id"], {"state": "completed"})
        original = {"action": "inspect", "items": [{"linked": flag}]}
        receipt = await broker.dispatch("page", original, "id")
        assert receipt["state"] == "completed"
        with pytest.raises(service.CanvasError, match="COMMAND_ID_CONFLICT"):
            await broker.dispatch("page", {"action": "inspect", "items": [{"linked": int(flag)}]}, "id")
        assert await broker.dispatch("page", original, "id") == receipt
        page.send_json.assert_awaited_once()
    asyncio.run(run())


def test_expiry_belongs_to_ticket_not_recycled_command_id(monkeypatch):
    async def run():
        loop = asyncio.get_running_loop()
        call_later = loop.call_later
        timers = []

        def schedule(delay, callback, *args, **kwargs):
            if delay == service.WAIT_SECONDS * 2:
                timers.append((callback, args))
                return Mock()
            return call_later(delay, callback, *args, **kwargs)

        async def send(data):
            if len(timers) == 3:
                callback, args = timers[0]
                callback(*args)
            if len(timers) == 4:
                callback, args = timers[-1]
                callback(*args)
            broker.finish("page", data["command_id"], {"state": "completed"})

        monkeypatch.setattr(loop, "call_later", schedule)
        monkeypatch.setattr(service, "MAX_COMMANDS", 1)
        broker = service.CanvasBroker(SimpleNamespace(pages={"page": SimpleNamespace(closed=False, send_json=send)}))
        for command_id in ("a", "b", "a"):
            result = await broker.dispatch("page", {"action": "inspect"}, command_id)
            assert result["state"] == "completed"
        result = await broker.dispatch("page", {"action": "inspect"}, "c")
        assert result["state"] == "unconfirmed"
    asyncio.run(run())
