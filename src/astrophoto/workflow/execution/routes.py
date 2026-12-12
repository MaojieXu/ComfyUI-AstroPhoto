"""Publish one workflow execution contract to browsers and MCP clients."""

import logging
from functools import partial

from aiohttp import web
from pydantic import ValidationError

from ...api.contract import RouteSpec
from ...api.dispatch import note_native_response_failure
from ...api.security import authorize_library
from ...core.errors import FailureEvidence, StorageError
from ...host.queue import HostQueue, native_origin
from ..canvas.schemas import valid_id
from .schemas import StatusQuery
from .service import WorkflowExecution

logger = logging.getLogger(__name__)
ERROR_STATUSES = {
    "INVALID_REQUEST": 400,
    "UNAUTHORIZED_LIBRARY_OPERATION": 403,
    "WORKFLOW_REQUEST_UNKNOWN": 404,
    "ARTIFACT_NOT_FOUND": 404,
    "TARGET_INSTANCE_MISMATCH": 409,
    "INVALID_RESPONSE": 502,
    "STORAGE_NOT_OPEN": 503,
    "HOST_JOB_UNAVAILABLE": 503,
    "JOB_CANCEL_UNAVAILABLE": 503,
}


def _error(request: web.Request, code: str, evidence: FailureEvidence, message: str | None = None):
    note_native_response_failure(request, StorageError(code, diagnostic=evidence))
    body = {"error": {"code": code, "message": message or code}}
    return web.json_response(body, status=ERROR_STATUSES.get(code, 500), headers={"Cache-Control": "no-store"})


async def _handle(request, *, runtime, service, action):
    if not authorize_library(request, runtime):
        return _error(request, "UNAUTHORIZED_LIBRARY_OPERATION", FailureEvidence("authorize_workflow", "authorize"))
    storage = runtime.storage
    instance_id = storage.workspaces.instance_id if storage is not None else None
    identity = request.headers.get("X-AstroPhoto-Instance-ID")
    if identity is not None and identity != instance_id:
        return _error(request, "TARGET_INSTANCE_MISMATCH",
                      FailureEvidence("bind_workflow_storage", "runtime_binding_rejected"))
    try:
        if action == "status":
            if len(request.query) != len(set(request.query)):
                raise StorageError("INVALID_REQUEST")
            try:
                query = StatusQuery.model_validate(dict(request.query))
            except ValidationError as exc:
                raise StorageError("INVALID_REQUEST", "Supply exactly one task_id or request_id") from exc
        elif action == "cancel" and not valid_id(request.match_info["id"]):
            raise StorageError("INVALID_REQUEST")
        host = HostQueue(native_origin(request))
        try:
            if action == "status":
                body = await service.status(host, query, instance_id)
            elif action == "cancel":
                body = await service.cancel(host, request.match_info["id"], instance_id)
            else:
                body = await service.artifact(host, request.match_info["id"], storage)
        finally:
            await host.close()
    except StorageError as exc:
        fallback = {
            "INVALID_REQUEST": ("validate_workflow_request", "validate_input"),
            "WORKFLOW_REQUEST_UNKNOWN": ("resolve_workflow_job", "lookup_missing"),
            "ARTIFACT_NOT_FOUND": ("resolve_workflow_artifact", "lookup_missing"),
            "INVALID_RESPONSE": ("decode_workflow_response", "response_contract_invalid"),
            "STORAGE_NOT_OPEN": ("resolve_workflow_artifact", "storage_not_open"),
            "HOST_JOB_UNAVAILABLE": ("read_host_job", "host_job_interface_unavailable"),
            "JOB_CANCEL_UNAVAILABLE": ("cancel_host_job", "host_job_interface_unavailable"),
        }
        stage, reason = fallback.get(exc.code, (f"workflow_{action}", "handler_exception"))
        evidence = exc.diagnostic or FailureEvidence(stage, reason)
        if exc.code not in ERROR_STATUSES:
            logger.exception("Workflow execution request failed")
            note_native_response_failure(request, StorageError(exc.code, diagnostic=evidence))
            return web.json_response({"error": {"code": "INTERNAL_STORAGE_ERROR", "message": "INTERNAL_STORAGE_ERROR"}},
                                     status=500, headers={"Cache-Control": "no-store"})
        return _error(request, exc.code, evidence, str(exc))
    return web.json_response(body, headers={"Cache-Control": "no-store"})


def workflow_routes(runtime, canvas):
    execution = getattr(runtime, "workflow_execution", None)
    if execution is None:
        execution = runtime.workflow_execution = WorkflowExecution(canvas)
    dispatch = partial(_handle, runtime=runtime, service=execution)
    policy = {"group": "workflow", "auth": "library", "typed": False, "native": True, "requires_storage": False}
    return [
        RouteSpec("GET", "/workflow/status", partial(dispatch, action="status"), **policy),
        RouteSpec("POST", "/workflow/jobs/{id}/cancel", partial(dispatch, action="cancel"), **policy),
        RouteSpec("GET", "/workflow/artifacts/{id}", partial(dispatch, action="artifact"), **policy),
    ]
