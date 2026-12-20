"""Canvas commands, session selection, and node comparison receipts."""

import asyncio
from typing import Literal
from uuid import UUID, uuid4

from fastmcp.exceptions import ToolError
from pydantic import BaseModel, StrictBool, StrictInt, StrictStr

from ...core.errors import StorageError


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
        "draft_update", "draft_run", "draft_patch", "draft_replace", "draft_save", "draft_save_as",
        "canvas_open_subgraph", "workflow_new", "workflow_open", "workflow_save",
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


async def list_canvases(canvas):
    """List open workflow tabs, including unsaved drafts."""
    try:
        return await canvas.canvases()
    except StorageError as exc:
        raise failure(exc, "list open workflows") from exc


async def catalog_page(canvas, canvas_id):
    """Resolve the catalog without inspecting the graph."""
    try:
        if canvas_id is not None:
            return await canvas.page_for(canvas_id)
        pages, _ = canvas.draft_sessions()
    except StorageError as exc:
        raise failure(exc, "locate node catalog") from exc
    if not pages:
        raise ToolError("CANVAS_UNAVAILABLE: open a ComfyUI page")
    if len(pages) != 1:
        raise ToolError("CANVAS_TARGET_AMBIGUOUS: choose a canvas_id from workflow_canvases")
    return pages[0]


async def online_action(canvas, canvas_id, action, command_id=None, *, connections=None, sid=None, **fields):
    """Route one tab command and retain its original receipt for reconciliation."""
    if action in {"draft_update", "draft_replace", "draft_patch", "draft_save", "draft_save_as", "draft_run"} and not command_id:
        raise ToolError("INVALID_REQUEST: provide the original command ID")
    command = command_id or str(uuid4())
    notify = None
    if connections is not None:
        def notify(session):
            connections.record_canvas_change(session, canvas_id, command, sid)
    try:
        result = await canvas.online(canvas_id, action, command, on_change=notify, **fields)
    except StorageError as exc:
        raise failure(exc, f"{action} canvas_id={canvas_id} command_id={command}") from exc
    validate_receipt(result, command)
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
    result = await dispatch(canvas, session_id, payload)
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


async def inspect_node(canvas, canvas_id, node_id):
    """Frame enumeration is optional when storage or a source is unavailable."""
    result = await online_action(canvas, canvas_id, "draft_node", node_id=node_id)
    ports = result.get("preview_ports")
    if result["state"] == "completed" and ports:
        try:
            counts = await canvas.counts(canvas_id, node_id, result["revision"], ports)
            return {**result, "preview_ports": counts}
        except StorageError as exc:
            return {**result, "count_error": exc.code}
    return result


async def observe(canvas, canvas_id, node_id, port, direction, compare, index, frame_id, stretch, linked, region):
    """Match metadata and image order before exposing pixels to the client."""
    if index is not None and frame_id is not None:
        raise ToolError("INVALID_REQUEST: choose index or frame_id")
    if region is not None and (min(region[:2]) < 0 or min(region[2:]) < 1):
        raise ToolError("INVALID_REQUEST: region requires nonnegative x,y and positive width,height")
    try:
        meta, images = await canvas.preview(canvas_id, node_id, port, direction, compare, index=index,
                                            frame_id=frame_id, mode=stretch, linked=linked, region=region)
    except StorageError as exc:
        raise failure(exc, f"preview {canvas_id}/{node_id}/{direction}/{port}: {exc}") from exc
    try:
        sides = ["best", "current"] if compare else ["current"]
        if compare and meta["state"] in {"baseline_required", "same_version"}:
            sides = []
        elif meta["state"] not in {"ready", "partial"}:
            raise ValueError
        if ((meta["canvas_id"], meta["node_id"], meta["port"], meta["direction"]) != (canvas_id, node_id, port, direction)
                or (frame_id is not None and meta["frame_id"] != frame_id)
                or (index is not None and meta["index"] != index)
                or len(images) != len(sides) or [row["side"] for row in meta["images"]] != sides
                or any(not row["version"] or row["version"] != meta[row["side"]] for row in meta["images"])
                or (len(sides) == 2 and meta["best"] == meta["current"])
                or any(not isinstance(data, bytes) or not data.startswith(b"\x89PNG\r\n\x1a\n") for data in images)):
            raise ValueError
    except (TypeError, ValueError, KeyError) as exc:
        raise ToolError("INVALID_RESPONSE: mismatched preview images or versions") from exc
    tagged = _port_versions(meta, port)
    tagged["images"] = [{**row, "version": tagged[row["side"]]} for row in meta["images"]]
    return tagged, images


def _port_versions(meta, port):
    # A single physical computation can publish multiple independently judged outputs.
    return {**meta, **{key: f"{port}:{meta[key]}" for key in ("best", "current") if key in meta}}


async def decide(canvas, canvas_id, node_id, port, frame_id, best, current, choice, finish, names,
                 command_id, connections, sid):
    """Restore only names from the current tuning round."""
    if finish:
        if choice == "cancel" or not command_id or not names or len(set(names)) != len(names):
            raise ToolError("INVALID_REQUEST: finish needs a command_id, unique tuned_parameters and a decision")
    elif names is not None or command_id is not None:
        raise ToolError("INVALID_REQUEST: only supply tuned_parameters and command_id for finish")

    best_port, _, best_id = best.rpartition(":")
    current_port, _, current_id = current.rpartition(":")
    if best_port != port or current_port != port or not best_id or not current_id:
        raise ToolError("PREVIEW_STALE: use both versions from the selected output port")

    def notify(session):
        if connections is not None:
            connections.record_canvas_change(session, canvas_id, command_id, sid)

    try:
        result = await canvas.decide_preview(canvas_id, node_id, port, frame_id, best_id, current_id,
                                             choice, names or (), command_id, notify)
        return _port_versions(result, port)
    except StorageError as exc:
        raise failure(exc, f"decide {canvas_id}/{node_id}/{port}/{frame_id}: {exc}") from exc


def failure(exc, action):
    """Return the tool error that describes one failed canvas call."""
    evidence = exc.diagnostic
    suffix = "" if evidence is None else f" stage={evidence.stage} reason_code={evidence.reason_code}"
    return ToolError(f"{exc.code}: {action}{suffix}")
