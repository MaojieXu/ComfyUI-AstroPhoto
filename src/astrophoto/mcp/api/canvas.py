"""Canvas commands, session selection, and node comparison responses."""

import asyncio
from typing import Literal
from uuid import UUID, uuid4

from fastmcp.exceptions import ToolError
from pydantic import BaseModel, StrictBool, StrictInt, StrictStr, ValidationError

from .http import PublicHTTP


class CompareImage(BaseModel):
    side: Literal["input", "current"]
    data: StrictStr


class CompareResponse(BaseModel):
    images: list[CompareImage]


class CommandReceipt(BaseModel):
    session_id: StrictStr
    command_id: StrictStr
    state: Literal["completed", "rejected", "unconfirmed", "partial"]
    error: StrictStr | None = None


class NodeSearchItem(BaseModel):
    node_type: StrictStr
    title: StrictStr
    category: StrictStr
    source: StrictStr
    addable: StrictBool


class NodeSearchPage(BaseModel):
    count: StrictInt
    items: list[NodeSearchItem]
    next_cursor: StrictStr | None


class CanvasClient(PublicHTTP):
    async def request(self, method, path, *, body=None):
        return await self.request_object(method, "canvas/" + path, body=body)

    async def dispatch(self, session_id, payload, command_id=None):
        session = str(session_id)
        command = str(command_id or uuid4())
        result = await self.request("POST", "commands", body={
            "session_id": session, "command_id": command, "payload": payload,
        })
        self.validate_receipt(result, command, session)
        return result

    async def search_nodes(self, session_id, query, limit, cursor):
        payload = {"action": "node_search", "query": query, "limit": limit}
        if cursor is not None:
            payload["cursor"] = cursor
        result = await self.dispatch(await self.select(session_id), payload)
        if result["state"] == "completed":
            try:
                page = NodeSearchPage.model_validate(result)
                if not len(page.items) <= min(limit, page.count):
                    raise ValueError("invalid result size")
                if page.next_cursor is not None and (
                    not 1 <= len(page.next_cursor) <= 8192 or len(page.items) != limit or page.count <= limit
                ):
                    raise ValueError("invalid continuation")
                if cursor is None and (page.count > len(page.items)) != (page.next_cursor is not None):
                    raise ValueError("missing or unexpected continuation")
            except ValueError:
                raise ToolError("INVALID_RESPONSE: invalid node search page; refresh ComfyUI and retry") from None
        elif result["state"] == "partial":
            raise ToolError("INVALID_RESPONSE: unexpected partial node search result")
        return result

    async def command_status(self, command_id):
        command = str(command_id)
        result = await self.request("GET", f"commands/{command}")
        self.validate_receipt(result, command)
        return result

    @staticmethod
    def validate_receipt(data, command_id, session_id=None):
        try:
            receipt = CommandReceipt.model_validate(data)
            if (receipt.command_id != command_id
                    or str(UUID(receipt.session_id)) != receipt.session_id
                    or (session_id is not None and receipt.session_id != session_id)
                    or (receipt.state == "rejected" and not receipt.error)):
                raise ValueError("unexpected canvas receipt")
        except ValueError:
            raise ToolError("INVALID_RESPONSE: invalid canvas command receipt; check the original host before retrying") from None

    async def online_targets(self):
        sessions = (await self.request("GET", "sessions")).get("sessions")
        if not isinstance(sessions, list):
            raise ToolError("INVALID_RESPONSE: missing canvas sessions")
        try:
            if any(not isinstance(session, str) or str(UUID(session)) != session for session in sessions):
                raise ValueError
        except ValueError:
            raise ToolError("INVALID_RESPONSE: invalid canvas session identifier") from None
        if len(set(sessions)) != len(sessions):
            raise ToolError("INVALID_RESPONSE: duplicate canvas session identifier")

        async def inspect(session):
            try:
                result = await self.dispatch(session, {"action": "inspect", "summary": True})
            except ToolError as exc:
                if str(exc).startswith("CANVAS_UNAVAILABLE:"):
                    return {"session_id": session, "state": "rejected", "error": "CANVAS_UNAVAILABLE"}
                raise
            if result["state"] == "partial":
                raise ToolError("INVALID_RESPONSE: invalid canvas session receipt")
            return result

        return await asyncio.gather(*(inspect(session) for session in sessions))

    async def select(self, session_id):
        if session_id is not None:
            return session_id
        targets = await self.online_targets()
        matches = [row for row in targets if row.get("state") == "completed"]
        uncertain = any(row["state"] == "unconfirmed" or
                        (row["state"] == "rejected" and row["error"] != "CANVAS_UNAVAILABLE") for row in targets)
        if len(matches) > 1 or (matches and uncertain):
            raise ToolError("CANVAS_TARGET_AMBIGUOUS: use canvas_list_sessions and select a session explicitly")
        if len(matches) == 1:
            return matches[0]["session_id"]
        if uncertain:
            raise ToolError("CANVAS_TARGET_UNCONFIRMED: inspect canvas_list_sessions and select a session explicitly")
        raise ToolError("CANVAS_UNAVAILABLE: open a ComfyUI workflow and retry")

    async def compare(self, session_id, target_id, node_id, input_ref, view):
        result = await self.request("POST", "node/compare", body={
            "session_id": str(session_id), "target_id": str(target_id), "node_id": node_id,
            "input_ref": str(input_ref), "view": view,
        })
        try:
            CompareResponse.model_validate(result)
        except ValidationError:
            raise ToolError("INVALID_RESPONSE: invalid node comparison images") from None
        return result
