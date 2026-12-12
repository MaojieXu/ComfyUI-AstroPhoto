"""Canvas commands, session selection, and node comparison receipts."""

import asyncio
from typing import Literal
from uuid import UUID, uuid4

from fastmcp.exceptions import ToolError
from pydantic import BaseModel, StrictBool, StrictInt, StrictStr, ValidationError

from ...core.errors import StorageError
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
    """The public canvas routes, still used by the workflow tools until Step 08."""

    async def request(self, method, path, *, body=None):
        return await self.request_object(method, "canvas/" + path, body=body)

    async def sessions(self):
        return await self.request("GET", "sessions")

    async def dispatch(self, session_id, payload, command_id=None):
        return await self.request("POST", "commands", body={
            "session_id": str(session_id), "command_id": str(command_id or uuid4()), "payload": payload,
        })

    async def select(self, session_id):
        return await select(self, session_id)


def validate_receipt(data, command_id, session_id=None):
    """Refuse a receipt that does not echo the command and page the caller addressed."""
    try:
        receipt = CommandReceipt.model_validate(data)
        if (receipt.command_id != command_id
                or str(UUID(receipt.session_id)) != receipt.session_id
                or (session_id is not None and receipt.session_id != session_id)
                or (receipt.state == "rejected" and not receipt.error)):
            raise ValueError("unexpected canvas receipt")
    except ValueError:
        raise ToolError("INVALID_RESPONSE: invalid canvas command receipt; check the original host before retrying") from None


async def dispatch(canvas, session_id, payload, command_id=None, *, on_change=None):
    """Send one canvas command and validate the receipt its owner returns."""
    session = str(session_id)
    if command_id is None and payload["action"] in (
        "apply", "canvas_open_subgraph", "workflow_new", "workflow_open", "workflow_save",
        "workflow_rename", "workflow_delete", "workflow_import", "workflow_run",
    ):
        raise ToolError("INVALID_REQUEST: supply the original canvas command ID before dispatch")
    command = str(uuid4() if command_id is None else command_id)
    try:
        if on_change is None:
            result = await canvas.dispatch(session, payload, command)
        else:
            result = await canvas.dispatch(session, payload, command, on_change=on_change)
    except StorageError as exc:
        raise failure(exc, "the bound host could not run this canvas command") from exc
    validate_receipt(result, command, session)
    return result


async def online_targets(canvas):
    """Return one summary state for every connected ComfyUI page."""
    try:
        sessions = (await canvas.sessions()).get("sessions")
    except StorageError as exc:
        raise failure(exc, "the bound host could not list its canvas pages") from exc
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
            result = await dispatch(canvas, session, {"action": "inspect", "summary": True})
        except ToolError as exc:
            if str(exc).startswith("CANVAS_UNAVAILABLE:"):
                return {"session_id": session, "state": "rejected", "error": "CANVAS_UNAVAILABLE"}
            raise
        if result["state"] == "partial":
            raise ToolError("INVALID_RESPONSE: invalid canvas session receipt")
        return result

    return await asyncio.gather(*(inspect(session) for session in sessions))


async def select(canvas, session_id):
    """Choose the page an Agent command targets, refusing an ambiguous or absent target."""
    if session_id is not None:
        return str(session_id)
    targets = await online_targets(canvas)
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


async def search_nodes(canvas, session_id, query, limit, cursor):
    """Find node types and verify the page and continuation the browser reports."""
    payload = {"action": "node_search", "query": query, "limit": limit}
    if cursor is not None:
        payload["cursor"] = cursor
    result = await dispatch(canvas, await select(canvas, session_id), payload)
    if result["state"] == "completed":
        try:
            page = NodeSearchPage.model_validate(result)
            if not len(page.items) <= min(limit, page.count):
                raise ValueError("invalid result size")
            # JavaScript sorts identifiers by UTF-16 code units.
            keys = [item.node_type.encode("utf-16-be") for item in page.items]
            if any(left >= right for left, right in zip(keys, keys[1:])):
                raise ValueError("node identifiers must increase")
            if page.next_cursor is not None and (
                page.next_cursor == cursor or not 1 <= len(page.next_cursor) <= 8192
                or len(page.items) != limit or page.count <= limit
            ):
                raise ValueError("invalid continuation")
            if cursor is None and (page.count > len(page.items)) != (page.next_cursor is not None):
                raise ValueError("missing or unexpected continuation")
        except ValueError:
            raise ToolError("INVALID_RESPONSE: invalid node search page; refresh ComfyUI and retry") from None
    elif result["state"] == "partial":
        raise ToolError("INVALID_RESPONSE: unexpected partial node search result")
    return result


async def command_status(canvas, command_id):
    """Read the receipt of one earlier canvas command."""
    command = str(command_id)
    try:
        result = await canvas.receipt(command)
    except StorageError as exc:
        raise failure(exc, "the bound host holds no receipt for this canvas command") from exc
    validate_receipt(result, command)
    return result


async def compare(canvas, session_id, target_id, node_id, input_ref, view):
    """Compare one node input with the latest result the same page reports."""
    try:
        result = await canvas.compare({
            "session_id": str(session_id), "target_id": str(target_id), "node_id": node_id,
            "input_ref": str(input_ref), "view": view,
        })
    except StorageError as exc:
        raise failure(exc, "the bound host could not compare this canvas node") from exc
    try:
        CompareResponse.model_validate(result)
    except ValidationError:
        raise ToolError("INVALID_RESPONSE: invalid node comparison images") from None
    return result


def failure(exc, action):
    """Return the tool error that describes one failed canvas call."""
    evidence = exc.diagnostic
    suffix = "" if evidence is None else f" stage={evidence.stage} reason_code={evidence.reason_code}"
    return ToolError(f"{exc.code}: {action}{suffix}")
