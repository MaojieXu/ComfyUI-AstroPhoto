"""Verify edit receipts, late completion tracking, and node search pagination."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastmcp.exceptions import ToolError

from astrophoto.mcp.api.canvas import search_nodes
from astrophoto.mcp.runtime.connections import ConnectionRegistry
from astrophoto.mcp.server import create_server
from astrophoto.workflow.canvas import service
from tests.mcp.support import HOST_URL, canvas_services


@pytest.fixture
def edit():
    session, target, revision, command = (str(uuid4()) for _ in range(4))
    services = canvas_services(session, [], target)
    broker = services.canvas.runtime.canvas
    sent = asyncio.Event()
    page = broker.bridge.pages[session]
    locate = page.send_json
    writes = AsyncMock(side_effect=lambda _: sent.set())

    async def send(data):
        if data["action"] == "draft_list":
            await locate(data)
        else:
            await writes(data)

    page.send_json = send
    registry = ConnectionRegistry()
    registry.record_canvas_change = Mock(wraps=registry.record_canvas_change)
    server = create_server(HOST_URL, connections=registry, services=services)
    args = dict(canvas_id=target, command_id=command, node_id=2, parameters={"linked": True})

    async def invoke():
        return (await server.call_tool("call_tool", dict(name="node_update", arguments=args))).structured_content

    async def status():
        query = dict(name="canvas_command_status", arguments={"command_id": command})
        return (await server.call_tool("call_tool", query)).structured_content

    reply = dict(state="completed", revision=str(uuid4()), canvas_id=target, node_id=2,
                 parameters={"linked": True}, render="local")
    return SimpleNamespace(session=session, target=target, registry=registry, writes=writes,
                           sent=sent, invoke=invoke, status=status, reply=reply, broker=broker,
                           command=command, revision=revision, args=args)


@pytest.mark.parametrize("defect", ["target", "revision", "missing", "index", "action", "node", "steps", "error"])
def test_damaged_success_is_unconfirmed_on_first_call_and_lookup(edit, defect):
    if defect == "missing":
        del edit.reply["parameters"]
    else:
        edit.reply.update({"target": {"canvas_id": str(uuid4())}, "revision": {"revision": True},
                           "index": {"node_id": True}, "action": {"render": "load"}, "node": {"node_id": 3},
                           "steps": {"parameters": {"linked": 1}}, "error": {"error": "GRAPH_CONFLICT"}}[defect])

    async def run():
        task = asyncio.create_task(edit.invoke())
        await asyncio.wait_for(edit.sent.wait(), 2)
        edit.broker.finish(edit.session, edit.command, edit.reply)
        result = await task
        assert result["state"] == "unconfirmed" and result["error"] == "INVALID_RESPONSE"
        assert result["command_id"] == edit.command and result["session_id"] == edit.session
        assert result == await edit.status() == await edit.invoke()
        edit.registry.record_canvas_change.assert_not_called()
        edit.writes.assert_awaited_once()
    asyncio.run(run())


@pytest.mark.parametrize("case", ["cancel", "timeout", "disconnect", "partial", "unchanged"])
def test_only_confirmed_changed_tickets_notify_once_even_without_a_waiter(edit, case, monkeypatch):
    async def run():
        if case == "timeout":
            monkeypatch.setattr(service, "WAIT_SECONDS", 0.1)
        task = asyncio.create_task(edit.invoke())
        await asyncio.wait_for(edit.sent.wait(), 2)
        if case == "cancel":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        elif case == "timeout":
            assert (await task)["state"] == "unconfirmed"
        elif case == "disconnect":
            edit.broker.disconnect(edit.session)
        elif case == "partial":
            edit.reply.update(state="partial", error="NODE_NOT_FOUND")
        else:
            edit.reply.update(revision=edit.revision, render="unchanged")
        edit.registry.record_canvas_change.assert_not_called()
        edit.broker.finish(edit.session, edit.command, edit.reply)
        if case not in ("cancel", "timeout"):
            await task
        result = await edit.status()
        assert result == await edit.invoke()
        edit.writes.assert_awaited_once()
        if case in ("cancel", "timeout"):
            assert result["state"] == "completed"
            edit.registry.record_canvas_change.assert_called_once()
            assert edit.registry.canvas_changes() == [{"session_id": edit.session, "target_id": edit.target}]
        else:
            assert result["state"] == {"disconnect": "unconfirmed", "partial": "unconfirmed",
                                       "unchanged": "completed"}[case]
            edit.registry.record_canvas_change.assert_not_called()
    asyncio.run(run())


def test_replaying_a_browser_ticket_does_not_claim_an_mcp_change(edit):
    async def run():
        payload = {key: edit.args[key] for key in ("canvas_id", "node_id", "parameters")}
        task = asyncio.create_task(edit.broker.dispatch(edit.session, {"action": "draft_update", **payload}, edit.command))
        await asyncio.wait_for(edit.sent.wait(), 2)
        edit.broker.finish(edit.session, edit.command, edit.reply)
        assert await task == await edit.invoke()
        edit.registry.record_canvas_change.assert_not_called()
    asyncio.run(run())


@pytest.mark.parametrize("ids,continuation,valid", [
    (["A", "B"], "previous", False), (["A", "A"], "next", False), (["B", "A"], None, False),
    (["A", "B"], "next", True), (["A", "B"], None, True), ([], None, True),
])
def test_search_rejects_nonadvancing_pages(ids, continuation, valid):
    async def respond(session, payload, command):
        items = [dict(node_type=name, title=name, category="C", source="S", addable=True) for name in ids]
        return dict(session_id=session, command_id=command, state="completed", items=items,
                    count=8 if ids else 0, next_cursor=continuation)

    call = search_nodes(SimpleNamespace(dispatch=respond), str(uuid4()), "", 2, "previous")
    if valid:
        assert asyncio.run(call)["next_cursor"] == continuation
    else:
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            asyncio.run(call)
