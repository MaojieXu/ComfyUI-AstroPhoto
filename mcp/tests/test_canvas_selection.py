import asyncio
from uuid import uuid4

import pytest
from fastmcp.exceptions import ToolError

from astrophoto_mcp.tools.canvas import register_canvas_tools


class Server:
    def tool(self, function=None, **_kwargs):
        return function if function is not None else lambda decorated: decorated


class API:
    def __init__(self, sessions, results):
        self.sessions = sessions
        self.results = results

    async def canvas_request(self, method, path, *, body=None):
        if path == "sessions":
            return {"sessions": self.sessions}
        assert method == "POST" and path == "commands"
        return self.results[body["session_id"]]


def select(sessions, results):
    _, choose = register_canvas_tools(Server(), API(sessions, results))
    return asyncio.run(choose(None))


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
