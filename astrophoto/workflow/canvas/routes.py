"""Expose the browser canvas bridge and Agent command endpoints."""

import asyncio
import json
import logging
from functools import partial
from uuid import uuid4

from aiohttp import web
from pydantic import ValidationError

from ...api.contract import RouteSpec
from ...api.security import authorize_storage_operation, direct_local_request
from ...core.errors import StorageError
from ...host.canvas_bridge import CanvasBridge
from ...host.workflow_files import create_workflow_file
from ..execution.artifacts import registered_output
from ..execution.routes import workflow_routes
from ..preview import cache_sync
from ..preview.inspection import NodeTuning
from ..preview.schemas import CompareInput
from .schemas import CanvasEnvelope, CanvasReceipt, CreateWorkflow, valid_id
from .service import CanvasBroker, CanvasError
from .workflows import validate_workflow_command, validate_workflow_listing

MAX_MESSAGE = 256 * 1024
MAX_WORKFLOW_MESSAGE = 4 * 1024 * 1024
logger = logging.getLogger(__name__)


def fail(code, status=400):
    return web.json_response({"error": {"code": code}}, status=status)


async def create_workflow(request, *, runtime):
    if not authorize_storage_operation(request, runtime):
        return fail("UNAUTHORIZED_CANVAS_OPERATION", 403)
    if request.content_length is None or request.content_length > MAX_WORKFLOW_MESSAGE:
        return fail("CANVAS_REQUEST_TOO_LARGE", 413)
    try:
        body = CreateWorkflow.model_validate(await request.json())
    except (ValueError, UnicodeError, RecursionError):
        return fail("INVALID_CANVAS_REQUEST")
    try:
        content = body.content.encode("utf-8")
    except UnicodeError:
        return fail("INVALID_CANVAS_REQUEST")
    try:
        await asyncio.to_thread(create_workflow_file, runtime, body.path, content)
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


async def socket(request, *, runtime, broker, tuning):
    if not request.headers.get("Origin") or not direct_local_request(request, runtime):
        return fail("UNAUTHORIZED_CANVAS_OPERATION", 403)
    if len(broker.bridge.pages) >= 16:
        return fail("CANVAS_BUSY", 503)

    async def on_reply(session, result, size):
        if isinstance(result, dict) and "cache_snapshot" in result:
            await reconcile_cache(runtime, broker.bridge.pages[session], session, result["cache_snapshot"], size)
            return
        try:
            receipt = CanvasReceipt.model_validate(result)
        except ValidationError:
            return
        command_id = receipt.command_id
        ticket = broker.commands.get(command_id)
        if not ticket or ticket.session != session or ticket.result.done():
            return

        action = ticket.payload["action"]
        if action != "workflow_get" and size > MAX_MESSAGE:
            result = {"state": "rejected", "error": "CANVAS_RESULT_TOO_LARGE"}
        if action == "workflow_list" and result["state"] == "completed":
            try:
                validate_workflow_listing(runtime, ticket.payload, result)
            except StorageError as exc:
                result = {"state": "rejected", "error": exc.code}
            except OSError:
                logger.exception("Workflow list %s could not be checked", command_id)
                result = {"state": "rejected", "error": "WORKFLOW_LIBRARY_UNAVAILABLE"}
        if action == "node_inspect" and result["state"] == "completed":
            try:
                result = await tuning.inspect(session, result)
            except Exception:
                logger.exception("Node inspection %s failed", command_id)
                result = {"state": "rejected", "error": "INTERNAL_STORAGE_ERROR"}
        broker.finish(session, command_id, result)

    async def disconnected(session):
        broker.disconnect(session)
        mcp = getattr(runtime, "mcp", None)
        connections = getattr(mcp, "connections", None)
        if connections is not None:
            connections.forget_canvas(session)
        try:
            await asyncio.to_thread(cache_sync.close, runtime, session)
        except (OSError, StorageError):
            logger.exception("Could not retire cache for canvas session %s", session)

    return await broker.bridge.connect(request, on_reply, disconnected, max_message=MAX_WORKFLOW_MESSAGE)


async def reconcile_cache(runtime, page, session: str, value, size: int) -> None:
    if size > MAX_MESSAGE:
        await page.send_json({"cache_result": {"error": "CANVAS_REQUEST_TOO_LARGE"}})
        return
    try:
        snapshot = cache_sync.OpenTabs.model_validate(value)
    except ValidationError:
        await page.send_json({"cache_result": {"error": "INVALID_REQUEST"}})
        return
    error = None
    try:
        await asyncio.to_thread(cache_sync.sync, runtime, session, snapshot)
    except StorageError as exc:
        error = exc.code
    except OSError:
        logger.exception("Could not synchronize cache for canvas session %s", session)
        error = "INTERNAL_STORAGE_ERROR"
    await page.send_json({"cache_result": {"revision": snapshot.revision, "error": error}})


async def agent(request, *, runtime, broker, tuning, action):
    if (not direct_local_request(request, runtime) or request.headers.get("Origin") is not None
            or request.headers.get("Sec-Fetch-Site") is not None
            or request.headers.get("X-AstroPhoto-Agent") != "1"):
        return fail("UNAUTHORIZED_CANVAS_OPERATION", 403)
    identity = request.headers.get("X-AstroPhoto-Instance-ID")
    if identity and (runtime.storage is None or identity != runtime.storage.workspaces.instance_id):
        return fail("TARGET_INSTANCE_MISMATCH", 409)
    if action == "sessions":
        return web.json_response({"sessions": list(broker.bridge.pages)})
    if action == "receipt":
        command_id = request.match_info["id"]
        ticket = broker.commands.get(command_id)
        return web.json_response(broker.receipt(command_id, ticket)) if ticket else fail("CANVAS_COMMAND_UNKNOWN", 404)
    if action == "output":
        output_id = request.match_info["id"]
        if not valid_id(output_id):
            return fail("INVALID_REQUEST")
        if runtime.storage is None:
            return fail("STORAGE_UNAVAILABLE", 503)
        try:
            result = await asyncio.to_thread(registered_output, runtime.storage.library, output_id)
        except StorageError as exc:
            return fail(exc.code, 404)
        return web.json_response(result)
    try:
        raw = await request.content.readexactly(request.content_length) if (
            request.content_length is not None and request.content_length <= MAX_WORKFLOW_MESSAGE
        ) else None
        body = json.loads(raw) if raw else None
    except (ValueError, RecursionError, asyncio.IncompleteReadError):
        body = None

    async def live(values):
        try:
            result = await broker.dispatch(values["session_id"], {
                "action": "node_inspect", "target_id": values["target_id"], "node_id": values["node_id"],
            }, str(uuid4()))
        except CanvasError as exc:
            raise StorageError(exc.code) from exc
        if result["state"] != "completed":
            error = result.get("error", "RESULT_UNCONFIRMED")
            raise StorageError(error.get("code", "CANVAS_UNAVAILABLE") if isinstance(error, dict) else error)
        return result

    if action == "node":
        if request.match_info["action"] != "compare":
            return fail("INVALID_REQUEST")
        try:
            comparison = CompareInput.model_validate(body)
        except ValidationError:
            return fail("INVALID_REQUEST")
        try:
            return web.json_response(await tuning.compare(comparison.model_dump(), live))
        except StorageError as exc:
            return fail(exc.code, 409)
        except OSError:
            return fail("SOURCE_UNAVAILABLE", 409)
    try:
        command = CanvasEnvelope.model_validate(body)
    except ValidationError:
        return fail("INVALID_CANVAS_REQUEST")
    payload = command.payload.model_dump()
    if len(raw) > MAX_MESSAGE and command.payload.action != "workflow_import":
        return fail("CANVAS_REQUEST_TOO_LARGE", 413)
    try:
        validate_workflow_command(runtime, payload)
    except StorageError as exc:
        return fail(exc.code)
    except OSError:
        return fail("WORKFLOW_LIBRARY_UNAVAILABLE")
    try:
        return web.json_response(await broker.dispatch(command.session_id, payload, command.command_id))
    except CanvasError as exc:
        return fail(exc.code, exc.status)


def canvas_routes(runtime):
    broker = CanvasBroker(CanvasBridge())
    tuning = NodeTuning(runtime)
    bound = partial(agent, runtime=runtime, broker=broker, tuning=tuning)
    policy = {"group": "canvas", "auth": "canvas", "typed": False, "native": True, "requires_storage": False}
    return [
        RouteSpec("GET", "/canvas/socket", partial(socket, runtime=runtime, broker=broker, tuning=tuning), 101, **policy),
        RouteSpec("GET", "/canvas/sessions", partial(bound, action="sessions"), **policy),
        RouteSpec("POST", "/canvas/commands", partial(bound, action="command"), **policy),
        RouteSpec("GET", "/canvas/commands/{id}", partial(bound, action="receipt"), **policy),
        RouteSpec("POST", "/canvas/node/{action}", partial(bound, action="node"), **policy),
        RouteSpec("POST", "/canvas/workflows", partial(create_workflow, runtime=runtime), **policy),
        RouteSpec("GET", "/canvas/outputs/{id}", partial(bound, action="output"), **policy),
        *workflow_routes(runtime, broker),
    ]
