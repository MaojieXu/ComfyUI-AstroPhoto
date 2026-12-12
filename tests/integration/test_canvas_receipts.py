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
from tests.mcp.support import HOST_INSTANCE, HOST_URL, canvas_services


@pytest.fixture
def edit():
    session, target, revision, command = (str(uuid4()) for _ in range(4))
    services = canvas_services(session, [])
    broker = services.canvas.runtime.canvas
    sent = asyncio.Event()
    page = broker.bridge.pages[session]
    page.send_json = AsyncMock(side_effect=lambda _: sent.set())
    registry = ConnectionRegistry()
    registry.record_canvas_change = Mock(wraps=registry.record_canvas_change)
    server = create_server(HOST_URL, connections=registry, host_instance_id=HOST_INSTANCE, services=services)
    args = dict(session_id=session, target_id=target, expected_revision=revision, command_id=command,
                commands=[dict(action="add_node", node_type="Example", ref="a"),
                          dict(action="set_parameters", ref="a", values={"linked": True})])

    async def invoke():
        return (await server.call_tool("call_tool", dict(name="canvas_apply", arguments=args))).structured_content

    async def status():
        query = dict(name="canvas_command_status", arguments={"command_id": command})
        return (await server.call_tool("call_tool", query)).structured_content

    reply = dict(state="completed", revision=str(uuid4()), target_id=target, results=[
        dict(index=0, action="add_node", ref="a", node_id=2),
        dict(index=1, action="set_parameters", node_id=2, values={"linked": True}),
    ])
    return SimpleNamespace(session=session, target=target, registry=registry, page=page,
                           sent=sent, invoke=invoke, status=status, reply=reply, broker=broker,
                           command=command, revision=revision, args=args)


@pytest.mark.parametrize("defect", ["target", "revision", "missing", "index", "action", "node", "steps", "error"])
def test_damaged_success_is_unconfirmed_on_first_call_and_lookup(edit, defect):
    if defect == "target":
        edit.reply["target_id"] = str(uuid4())
    elif defect == "revision":
        edit.reply["revision"] = True
    elif defect == "missing":
        del edit.reply["results"]
    elif defect == "steps":
        edit.reply["results"].pop()
    elif defect == "error":
        edit.reply["error"] = "GRAPH_CONFLICT"
    else:
        edit.reply["results"][1].update({"index": {"index": True}, "action": {"action": "remove_node"},
                                         "node": {"node_id": 3}}[defect])

    async def run():
        task = asyncio.create_task(edit.invoke())
        await asyncio.wait_for(edit.sent.wait(), 2)
        edit.broker.finish(edit.session, edit.command, edit.reply)
        result = await task
        assert result["state"] == "unconfirmed" and result["error"] == "INVALID_RESPONSE"
        assert result["command_id"] == edit.command and result["session_id"] == edit.session
        assert result == await edit.status() == await edit.invoke()
        edit.registry.record_canvas_change.assert_not_called()
        edit.page.send_json.assert_awaited_once()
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
            edit.reply["revision"] = edit.revision
        edit.registry.record_canvas_change.assert_not_called()
        edit.broker.finish(edit.session, edit.command, edit.reply)
        if case not in ("cancel", "timeout"):
            await task
        result = await edit.status()
        assert result == await edit.invoke()
        edit.page.send_json.assert_awaited_once()
        if case in ("cancel", "timeout"):
            assert result["state"] == "completed"
            edit.registry.record_canvas_change.assert_called_once()
            assert edit.registry.canvas_changes() == [{"session_id": edit.session, "target_id": edit.target}]
        else:
            assert result["state"] == {"disconnect": "unconfirmed", "partial": "partial",
                                       "unchanged": "completed"}[case]
            edit.registry.record_canvas_change.assert_not_called()
    asyncio.run(run())


def test_replaying_a_browser_ticket_does_not_claim_an_mcp_change(edit):
    async def run():
        payload = {key: edit.args[key] for key in ("target_id", "expected_revision", "commands")}
        task = asyncio.create_task(edit.broker.dispatch(edit.session, {"action": "apply", **payload}, edit.command))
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
