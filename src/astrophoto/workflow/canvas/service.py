"""Keep online canvas commands and their receipts within one host process."""

import asyncio
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from time import time
from uuid import uuid4

from pydantic import ValidationError

from ...core.errors import FailureEvidence, StorageError
from ..execution.artifacts import registered_output
from ..preview.schemas import CompareInput
from .schemas import DRAFT_READ, DRAFT_WRITE, CanvasEnvelope, valid_id
from .workflows import validate_workflow_command

MAX_COMMANDS = 256
WAIT_SECONDS = 5
MAX_MESSAGE = 256 * 1024
MAX_WORKFLOW_MESSAGE = 4 * 1024 * 1024


class CanvasError(Exception):
    """A canvas request this host refuses, with the status and evidence its route reports."""

    def __init__(self, code: str, status: int, stage: str = "dispatch_canvas_command",
                 reason: str = "canvas_dispatch_rejected"):
        self.code = code
        self.status = status
        self.stage = stage
        self.reason = reason
        super().__init__(code)


@dataclass
class Ticket:
    session: str
    payload: dict
    result: asyncio.Future
    on_change: Callable[[], None] | None = None


def sessions(broker):
    """Return the pages a canvas caller may target."""
    return {"sessions": list(broker.bridge.pages)}


def command_receipt(broker, command_id):
    """Return one stored receipt, refusing a command this host no longer holds."""
    ticket = broker.commands.get(command_id)
    if ticket is None:
        raise CanvasError("CANVAS_COMMAND_UNKNOWN", 404, "resolve_canvas_command", "lookup_missing")
    return broker.receipt(command_id, ticket)


async def dispatch_command(runtime, broker, body, *, size=None, on_change=None):
    """Validate one command envelope and dispatch it; size is the raw request an HTTP caller measured."""
    try:
        envelope = CanvasEnvelope.model_validate(body)
    except ValidationError:
        raise CanvasError("INVALID_CANVAS_REQUEST", 400, "validate_canvas_request", "validate_input") from None
    payload = envelope.payload.model_dump()
    if size is None:
        # Match the former HTTPX body, including UTF-8 and rejection of non-JSON numbers.
        try:
            size = len(json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8"))
        except (ValueError, TypeError, RecursionError):
            raise CanvasError("INVALID_REQUEST", 400, "validate_canvas_request", "validate_input") from None
    large = payload["action"] in {"workflow_import", "draft_replace", "draft_patch"}
    if size > (MAX_WORKFLOW_MESSAGE if large else MAX_MESSAGE):
        raise CanvasError("CANVAS_REQUEST_TOO_LARGE", 413, "read_canvas_request", "canvas_message_too_large")
    try:
        validate_workflow_command(runtime, payload)
    except OSError:
        raise StorageError("WORKFLOW_LIBRARY_UNAVAILABLE",
                           diagnostic=FailureEvidence("resolve_workflow_library", "read_failed")) from None
    return await broker.dispatch(envelope.session_id, payload, envelope.command_id, on_change=on_change)


async def canvas_output(runtime, output_id):
    """Resolve one registered workflow output without requiring an open library."""
    if not valid_id(output_id):
        raise CanvasError("INVALID_REQUEST", 400, "validate_canvas_request", "validate_input")
    storage = runtime.storage
    if storage is None:
        raise StorageError("STORAGE_UNAVAILABLE", diagnostic=FailureEvidence("resolve_canvas_output",
                                                                             "storage_not_open"))
    return await asyncio.to_thread(registered_output, storage.library, output_id)


def receipt_error(result):
    """Extract only a bounded error identifier from a browser failure."""
    if result["state"] == "unconfirmed" and "error" not in result:
        return "RESULT_UNCONFIRMED"
    code = result.get("error")
    if isinstance(code, dict):
        code = code.get("code")
    if isinstance(code, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", code):
        return code
    return "INVALID_RESPONSE"


async def compare_node(broker, tuning, body):
    """Compare a node input with its current result through the page that owns it."""
    try:
        request = CompareInput.model_validate(body)
    except ValidationError:
        raise CanvasError("INVALID_REQUEST", 400, "validate_canvas_request", "validate_input") from None

    async def live(values):
        # The comparison re-reads the node so a stale input reference cannot match.
        try:
            result = await broker.dispatch(values["session_id"], {
                "action": "node_inspect", "target_id": values["target_id"], "node_id": values["node_id"],
            }, str(uuid4()))
        except CanvasError as exc:
            raise StorageError(exc.code) from exc
        if result["state"] != "completed":
            raise StorageError(receipt_error(result))
        return result

    try:
        return await tuning.compare(request.model_dump(), live)
    except OSError:
        raise StorageError("SOURCE_UNAVAILABLE",
                           diagnostic=FailureEvidence("compare_canvas_inputs", "read_failed")) from None


def _same_payload(left, right):
    """Compare JSON values without confusing true with 1 or false with 0."""
    if isinstance(left, dict):
        return (isinstance(right, dict) and left.keys() == right.keys()
                and all(_same_payload(value, right[key]) for key, value in left.items()))
    if isinstance(left, list):
        return (isinstance(right, list) and len(left) == len(right)
                and all(_same_payload(a, b) for a, b in zip(left, right)))
    return isinstance(left, bool) == isinstance(right, bool) and left == right


def _expire(result):
    # A reused command ID may already refer to another ticket.
    if not result.done():
        result.set_result({"state": "unconfirmed"})


class CanvasBroker:
    def __init__(self, bridge):
        self.bridge = bridge
        self.commands = {}

    async def dispatch(self, session, payload, command_id, *, on_change=None):
        ticket = self.commands.get(command_id)
        if ticket is not None:
            if ticket.session != session or not _same_payload(ticket.payload, payload):
                raise CanvasError("COMMAND_ID_CONFLICT", 409)
        else:
            overwrite = payload["action"] == "draft_save_as" and payload.get("overwrite") is True
            if (overwrite or payload["action"] in {"workflow_rename", "workflow_delete"}) and len(self.bridge.pages) != 1:
                raise CanvasError("WORKFLOW_PAGE_AMBIGUOUS", 409)
            page = self.bridge.pages.get(session)
            if page is None or page.closed:
                raise CanvasError("CANVAS_UNAVAILABLE", 404)
            action = payload["action"]
            requires_scope = action in DRAFT_READ | DRAFT_WRITE | {"node_search", "node_describe"}
            if requires_scope and session not in self.bridge.scoped_node_pages:
                raise CanvasError("CANVAS_REFRESH_REQUIRED", 409)
            if len(self.commands) >= MAX_COMMANDS:
                oldest = next((key for key, item in self.commands.items() if item.result.done()), None)
                if oldest is None:
                    raise CanvasError("CANVAS_BUSY", 503)
                del self.commands[oldest]
            ticket = Ticket(session, payload, asyncio.get_running_loop().create_future(), on_change)
            self.commands[command_id] = ticket
            timeout = asyncio.get_running_loop().call_later(WAIT_SECONDS * 2, _expire, ticket.result)
            ticket.result.add_done_callback(lambda _: timeout.cancel())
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
        if ticket.payload["action"] in {"draft_run", "workflow_run"}:
            receipt["action"] = "workflow_run"
        return receipt

    def finish(self, session, command_id, reply):
        ticket = self.commands.get(command_id)
        if ticket and ticket.session == session and not ticket.result.done():
            action = ticket.payload["action"]
            if action in DRAFT_READ | DRAFT_WRITE and reply["state"] in {"completed", "partial"}:
                if not _valid_draft(ticket.payload, reply, command_id):
                    reply = {"state": "unconfirmed", "error": "INVALID_RESPONSE",
                             "stage": "validate_receipt", "reason_code": "response_contract_invalid"}
                elif action in {"draft_replace", "draft_patch", "draft_update"} and ticket.on_change and reply.get("render") != "unchanged":
                    ticket.on_change()
            ticket.result.set_result(reply)

    def disconnect(self, session):
        for command_id, ticket in self.commands.items():
            if ticket.session == session:
                self.finish(session, command_id, {"state": "unconfirmed"})


def _valid_draft(payload, reply, command_id):
    action = payload["action"]
    if reply["state"] == "completed" and reply.get("error"):
        return False
    if action == "draft_list":
        items = reply.get("canvases")
        return reply["state"] == "completed" and isinstance(items, list) and all(
            isinstance(item, dict) and valid_id(item.get("canvas_id")) and type(item.get("active")) is bool
            and isinstance(item.get("name"), str) and type(item.get("modified")) is bool for item in items
        )
    if reply.get("canvas_id") != payload["canvas_id"]:
        return False
    if action == "draft_run":
        return (reply["state"] == "completed" and reply.get("task_id") == command_id
                and (reply.get("reused") is True or reply.get("submitted_revision") == payload["revision"]))
    # A saved file has its own revision even when the page can no longer read the original tab.
    if reply["state"] == "completed" and not valid_id(reply.get("revision")):
        return False
    if action in {"draft_save", "draft_save_as"}:
        return (isinstance(reply.get("path"), str) and bool(reply["path"]) and reply["path"] == payload.get("path", reply["path"])
                and re.fullmatch("[a-f0-9]{64}", str(reply.get("file_revision"))) is not None
                and reply.get("sync_state") == ("synced" if reply["state"] == "completed" else "failed"))
    if reply["state"] != "completed":
        return False
    if action == "draft_preview":
        return (type(reply.get("node_id")) is int and reply["node_id"] == payload["node_id"]
                and type(reply.get("sequence")) is int and reply["sequence"] >= 0
                and type(reply.get("binning")) is int and reply["binning"] in (1, 2, 4, 8, 16)
                and isinstance(reply.get("graph"), dict) and str(payload["node_id"]) in reply["graph"])
    if action == "draft_node":
        ports = reply.get("preview_ports", [])
        editable = reply.get("editable_parameters", [])
        if (not isinstance(ports, list) or not all(
                isinstance(item, dict) and item.get("direction") in ("input", "output")
                and isinstance(item.get("port"), str) and bool(item["port"]) for item in ports)
                or not isinstance(editable, list) or not all(isinstance(name, str) for name in editable)):
            return False
    if action in {"draft_node", "draft_update"}:
        return (type(reply.get("node_id")) is int and reply["node_id"] == payload["node_id"]
                and isinstance(reply.get("parameters"), dict)
                and (action == "draft_node" or (reply.get("render") in ("local", "unchanged")
                     and _same_payload(reply["parameters"], payload["parameters"]))))
    if action == "draft_get":
        return isinstance(reply.get("workflow"), dict) and isinstance(reply["workflow"].get("nodes"), list)
    if action == "draft_inspect":
        return isinstance(reply.get("nodes"), list) and isinstance(reply.get("edges"), list)
    return reply.get("render") in ("load", "local", "unchanged")
