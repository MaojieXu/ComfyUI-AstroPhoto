"""Expose the browser canvas bridge and Agent command endpoints."""

import asyncio
import json
import logging
import re
from functools import partial
from uuid import uuid4

from aiohttp import web
from pydantic import ValidationError

from ...api.contract import RouteSpec
from ...api.dispatch import note_native_response_failure
from ...api.security import authorize_storage_operation, direct_local_request
from ...core.errors import FailureEvidence, StorageError
from ...host.canvas_bridge import CanvasBridge
from ...host.workflow_files import create_workflow_file
from ...system.runlog import record, record_background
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


def fail(request: web.Request, error: str | StorageError, status: int, stage: str, reason: str) -> web.Response:
    code = error.code if isinstance(error, StorageError) else error
    evidence = error.diagnostic if isinstance(error, StorageError) else None
    note_native_response_failure(request, StorageError(code, diagnostic=evidence or FailureEvidence(stage, reason)))
    result = {"code": code}
    if code == "CANVAS_REFRESH_REQUIRED":
        result["message"] = "Refresh the selected ComfyUI page before searching, describing, or adding nodes."
    return web.json_response({"error": result}, status=status)


async def create_workflow(request, *, runtime):
    if not authorize_storage_operation(request, runtime):
        return fail(request, "UNAUTHORIZED_CANVAS_OPERATION", 403, "authorize_canvas", "authorize")
    if request.content_length is None or request.content_length > MAX_WORKFLOW_MESSAGE:
        return fail(request, "CANVAS_REQUEST_TOO_LARGE", 413, "read_canvas_request", "canvas_message_too_large")
    try:
        body = CreateWorkflow.model_validate(await request.json())
    except (ValueError, UnicodeError, RecursionError):
        return fail(request, "INVALID_CANVAS_REQUEST", 400, "validate_canvas_request", "validate_input")
    try:
        content = body.content.encode("utf-8")
    except UnicodeError:
        return fail(request, "INVALID_CANVAS_REQUEST", 400, "validate_canvas_request", "validate_input")
    try:
        await asyncio.to_thread(create_workflow_file, runtime, body.path, content)
    except FileExistsError:
        return fail(request, "WORKFLOW_EXISTS", 409, "publish_workflow_file", "duplicate_resource")
    except StorageError as exc:
        return fail(request, exc, 400, "validate_workflow_path", "validate_input")
    except OSError:
        logger.exception("Workflow file publication failed")
        return fail(request, "WORKFLOW_WRITE_FAILED", 500, "publish_workflow_file", "write_failed")
    except Exception:
        logger.exception("Workflow file publication failed unexpectedly")
        return fail(request, "INTERNAL_STORAGE_ERROR", 500, "publish_workflow_file", "handler_exception")
    return web.json_response({"created": True})


async def socket(request, *, runtime, broker, tuning):
    if not request.headers.get("Origin") or not direct_local_request(request, runtime):
        return fail(request, "UNAUTHORIZED_CANVAS_OPERATION", 403, "authorize_canvas", "authorize")
    if len(broker.bridge.pages) >= 16:
        return fail(request, "CANVAS_BUSY", 503, "connect_canvas", "canvas_connection_limit")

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
        evidence = None
        if action != "workflow_get" and size > MAX_MESSAGE:
            result = {"state": "rejected", "error": "CANVAS_RESULT_TOO_LARGE"}
            evidence = FailureEvidence("read_canvas_reply", "canvas_message_too_large")
        if action == "workflow_list" and result["state"] == "completed":
            try:
                validate_workflow_listing(runtime, ticket.payload, result)
            except StorageError as exc:
                result = {"state": "rejected", "error": exc.code}
                evidence = exc.diagnostic or FailureEvidence("validate_workflow_listing", "response_contract_invalid")
            except OSError:
                logger.exception("Workflow list %s could not be checked", command_id)
                result = {"state": "rejected", "error": "WORKFLOW_LIBRARY_UNAVAILABLE"}
                evidence = FailureEvidence("validate_workflow_listing", "read_failed")
        if action == "node_inspect" and result["state"] == "completed":
            try:
                result = await tuning.inspect(session, result)
            except StorageError as exc:
                result = {"state": "rejected", "error": exc.code}
                evidence = exc.diagnostic or FailureEvidence("inspect_canvas_node", "read_failed")
            except Exception:
                logger.exception("Node inspection %s failed", command_id)
                result = {"state": "rejected", "error": "INTERNAL_STORAGE_ERROR"}
                evidence = FailureEvidence("inspect_canvas_node", "handler_exception")
        if result["state"] in {"rejected", "partial", "unconfirmed"}:
            code = result.get("error")
            if isinstance(code, dict):
                code = code.get("code")
            if not isinstance(code, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", code):
                code = "INVALID_RESPONSE"
            observed = evidence or FailureEvidence("apply_canvas_command", "canvas_receipt_rejected")
            request_id = result.get("request_id")
            correlated = evidence is None and valid_id(request_id)
            record("canvas.command", "observed", outcome=result["state"], error_code=code,
                   stage=observed.stage, reason_code=observed.reason_code,
                   failure_role="propagated" if correlated else "primary",
                   request_id=request_id if correlated else None, source="host.api",
                   attrs={"command_id": command_id})
            if evidence is not None:
                result.setdefault("stage", evidence.stage)
                result.setdefault("reason_code", evidence.reason_code)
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
        reason = "storage_not_open" if exc.code == "STORAGE_NOT_OPEN" else "state_conflict"
        error = StorageError(exc.code,
                             diagnostic=exc.diagnostic or FailureEvidence("sync_canvas_cache", reason))
    except OSError:
        logger.exception("Could not synchronize cache for canvas session %s", session)
        error = StorageError("INTERNAL_STORAGE_ERROR", diagnostic=FailureEvidence("sync_canvas_cache", "write_failed"))
    record_background("canvas.cache_sync", session, "host.storage", error)
    result = {"revision": snapshot.revision, "error": error.code if error else None}
    if error is not None and error.diagnostic is not None:
        result.update(stage=error.diagnostic.stage, reason_code=error.diagnostic.reason_code)
    await page.send_json({"cache_result": result})


async def agent(request, *, runtime, broker, tuning, action):
    if (not direct_local_request(request, runtime) or request.headers.get("Origin") is not None
            or request.headers.get("Sec-Fetch-Site") is not None
            or request.headers.get("X-AstroPhoto-Agent") != "1"):
        return fail(request, "UNAUTHORIZED_CANVAS_OPERATION", 403, "authorize_canvas", "authorize")
    identity = request.headers.get("X-AstroPhoto-Instance-ID")
    if identity and (runtime.storage is None or identity != runtime.storage.workspaces.instance_id):
        return fail(request, "TARGET_INSTANCE_MISMATCH", 409, "bind_canvas_storage", "runtime_binding_rejected")
    if action == "sessions":
        return web.json_response({"sessions": list(broker.bridge.pages)})
    if action == "receipt":
        command_id = request.match_info["id"]
        ticket = broker.commands.get(command_id)
        return web.json_response(broker.receipt(command_id, ticket)) if ticket else fail(
            request, "CANVAS_COMMAND_UNKNOWN", 404, "resolve_canvas_command", "lookup_missing")
    if action == "output":
        output_id = request.match_info["id"]
        if not valid_id(output_id):
            return fail(request, "INVALID_REQUEST", 400, "validate_canvas_request", "validate_input")
        if runtime.storage is None:
            return fail(request, "STORAGE_UNAVAILABLE", 503, "resolve_canvas_output", "storage_not_open")
        try:
            result = await asyncio.to_thread(registered_output, runtime.storage.library, output_id)
        except StorageError as exc:
            return fail(request, exc, 404, "resolve_canvas_output", "lookup_missing")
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
            return fail(request, "INVALID_REQUEST", 400, "validate_canvas_request", "validate_input")
        try:
            comparison = CompareInput.model_validate(body)
        except ValidationError:
            return fail(request, "INVALID_REQUEST", 400, "validate_canvas_request", "validate_input")
        try:
            return web.json_response(await tuning.compare(comparison.model_dump(), live))
        except StorageError as exc:
            return fail(request, exc, 409, "compare_canvas_inputs", "canvas_comparison_rejected")
        except OSError:
            return fail(request, "SOURCE_UNAVAILABLE", 409, "compare_canvas_inputs", "read_failed")
    try:
        command = CanvasEnvelope.model_validate(body)
    except ValidationError:
        return fail(request, "INVALID_CANVAS_REQUEST", 400, "validate_canvas_request", "validate_input")
    payload = command.payload.model_dump()
    if len(raw) > MAX_MESSAGE and command.payload.action != "workflow_import":
        return fail(request, "CANVAS_REQUEST_TOO_LARGE", 413, "read_canvas_request", "canvas_message_too_large")
    try:
        validate_workflow_command(runtime, payload)
    except StorageError as exc:
        return fail(request, exc, 400, "validate_workflow_path", "validate_input")
    except OSError:
        return fail(request, "WORKFLOW_LIBRARY_UNAVAILABLE", 400, "resolve_workflow_library", "read_failed")
    try:
        return web.json_response(await broker.dispatch(command.session_id, payload, command.command_id))
    except CanvasError as exc:
        return fail(request, exc.code, exc.status, "dispatch_canvas_command", "canvas_dispatch_rejected")


def canvas_routes(runtime):
    broker = CanvasBroker(CanvasBridge())
    tuning = NodeTuning(runtime)
    bound = partial(agent, runtime=runtime, broker=broker, tuning=tuning)
    policy = {"group": "canvas", "auth": "canvas", "typed": False, "native": True, "requires_storage": False}
    return [
        RouteSpec("GET", "/canvas/socket", partial(socket, runtime=runtime, broker=broker, tuning=tuning), 101,
                  quiet=True, **policy),
        RouteSpec("GET", "/canvas/sessions", partial(bound, action="sessions"), **policy),
        RouteSpec("POST", "/canvas/commands", partial(bound, action="command"), **policy),
        RouteSpec("GET", "/canvas/commands/{id}", partial(bound, action="receipt"), **policy),
        RouteSpec("POST", "/canvas/node/{action}", partial(bound, action="node"), **policy),
        RouteSpec("POST", "/canvas/workflows", partial(create_workflow, runtime=runtime), **policy),
        RouteSpec("GET", "/canvas/outputs/{id}", partial(bound, action="output"), **policy),
        *workflow_routes(runtime, broker),
    ]
