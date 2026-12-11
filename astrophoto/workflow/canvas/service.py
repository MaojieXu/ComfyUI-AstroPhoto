"""Keep online canvas commands and their receipts within one host process."""

import asyncio
from dataclasses import dataclass
from time import time

MAX_COMMANDS = 256
WAIT_SECONDS = 5


class CanvasError(Exception):
    def __init__(self, code: str, status: int):
        self.code = code
        self.status = status
        super().__init__(code)


@dataclass
class Ticket:
    session: str
    payload: dict
    result: asyncio.Future


class CanvasBroker:
    def __init__(self, bridge):
        self.bridge = bridge
        self.commands = {}

    async def dispatch(self, session, payload, command_id):
        ticket = self.commands.get(command_id)
        if ticket is not None:
            if ticket.session != session or ticket.payload != payload:
                raise CanvasError("COMMAND_ID_CONFLICT", 409)
        else:
            if payload["action"] in {"workflow_rename", "workflow_delete"} and len(self.bridge.pages) != 1:
                raise CanvasError("WORKFLOW_PAGE_AMBIGUOUS", 409)
            page = self.bridge.pages.get(session)
            if page is None or page.closed:
                raise CanvasError("CANVAS_UNAVAILABLE", 404)
            action = payload["action"]
            edits = payload.get("commands")
            adds_node = action == "apply" and isinstance(edits, list) and any(
                isinstance(edit, dict) and edit.get("action") == "add_node" for edit in edits
            )
            if (action in {"node_search", "node_describe"} or adds_node) and session not in self.bridge.scoped_node_pages:
                raise CanvasError("CANVAS_REFRESH_REQUIRED", 409)
            if len(self.commands) >= MAX_COMMANDS:
                oldest = next((key for key, item in self.commands.items() if item.result.done()), None)
                if oldest is None:
                    raise CanvasError("CANVAS_BUSY", 503)
                del self.commands[oldest]
            ticket = Ticket(session, payload, asyncio.get_running_loop().create_future())
            self.commands[command_id] = ticket
            asyncio.get_running_loop().call_later(
                WAIT_SECONDS * 2, self.finish, session, command_id, {"state": "unconfirmed"}
            )
            try:
                await asyncio.wait_for(page.send_json({
                    **payload, "command_id": command_id,
                    "expires_at": int((time() + WAIT_SECONDS) * 1000),
                }), WAIT_SECONDS)
            except (OSError, RuntimeError):
                self.finish(session, command_id, {"state": "unconfirmed"})
        try:
            await asyncio.wait_for(asyncio.shield(ticket.result), WAIT_SECONDS)
        except TimeoutError:
            pass
        return self.receipt(command_id, ticket)

    def receipt(self, command_id, ticket):
        reply = ticket.result.result() if ticket.result.done() else {"state": "unconfirmed"}
        receipt = {**reply, "session_id": ticket.session, "command_id": command_id}
        if ticket.payload["action"] == "workflow_run":
            receipt["action"] = "workflow_run"
        return receipt

    def finish(self, session, command_id, reply):
        ticket = self.commands.get(command_id)
        if ticket and ticket.session == session and not ticket.result.done():
            ticket.result.set_result(reply)

    def disconnect(self, session):
        for command_id, ticket in self.commands.items():
            if ticket.session == session:
                self.finish(session, command_id, {"state": "unconfirmed"})
