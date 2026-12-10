"""Bind the host's route declaration to aiohttp's request and response boundary."""

import asyncio
import errno
import json
import logging
import math
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from time import monotonic
from uuid import uuid4

from aiohttp import web
from filelock import Timeout
from sqlalchemy.exc import OperationalError

from ..core.error_catalog import spec_for
from ..core.errors import FailureEvidence, StorageError
from ..system.log_events import SLOW_QUERY_MS
from ..system.runlog import Correlation, context, new_trace_id, record, record_background
from .contract import RouteSpec
from .errors import storage_error_response
from .security import REQUEST_POLICIES, direct_local_request, is_agent

logger = logging.getLogger(__name__)
_ECHO_RUNTIME = web.RequestKey("astrophoto_runtime_echo", bool)
_NATIVE_FAILURE = web.RequestKey("astrophoto_native_failure", tuple)
_NATIVE_RESPONSE_FAILURE = web.RequestKey("astrophoto_native_response_failure", StorageError)
_HTTP_POLL = web.RequestKey("astrophoto_http_poll", bool)


@dataclass
class _Receipt:
    request_id: str
    error: str | None = None
    stage: str | None = None
    reason: str | None = None
    operation_id: str | None = None
    recorded: bool = False
    started: float = 0.0
    configuration: dict = field(default_factory=dict)


def _configuration_fields(spec, call):
    """Project validated configuration inputs to safe request log fields."""
    route = (spec.method, spec.path)
    if route == ("POST", "/storage/locations"):
        return {"action": "location_add"}
    if route == ("DELETE", "/storage/locations/{id}"):
        return {"action": "location_remove", "location_id": call.path.id}
    if route == ("PATCH", "/storage/locations/{id}"):
        fields = call.body.model_fields_set
        return {"action": "location_update", "location_id": call.path.id,
                "change_name": "name" in fields, "change_enabled": "enabled" in fields,
                "change_default": "default" in fields}
    if route == ("PUT", "/storage/location-policy"):
        intent = call.body.intent
        if intent and intent.kind == "reorder":
            order = call.body.order
            return {"action": "location_reorder", "submitted_order": order[:32],
                    "order_count": len(order), "order_truncated": len(order) > 32}
        if intent and intent.kind == "quota":
            quota = call.body.quotas[intent.location_id]
            return {"action": "location_quota_update", "location_id": intent.location_id,
                    "submitted_quota_bytes": quota, "quota_removed": quota is None}
        return {"action": "location_policy_update"}
    if route == ("PATCH", "/storage/settings") and "cache" in call.body.model_fields_set:
        value = call.body.cache.max_size_gb
        attrs = {"action": "cache_limit_update"}
        if 0 <= value <= 100000 and math.isfinite(value):
            attrs["submitted_cache_limit_gib"] = value
        return attrs
    if route == ("PUT", "/previews/settings"):
        return {"action": "preview_settings_update", "submitted_factor": call.body.default_factor,
                "submitted_width_px": call.body.canvas.width, "submitted_height_px": call.body.canvas.max_height}
    return {}


def _evidence_for(exc: StorageError) -> FailureEvidence:
    if exc.diagnostic is not None:
        return exc.diagnostic
    if exc.code == "STORAGE_NOT_OPEN":
        return FailureEvidence("require_storage", "storage_not_open")
    if exc.code == "TARGET_INSTANCE_MISMATCH":
        return FailureEvidence("authorize_runtime_binding", "runtime_binding_rejected")
    category = spec_for(exc.code).category
    if category == "denied":
        return FailureEvidence("authorize", "authorize")
    if category in {"input", "not_found"}:
        return FailureEvidence("validate_input", "validate_input")
    if category == "conflict":
        return FailureEvidence("apply_change", "handler_exception")
    if category == "busy":
        return FailureEvidence("apply_change", "state_conflict")
    return FailureEvidence("dispatch_handler", "handler_exception")


def _equipment_action(spec: RouteSpec, request: web.Request) -> str:
    """Name the operation without storing user-entered search terms."""
    entity = "group" if spec.path.startswith("/optical-trains") else "device"
    if "/presets" in spec.path:
        entity = "preset"
    if spec.path.endswith("/deletion-impact"):
        return f"{entity}_deletion_impact"
    if spec.path.endswith("/resolve"):
        return f"{entity}_resolve"
    if spec.path.endswith("/by-name/update"):
        return f"{entity}_update"
    if spec.method == "GET":
        action = "search" if request.query.get("q") or request.query.get("exact_name") else (
            "detail" if spec.path.endswith("}") else "list")
    else:
        action = {"POST": "create", "PATCH": "update", "DELETE": "delete"}[spec.method]
    return f"{entity}_{action}"


def _outcome_for(code: str) -> str:
    category = spec_for(code).category
    if category == "denied":
        return "denied"
    if category in {"input", "not_found", "conflict", "too_large", "limit", "rate", "external"}:
        return "rejected"
    return "failed"


def observe(runtime, spec, dispatch):
    log = getattr(runtime, "runlog", None)

    async def wrapped(request):
        equipment = spec.group == "equipment"
        # The client repeats typed GET reads and header-marked polls on its own; user actions run once.
        request[_HTTP_POLL] = not equipment and ("X-AstroPhoto-Background" in request.headers
                                                or (spec.method == "GET" and not spec.native))
        receipt = _Receipt(str(uuid4()), started=monotonic())
        if equipment:
            receipt.configuration["action"] = _equipment_action(spec, request)
        if log is None:
            response = await dispatch(request, receipt)
            if not response.prepared:
                response.headers["X-Request-ID"] = receipt.request_id
            return response
        correlation = Correlation(
            log.runtime_id,
            initiator="agent" if is_agent(request) else "user",
            trace_id=new_trace_id(request.headers.get("traceparent")),
            request_id=receipt.request_id,
        )
        outcome = "failed"
        with context(log, correlation):
            quiet = spec.quiet or request.get(_HTTP_POLL)
            try:
                response = await dispatch(request, receipt)
                if not response.prepared:
                    response.headers["X-Request-ID"] = receipt.request_id
                outcome = ("denied" if response.status in {401, 403} else
                           "failed" if response.status >= 400 else "succeeded")
                if receipt.error is not None and response.status < 400:
                    outcome = "denied"
                if outcome == "succeeded" and request.get(_HTTP_POLL):
                    record_background("http.poll", spec.path, "host.api", None,
                                      attrs={"http_status": response.status})
                return response
            except asyncio.CancelledError:
                outcome = "cancelled"
                raise
            finally:
                elapsed = (monotonic() - receipt.started) * 1000
                asset_query = spec.group in {"assets", "catalog", "library", "direct-import"} and (
                    spec.method == "GET" or spec.quiet or receipt.configuration.get("action") == "calibration_compare")
                quiet = quiet or asset_query
                threshold_ms = SLOW_QUERY_MS if spec.method == "GET" or asset_query else 1_000
                keep = not quiet or outcome != "succeeded" or elapsed >= threshold_ms
                if (equipment or spec.business_result_logged) and outcome == "succeeded":
                    keep = False
                status = getattr(locals().get("response"), "status", None)
                # The handshake has its own result. Time spent connected is not HTTP latency.
                task_accepted = status == 202 and receipt.operation_id is not None
                if keep and not receipt.recorded and status != 101 and not task_accepted:
                    if outcome == "succeeded":
                        record("http.request", "finished", outcome="accepted" if status == 202 else "succeeded",
                               duration_ms=elapsed,
                               source="host.api", attrs={
                                   "method": spec.method, "route": spec.path, "http_status": status, **receipt.configuration,
                                   **({"threshold_ms": threshold_ms} if elapsed >= threshold_ms and quiet else {})})
                    elif outcome == "cancelled":
                        record("http.request", "finished", outcome="cancelled",
                               stage="dispatch_handler", reason_code="operation_cancelled",
                               duration_ms=elapsed, source="host.api", attrs={
                                   "method": spec.method, "route": spec.path, "http_status": status, **receipt.configuration})
                    else:
                        code = receipt.error or "INTERNAL_STORAGE_ERROR"
                        record("http.request", "finished", outcome=_outcome_for(code),
                               stage=receipt.stage or "dispatch_handler",
                               reason_code=receipt.reason or "handler_exception",
                               error_code=code, failure_role="primary",
                               duration_ms=elapsed, source="host.api", attrs={
                                   "method": spec.method, "route": spec.path, "http_status": status, **receipt.configuration})

    return wrapped


def note_native_failure(request, code, stage, reason):
    """Let a native route name the real failure it is about to return."""
    request[_NATIVE_FAILURE] = (code, stage, reason)


def note_native_response_failure(request: web.Request, error: StorageError) -> None:
    """Pass evidence from a native failure without replacing its response."""
    request[_NATIVE_RESPONSE_FAILURE] = error


def _set_native_failure_headers(response: web.Response, error: str, evidence: FailureEvidence) -> None:
    """Publish the known failure evidence on a native response that carries none."""
    response.headers["X-AstroPhoto-Error-Code"] = error
    response.headers["X-AstroPhoto-Failure-Stage"] = evidence.stage
    response.headers["X-AstroPhoto-Failure-Reason"] = evidence.reason_code


def native_handler(runtime, spec):
    async def dispatch(request, receipt):
        runtime_headers = request.headers.getall("X-AstroPhoto-Runtime-ID", [])
        if runtime_headers and (len(runtime_headers) != 1 or runtime_headers[0] != runtime.runtime_instance_id):
            receipt.error = "TARGET_INSTANCE_MISMATCH"
            evidence = _evidence_for(StorageError(receipt.error))
            receipt.stage, receipt.reason = evidence.stage, evidence.reason_code
            response = storage_error_response(StorageError(receipt.error), receipt.request_id, evidence=evidence)
            _set_native_failure_headers(response, receipt.error, evidence)
            return response
        response = await spec.action(request)
        if response.status >= 400 and (error := request.get(_NATIVE_RESPONSE_FAILURE)) is not None:
            evidence = _evidence_for(error)
            receipt.error, receipt.stage, receipt.reason = error.code, evidence.stage, evidence.reason_code
            outcome = ("denied" if response.status in {401, 403} else
                       "failed" if response.status >= 500 else _outcome_for(error.code))
            record(
                "http.request", "finished", outcome=outcome, stage=evidence.stage,
                reason_code=evidence.reason_code, error_code=error.code, failure_role="primary",
                duration_ms=(monotonic() - receipt.started) * 1000, source="host.api",
                attrs={"method": spec.method, "route": spec.path, "http_status": response.status})
            receipt.recorded = True
            if not response.prepared:
                _set_native_failure_headers(response, error.code, evidence)
        if note := request.get(_NATIVE_FAILURE):
            code, stage, reason = note
            receipt.error, receipt.stage, receipt.reason = code, stage, reason
            status = spec_for(code).http_status
            record(
                "http.request", "finished", outcome=_outcome_for(code), stage=stage,
                reason_code=reason, error_code=code, failure_role="primary",
                duration_ms=(monotonic() - receipt.started) * 1000, source="host.api",
                attrs={"method": spec.method, "route": spec.path, "http_status": status})
            receipt.recorded = True
            response = storage_error_response(StorageError(code), receipt.request_id,
                                              evidence=FailureEvidence(stage, reason))
        if (runtime_headers and direct_local_request(request, runtime) and response.status != 403
                and not response.prepared):
            response.headers["X-AstroPhoto-Runtime-ID"] = runtime.runtime_instance_id
        if (response.status >= 400 and not response.prepared
                and "X-Request-ID" not in response.headers):
            response.headers["X-Request-ID"] = receipt.request_id
        return response

    return observe(runtime, spec, dispatch)


async def _read_json_bytes(request, limit):
    if not request.can_read_body:
        return None
    if request.content_type != "application/json":
        raise StorageError("INVALID_REQUEST", "Expected an application/json request body",
                           details={"location": "body", "validation_type": "content_type"})
    if (request.content_length or 0) > limit:
        raise StorageError("INVALID_REQUEST", "Request body exceeds the route size limit",
                           details={"location": "body", "validation_type": "body_too_large"})
    data = bytearray()
    async for chunk in request.content.iter_chunked(8192):
        if len(data) + len(chunk) > limit:
            raise StorageError("INVALID_REQUEST", "Request body exceeds the route size limit",
                               details={"location": "body", "validation_type": "body_too_large"})
        data.extend(chunk)
    return bytes(data)


def _json_payload(data, *, required):
    if data is None:
        if required:
            raise StorageError("INVALID_REQUEST", "Required JSON body is missing",
                               details={"location": "body", "validation_type": "missing"})
        return {}
    if not data.strip():
        if required:
            raise StorageError("INVALID_REQUEST", "Required JSON body is empty",
                               details={"location": "body", "validation_type": "missing"})
        return {}
    try:
        return json.loads(data)
    except (ValueError, RecursionError) as exc:
        raise StorageError("INVALID_REQUEST", "The request body is not valid JSON",
                           details={"location": "body", "validation_type": "invalid_json"},
                           diagnostic=FailureEvidence("validate_input", "validate_input")) from exc


def handler(runtime, spec: RouteSpec):
    authorize, unauthorized_code = REQUEST_POLICIES[spec.auth]

    def respond(exc, receipt, *, background=False, log_message=None):
        receipt.error = exc.code
        evidence = _evidence_for(exc)
        status = spec.invalid_request_status if exc.code == "INVALID_REQUEST" else spec_for(exc.code).http_status
        if background and exc.code == "STORAGE_NOT_OPEN":
            record_background("http.poll", spec.path, "host.api",
                              StorageError(exc.code, diagnostic=evidence),
                              attrs={"route": spec.path, "http_status": status})
            receipt.recorded = True
            return storage_error_response(exc, receipt.request_id,
                                          invalid_request_status=spec.invalid_request_status, evidence=evidence)
        elapsed = (monotonic() - receipt.started) * 1000
        validation = exc.details if exc.code == "INVALID_REQUEST" and isinstance(exc.details, dict) else {}
        if exc.code == "EQUIPMENT_VALIDATION_FAILED" and evidence.stage == "validate_input":
            fields = (exc.details or {}).get("fields", {})
            if fields:
                field, reason = next(iter(fields.items()))
                validation = {"field": field if reason != "unknown_field" else None,
                              "validation_type": reason,
                              "location": "query" if spec.method == "GET" else None}
        written = record(
            "http.request", "finished", outcome=_outcome_for(exc.code),
            stage=evidence.stage, reason_code=evidence.reason_code, error_code=exc.code,
            failure_role="primary", duration_ms=elapsed, source="host.api",
            attrs={"method": spec.method, "route": spec.path, "http_status": status, **receipt.configuration,
                   "validation_location": validation.get("location"), "validation_field": validation.get("field"),
                   "validation_type": validation.get("validation_type")},
        )
        receipt.recorded = True
        if not written and log_message:
            logger.exception(log_message, receipt.request_id)
        return storage_error_response(exc, receipt.request_id,
                                      invalid_request_status=spec.invalid_request_status,
                                      evidence=evidence)

    def caller(request):
        agent = is_agent(request)
        if ((spec.caller is not None and spec.caller != ("agent" if agent else "browser"))
                or (spec.auth == "direct" and "Authorization" in request.headers)):
            raise StorageError(unauthorized_code)
        return agent

    def success(result, receipt):
        if isinstance(result, web.Response):
            if not result.prepared:
                result.headers.setdefault("X-Request-ID", receipt.request_id)
            return result
        if spec.status == 204:
            return web.Response(status=204, headers={"Cache-Control": "no-store"})
        if "operation_id" in result:
            receipt.operation_id = result["operation_id"]
        return web.json_response(
            {**result, "request_id": receipt.request_id},
            status=spec.status_from_result(result) if spec.status_from_result else spec.status,
            headers={"Cache-Control": "no-store"})

    def check_instance(request, service):
        expected = request.headers.get("X-AstroPhoto-Instance-ID")
        if expected is not None and (service is None or expected != service.workspaces.instance_id):
            raise StorageError("TARGET_INSTANCE_MISMATCH",
                               diagnostic=FailureEvidence("check_instance", "workspace_identity_mismatch"))

    @contextmanager
    def storage_scope(request):
        if spec.instance_scope == "runtime":
            yield None
            return
        if not spec.requires_storage:
            service = runtime.storage
            check_instance(request, service)
            yield service
            return
        with runtime.lifecycle.storage_request() as service:
            if service is None:
                raise StorageError(runtime.storage_error or "STORAGE_NOT_OPEN")
            check_instance(request, service)
            yield service

    def dispatch_json(request, data, receipt, agent):
        with storage_scope(request) as service:
            payload = _json_payload(data, required=spec.body_required)
            if spec.typed:
                call = spec.parse(request.match_info, request.query, payload, agent=agent)
                receipt.configuration.update(_configuration_fields(spec, call))
                if spec.group in {"assets", "catalog", "library", "direct-import"}:
                    receipt.configuration["action"] = ("search" if request.query.get("q")
                                                        else getattr(spec.action, "__name__", "dispatch_handler"))
                    path = call.path
                    if path is not None:
                        ident = getattr(path, "node_id", None) or getattr(path, "file_id", None) or getattr(path, "id", None)
                        if isinstance(ident, str):
                            receipt.configuration["entity_id"] = ident
                    if spec.method == "POST" and spec.path in {
                        "/catalog/subframe_collection/{id}/bindings", "/catalog/calibration-bindings/named",
                        "/catalog/calibration-bindings/batch",
                    }:
                        receipt.configuration["action"] = (
                            "calibration_compare" if call.body.preview else
                            "calibration_unbind" if getattr(call.body, "action", None) == "unbind" else
                            "calibration_bind")
                if spec.group == "equipment":
                    preset_id = getattr(call.path, "preset_id", None)
                    target_id = getattr(call.path, "id", None)
                    receipt.configuration.update(
                        camera_id=target_id if "/presets" in spec.path else None,
                        entity_id=preset_id if "/presets" in spec.path else target_id,
                    )
                if spec.instance_scope == "runtime":
                    call = replace(call, peer=request.remote or "")
                    result = spec.action(runtime, runtime.lifecycle, call)
                else:
                    target = service if spec.requires_storage else runtime.lifecycle
                    result = spec.action(target, call)
                if spec.status != 204 and not isinstance(result, web.Response):
                    result = spec.serialize(result)
                    if receipt.configuration.get("action") == "location_add":
                        receipt.configuration["location_id"] = result["id"]
            else:
                result = spec.action(service, runtime, request, payload)
            return success(result, receipt)

    async def dispatch_raw(request, data, receipt, agent):
        with storage_scope(request) as service:
            payload = _json_payload(data, required=spec.body_required)
            call = spec.parse(request.match_info, request.query, payload, agent=agent)
            return success(spec.serialize(await spec.action(service, call, request)), receipt)

    async def dispatch(request, receipt):
        try:
            if not authorize(request, runtime):
                if spec.unauthorized_response is not None:
                    evidence = _evidence_for(StorageError(unauthorized_code))
                    receipt.error, receipt.stage, receipt.reason = (
                        unauthorized_code, evidence.stage, evidence.reason_code)
                    return spec.unauthorized_response(receipt.request_id)
                raise StorageError(unauthorized_code)
            agent = caller(request)
            runtime_headers = request.headers.getall("X-AstroPhoto-Runtime-ID", [])
            if runtime_headers:
                if len(runtime_headers) != 1 or runtime_headers[0] != runtime.runtime_instance_id:
                    raise StorageError("TARGET_INSTANCE_MISMATCH")
                if direct_local_request(request, runtime):
                    request[_ECHO_RUNTIME] = True
            if spec.raw:
                data = await _read_json_bytes(request, spec.json_limit) if spec.body_model is not None else None
                task = asyncio.create_task(dispatch_raw(request, data, receipt, agent))
                try:
                    return await asyncio.shield(task)
                except asyncio.CancelledError:
                    outcome = (await asyncio.gather(task, return_exceptions=True))[0]
                    if isinstance(outcome, Exception) and not isinstance(outcome, StorageError):
                        logger.error("Interrupted AstroPhoto request failed during cleanup", exc_info=outcome)
                    raise
            data = await _read_json_bytes(request, spec.json_limit)
            return await asyncio.to_thread(dispatch_json, request, data, receipt, agent)
        except StorageError as exc:
            return respond(exc, receipt, background=bool(request.get(_HTTP_POLL)))
        except Timeout:
            return respond(StorageError("STORAGE_BUSY",
                                        diagnostic=FailureEvidence("lock_active_root", "store_lock_held")), receipt)
        except OperationalError as exc:
            error_code = getattr(exc.orig, "sqlite_errorcode", None)
            if isinstance(error_code, int) and error_code & 0xff in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                return respond(StorageError("STORAGE_BUSY", diagnostic=FailureEvidence(
                    "execute_database_query", "state_conflict")), receipt)
            return respond(StorageError("DATABASE_INVALID",
                                        diagnostic=FailureEvidence("execute_database_query", "read_failed")),
                           receipt, log_message="AstroPhoto database request %s failed")
        except OSError as exc:
            if exc.errno == errno.ENOSPC or getattr(exc, "winerror", 0) == 112:
                return respond(StorageError("INSUFFICIENT_DISK_SPACE",
                                            diagnostic=FailureEvidence("write_file", "insufficient_disk_space")),
                               receipt)
            if exc.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
                return respond(StorageError("STORAGE_PATH_UNWRITABLE",
                                            diagnostic=FailureEvidence("write_file", "source_path_invalid")),
                               receipt)
            return respond(StorageError("INTERNAL_STORAGE_ERROR",
                                        diagnostic=FailureEvidence("dispatch_handler", "handler_exception")),
                           receipt, log_message="AstroPhoto filesystem request %s failed")
        except Exception:
            return respond(StorageError("INTERNAL_STORAGE_ERROR",
                                        diagnostic=FailureEvidence("dispatch_handler", "handler_exception")),
                           receipt, log_message="AstroPhoto API request %s failed")

    async def confirm_runtime(request, receipt):
        response = await dispatch(request, receipt)
        if request.get(_ECHO_RUNTIME) and not response.prepared:
            response.headers["X-AstroPhoto-Runtime-ID"] = runtime.runtime_instance_id
        return response

    return observe(runtime, spec, confirm_runtime)
