"""Route typed commands to a single online ComfyUI page."""

import asyncio
import json
import logging
import os
import tempfile
from dataclasses import dataclass
from functools import partial
from time import time
from uuid import UUID, uuid4

from aiohttp import WSMsgType, web

from ..core.errors import StorageError
from ..storage.paths import checked_path
from .node_tuning import NodeTuning
from .security import authorize_storage_operation, direct_local_request

MAX_COMMANDS = 256
MAX_MESSAGE = 256 * 1024
MAX_WORKFLOW_MESSAGE = 4 * 1024 * 1024
WAIT_SECONDS = 5
logger = logging.getLogger(__name__)


def fail(code, status=400):
    return web.json_response({"error": {"code": code}}, status=status)


def valid_id(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except ValueError:
        return False


def workflow_path(runtime, value, *, folder=False):
    if (not isinstance(value, str) or not value or len(value) > 240
            or (not folder and not value.endswith(".json"))
            or any(not part or part.startswith(".") or any(char in part for char in "%:\\") for part in value.split("/"))):
        raise StorageError("INVALID_WORKFLOW_PATH")
    root = getattr(runtime, "workflow_root", None)
    if root is None:
        raise StorageError("WORKFLOW_LIBRARY_UNAVAILABLE")
    try:
        target = checked_path(root / value)
        if not target.is_relative_to(root):
            raise StorageError("INVALID_WORKFLOW_PATH")
        return target
    except StorageError as exc:
        raise StorageError("INVALID_WORKFLOW_PATH") from exc


def create_workflow_file(runtime, path, content):
    """Publish a complete file atomically without replacing any existing name."""
    target = workflow_path(runtime, path)
    checked_path(target.parent).mkdir(parents=True, exist_ok=True)
    checked_path(target.parent)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".astrophoto-", delete=False) as stream:
            temporary = stream.name
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, target)
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                logger.warning("Could not remove temporary workflow file %s", temporary, exc_info=True)


async def create_workflow(request, *, runtime):
    if not authorize_storage_operation(request, runtime):
        return fail("UNAUTHORIZED_CANVAS_OPERATION", 403)
    if request.content_length is None or request.content_length > MAX_WORKFLOW_MESSAGE:
        return fail("CANVAS_REQUEST_TOO_LARGE", 413)
    try:
        body = await request.json()
    except (ValueError, UnicodeError, RecursionError):
        return fail("INVALID_CANVAS_REQUEST")
    if not isinstance(body, dict) or set(body) != {"path", "content"} or not isinstance(body["content"], str):
        return fail("INVALID_CANVAS_REQUEST")
    try:
        content = body["content"].encode("utf-8")
    except UnicodeError:
        return fail("INVALID_CANVAS_REQUEST")
    try:
        await asyncio.to_thread(create_workflow_file, runtime, body["path"], content)
    except FileExistsError:
        return fail("WORKFLOW_EXISTS", 409)
    except StorageError as exc:
        return fail(exc.code)
    except OSError:
        logger.exception("Workflow file publication failed")
        return fail("WORKFLOW_WRITE_FAILED", 500)
    except Exception:
        logger.exception("Workflow file publication failed unexpectedly")
        return fail("INTERNAL_STORAGE_ERROR", 500)
    return web.json_response({"created": True})


@dataclass
class Ticket:
    session: str
    payload: dict
    result: asyncio.Future


class CanvasBroker:
    def __init__(self):
        self.pages = {}
        self.commands = {}

    async def dispatch(self, session, payload, command_id, *, wire_payload=None):
        ticket = self.commands.get(command_id)
        if ticket is not None:
            if ticket.session != session or ticket.payload != payload:
                return fail("COMMAND_ID_CONFLICT", 409)
        else:
            if payload["action"] in {"workflow_rename", "workflow_delete"} and len(self.pages) != 1:
                return fail("WORKFLOW_PAGE_AMBIGUOUS", 409)
            page = self.pages.get(session)
            if page is None or page.closed:
                return fail("CANVAS_UNAVAILABLE", 404)
            if len(self.commands) >= MAX_COMMANDS:
                oldest = next((key for key, item in self.commands.items() if item.result.done()), None)
                if oldest is None:
                    return fail("CANVAS_BUSY", 503)
                del self.commands[oldest]
            ticket = Ticket(session, payload, asyncio.get_running_loop().create_future())
            self.commands[command_id] = ticket
            asyncio.get_running_loop().call_later(
                WAIT_SECONDS * 2, self.finish, session, command_id, {"state": "unconfirmed"}
            )
            try:
                await asyncio.wait_for(page.send_json({
                    **(wire_payload if wire_payload is not None else payload), "command_id": command_id,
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
        return web.json_response({**reply, "session_id": ticket.session, "command_id": command_id,
                                  **({"action": "workflow_run"} if ticket.payload.get("action") == "workflow_run" else {})})

    def finish(self, session, command_id, reply):
        ticket = self.commands.get(command_id)
        if ticket and ticket.session == session and not ticket.result.done():
            ticket.result.set_result(reply)

    def disconnect(self, session):
        self.pages.pop(session, None)
        for command_id, ticket in self.commands.items():
            if ticket.session == session:
                self.finish(session, command_id, {"state": "unconfirmed"})


async def socket(request, *, runtime, broker, tuning):
    if not request.headers.get("Origin") or not direct_local_request(request, runtime):
        return fail("UNAUTHORIZED_CANVAS_OPERATION", 403)
    if len(broker.pages) >= 16:
        return fail("CANVAS_BUSY", 503)
    page = web.WebSocketResponse(heartbeat=15, max_msg_size=MAX_WORKFLOW_MESSAGE)
    await page.prepare(request)
    session = str(uuid4())
    broker.pages[session] = page
    try:
        await page.send_json({"session_id": session})
        async for message in page:
            if message.type != WSMsgType.TEXT:
                continue
            try:
                result = message.json()
            except (ValueError, RecursionError):
                continue
            if (isinstance(result, dict) and valid_id(result.get("command_id"))
                    and result.get("state") in ("completed", "rejected", "partial", "unconfirmed")):
                command_id = result["command_id"]
                ticket = broker.commands.get(command_id)
                if not ticket or ticket.session != session:
                    continue
                action = ticket.payload.get("action")
                if action != "workflow_get" and len(message.data.encode()) > MAX_MESSAGE:
                    result = {"state": "rejected", "error": "CANVAS_RESULT_TOO_LARGE"}
                if action == "workflow_list" and result["state"] == "completed":
                    try:
                        items = result.get("items")
                        limit = ticket.payload.get("limit", 50)
                        cursor = result.get("next_cursor")
                        if (not isinstance(items, list) or len(items) > limit or "next_cursor" not in result
                                or (cursor is not None and (not isinstance(cursor, str) or len(items) != limit
                                    or not items or not isinstance(items[-1], dict) or items[-1].get("path") != cursor))):
                            raise StorageError("WORKFLOW_LIST_INVALID")
                        if getattr(runtime, "workflow_root", None) is None:
                            raise StorageError("WORKFLOW_LIBRARY_UNAVAILABLE")
                        for item in items:
                            if not isinstance(item, dict):
                                raise StorageError("WORKFLOW_LIST_INVALID")
                            workflow_path(runtime, item.get("path"))
                    except StorageError as exc:
                        code = "WORKFLOW_LIBRARY_UNAVAILABLE" if exc.code == "WORKFLOW_LIBRARY_UNAVAILABLE" else "WORKFLOW_LIST_INVALID"
                        result = {"state": "rejected", "error": code}
                    except OSError:
                        logger.exception("Workflow list %s could not be checked", command_id)
                        result = {"state": "rejected", "error": "WORKFLOW_LIBRARY_UNAVAILABLE"}
                if ticket.payload.get("action") == "node_inspect" and result["state"] == "completed":
                    try:
                        result = await tuning.inspect(session, result)
                    except Exception:
                        logger.exception("Node inspection %s failed", command_id)
                        result = {"state": "rejected", "error": "INTERNAL_STORAGE_ERROR"}
                broker.finish(session, command_id, result)
    finally:
        broker.disconnect(session)
    return page


async def agent(request, *, runtime, broker, tuning, action):
    if (not direct_local_request(request, runtime) or request.headers.get("Origin") is not None
            or request.headers.get("Sec-Fetch-Site") is not None
            or request.headers.get("X-AstroPhoto-Agent") != "1"):
        return fail("UNAUTHORIZED_CANVAS_OPERATION", 403)
    identity = request.headers.get("X-AstroPhoto-Instance-ID")
    if identity and (runtime.storage is None or identity != runtime.storage.workspaces.instance_id):
        return fail("TARGET_INSTANCE_MISMATCH", 409)
    if action == "sessions":
        return web.json_response({"sessions": list(broker.pages)})
    if action == "receipt":
        command_id = request.match_info["id"]
        ticket = broker.commands.get(command_id)
        return broker.receipt(command_id, ticket) if ticket else fail("CANVAS_COMMAND_UNKNOWN", 404)
    if action == "output":
        output_id = request.match_info["id"]
        if not valid_id(output_id):
            return fail("INVALID_REQUEST")
        if runtime.storage is None:
            return fail("STORAGE_UNAVAILABLE", 503)
        try:
            path = await asyncio.to_thread(runtime.storage.library.resolve_output, output_id)
            size = (await asyncio.to_thread(path.stat)).st_size
        except StorageError as exc:
            return fail(exc.code, 404)
        except OSError:
            return fail("OUTPUT_UNAVAILABLE", 404)
        return web.json_response({"output_id": output_id, "path": str(path), "filename": path.name, "size": size})
    try:
        raw = await request.content.readexactly(request.content_length) if (
            request.content_length is not None and request.content_length <= MAX_WORKFLOW_MESSAGE
        ) else None
        body = json.loads(raw) if raw else None
    except (ValueError, RecursionError, asyncio.IncompleteReadError):
        body = None
    async def live(values):
        reply = await broker.dispatch(values["session_id"], {"action": "node_inspect",
            "target_id": values["target_id"], "node_id": values["node_id"]}, str(uuid4()))
        result = json.loads(reply.body)
        if result.get("state") != "completed":
            raise StorageError(result.get("error", "RESULT_UNCONFIRMED").get("code", "CANVAS_UNAVAILABLE")
                               if isinstance(result.get("error"), dict) else result.get("error", "RESULT_UNCONFIRMED"))
        return result

    if action == "node":
        operation = request.match_info["action"]
        required = {"session_id", "target_id", "node_id", "input_ref"}
        if (operation != "compare" or not isinstance(body, dict) or not required <= body.keys()
                or not body.keys() <= required | {"view"}
                or any(not valid_id(body[key]) for key in ("session_id", "target_id", "input_ref"))
                or type(body["node_id"]) is not int or body["node_id"] < 0
                or ("view" in body and not isinstance(body["view"], str))):
            return fail("INVALID_REQUEST")
        try:
            return web.json_response(await tuning.compare(body, live))
        except StorageError as exc:
            return fail(exc.code, 409)
        except OSError:
            return fail("SOURCE_UNAVAILABLE", 409)
    if not isinstance(body, dict) or set(body) != {"session_id", "command_id", "payload"}:
        return fail("INVALID_CANVAS_REQUEST")
    session, command_id, payload = body["session_id"], body["command_id"], body["payload"]
    if not valid_id(session) or not valid_id(command_id) or not isinstance(payload, dict):
        return fail("INVALID_CANVAS_REQUEST")
    if payload.get("action") not in (
        "inspect", "find", "apply", "node_search", "node_describe", "canvas_list_subgraphs", "canvas_open_subgraph",
        "workflow_list", "workflow_get", "workflow_new", "workflow_open", "workflow_save", "workflow_rename",
        "workflow_delete", "workflow_import", "workflow_run", "node_inspect",
    ):
        return fail("INVALID_CANVAS_REQUEST")
    if len(raw) > MAX_MESSAGE and payload["action"] != "workflow_import":
        return fail("CANVAS_REQUEST_TOO_LARGE", 413)
    if payload["action"].startswith("workflow_") and payload["action"] not in {"workflow_new", "workflow_run"}:
        try:
            if payload["action"] == "workflow_list":
                if (any(not isinstance(payload[key], str) or not 1 <= len(payload[key]) <= 240
                        for key in ("query", "cursor") if key in payload)
                        or ("limit" in payload and (type(payload["limit"]) is not int
                                                   or not 1 <= payload["limit"] <= 100))):
                    return fail("INVALID_CANVAS_REQUEST")
                if "folder" in payload:
                    workflow_path(runtime, payload["folder"], folder=True)
            else:
                workflow_path(runtime, payload.get("path"))
                if payload["action"] == "workflow_rename":
                    workflow_path(runtime, payload.get("new_path"))
        except (StorageError, OSError) as exc:
            return fail(getattr(exc, "code", "WORKFLOW_LIBRARY_UNAVAILABLE"))
    return await broker.dispatch(session, payload, command_id)


def canvas_routes(runtime):
    broker = CanvasBroker()
    tuning = NodeTuning(runtime)
    bound = partial(agent, runtime=runtime, broker=broker, tuning=tuning)
    return [
        ("GET", "/canvas/socket", partial(socket, runtime=runtime, broker=broker, tuning=tuning), 101),
        ("GET", "/canvas/sessions", partial(bound, action="sessions"), 200),
        ("POST", "/canvas/commands", partial(bound, action="command"), 200),
        ("GET", "/canvas/commands/{id}", partial(bound, action="receipt"), 200),
        ("POST", "/canvas/node/{action}", partial(bound, action="node"), 200),
        ("POST", "/canvas/workflows", partial(create_workflow, runtime=runtime), 200),
        ("GET", "/canvas/outputs/{id}", partial(bound, action="output"), 200),
    ]
