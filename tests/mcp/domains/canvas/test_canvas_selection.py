import asyncio
from uuid import uuid4

import pytest
from fastmcp.exceptions import ToolError

from astrophoto.mcp.api.canvas import CanvasClient


class API(CanvasClient):
    def __init__(self, sessions, results):
        self.sessions = sessions
        self.results = results

    async def request(self, method, path, *, body=None):
        if path == "sessions":
            return {"sessions": self.sessions}
        assert method == "POST" and path == "commands"
        return {"command_id": body["command_id"], **self.results[body["session_id"]]}


def select(sessions, results):
    return asyncio.run(API(sessions, results).select(None))


def test_selection_does_not_hide_uncertain_or_failed_pages():
    first, second = str(uuid4()), str(uuid4())
    completed = {"state": "completed", "session_id": first}
    for other in ({"state": "unconfirmed", "session_id": second},
                  {"state": "rejected", "session_id": second, "error": "INTERNAL_STORAGE_ERROR"}):
        with pytest.raises(ToolError, match="CANVAS_TARGET_AMBIGUOUS"):
            select([first, second], {first: completed, second: other})
        with pytest.raises(ToolError, match="CANVAS_TARGET_UNCONFIRMED"):
            select([second], {second: other})
    unavailable = {"state": "rejected", "session_id": second, "error": "CANVAS_UNAVAILABLE"}
    assert select([first, second], {first: completed, second: unavailable}) == first
    with pytest.raises(ToolError, match="CANVAS_UNAVAILABLE"):
        select([second], {second: unavailable})


def test_selection_rejects_invalid_session_lists_and_receipts():
    first, second = str(uuid4()), str(uuid4())
    for sessions in (["not-a-uuid"], [first, first], [None]):
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            select(sessions, {})
    for receipt in ({"state": "completed", "session_id": second},
                    {"state": "rejected", "session_id": first},
                    {"state": [], "session_id": first}):
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            select([first], {first: receipt})


def test_node_search_rejects_unpaginated_or_inconsistent_browser_receipts():
    session = str(uuid4())
    item = {"node_type": "Example", "title": "Example", "category": "Common",
            "source": "custom_nodes.AstroPhoto", "addable": True}
    receipt = {"state": "completed", "session_id": session, "items": [item], "count": 1}
    for fields in ({}, {"count": 2, "next_cursor": None}, {"count": 11, "items": [item] * 11, "next_cursor": None},
                   {"next_cursor": "unexpected"}):
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            asyncio.run(API([session], {session: {**receipt, **fields}}).search_nodes(session, "", 10, None))
    result = asyncio.run(API([session], {session: {**receipt, "next_cursor": None}}).search_nodes(session, "", 10, None))
    assert result["items"] == [item]


def test_recent_canvas_changes_record_only_confirmed_commands():
    from fastmcp import Client, FastMCP
    from astrophoto.mcp.runtime.connections import ConnectionRegistry
    from astrophoto.mcp.tools.canvas import register_canvas_tools

    session, target, revision = (str(uuid4()) for _ in range(3))
    outcomes = iter([
        {"state": "rejected", "error": "GRAPH_CONFLICT"},
        {"state": "completed", "revision": revision},
        {"state": "completed", "revision": str(uuid4())},
    ])

    class Canvas:
        async def dispatch(self, *_args):
            return next(outcomes)

    async def run():
        registry = ConnectionRegistry()
        server = FastMCP("test")
        register_canvas_tools(server, Canvas(), registry)
        async with Client(server, mode="legacy") as client:
            args = {"session_id": session, "target_id": target, "expected_revision": revision,
                    "commands": [{"action": "add_node", "node_type": "Example"}]}
            for index in range(3):
                await client.call_tool("canvas_apply", {**args, "command_id": str(uuid4())})
                if index < 2:
                    assert registry.canvas_changes() == []
            assert registry.canvas_changes() == [{"session_id": session, "target_id": target}]
    asyncio.run(run())


def test_canvas_changes_keep_only_the_latest_target_and_clean_up_on_close():
    from astrophoto.mcp.runtime.connections import ConnectionRegistry

    registry = ConnectionRegistry()
    session, first, second = (str(uuid4()) for _ in range(3))
    registry.opened('mcp-session')
    registry.record_canvas_change(session, first, str(uuid4()), 'mcp-session')
    registry.record_canvas_change(session, second, str(uuid4()), 'mcp-session')
    assert registry.canvas_changes() == [{'session_id': session, 'target_id': second}]
    registry.forget_canvas(session)
    assert registry.canvas_changes() == []


def test_canvas_disconnect_does_not_clear_an_unrelated_mcp_session():
    from astrophoto.mcp.runtime.connections import ConnectionRegistry

    registry = ConnectionRegistry()
    page, target = str(uuid4()), str(uuid4())
    registry.record_canvas_change(page, target, str(uuid4()), None)
    registry.closed('mcp-session')
    assert registry.canvas_changes() == [{'session_id': page, 'target_id': target}]

