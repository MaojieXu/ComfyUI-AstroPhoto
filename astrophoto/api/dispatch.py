"""Bind the host's route declaration to aiohttp's request and response boundary."""

import asyncio
import errno
import json
import logging
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from aiohttp import web
from filelock import Timeout
from sqlalchemy.exc import OperationalError

from ..core.errors import StorageError
from ..system.runlog import context, new_trace_id, record
from .contract import RouteSpec
from .errors import storage_error_response
from .security import REQUEST_POLICIES, direct_local_request, is_agent

logger = logging.getLogger(__name__)
_RUNTIME_VERIFIED = web.RequestKey("astrophoto_runtime_verified", bool)


@dataclass
class _Receipt:
    request_id: str
    error: str | None = None
    operation_id: str | None = None


def observe(runtime, spec, dispatch):
    async def wrapped(request):
        receipt = _Receipt(str(uuid4()))
        trace_id = new_trace_id(request.headers.get("traceparent"))
        started = monotonic()
        outcome = "failed"
        with context(runtime.runlog, trace_id, receipt.request_id):
            if not spec.quiet:
                record("http.request", "started", source="host.api", method=spec.method, route=spec.path)
            try:
                response = await dispatch(request, receipt)
                if not response.prepared:
                    response.headers["X-Request-ID"] = receipt.request_id
                outcome = ("denied" if response.status in {401, 403} else
                           "failed" if response.status >= 400 else "succeeded")
                if receipt.error is not None and response.status < 400:
                    outcome = "denied"
                return response
            except asyncio.CancelledError:
                outcome = "cancelled"
                raise
            finally:
                elapsed = (monotonic() - started) * 1000
                keep = not spec.quiet or outcome != "succeeded" or elapsed >= 1000
                if keep:
                    record("http.request", "finished", outcome=outcome, error_code=receipt.error,
                           operation_id=receipt.operation_id, duration_ms=elapsed, source="host.api",
                           level="WARNING" if spec.quiet and outcome == "succeeded" else None,
                           method=spec.method, route=spec.path, http_status=getattr(locals().get("response"), "status", None),
                           threshold_ms=1000 if spec.quiet and outcome == "succeeded" else None)

    return wrapped


def native_handler(runtime, spec):
    async def dispatch(request, receipt):
        runtime_headers = request.headers.getall("X-AstroPhoto-Runtime-ID", [])
        if runtime_headers and (len(runtime_headers) != 1 or runtime_headers[0] != runtime.runtime_instance_id):
            receipt.error = "TARGET_INSTANCE_MISMATCH"
            return storage_error_response(StorageError(receipt.error), receipt.request_id)
        response = await spec.action(request)
        if (runtime_headers and direct_local_request(request, runtime) and response.status != 403
                and not response.prepared):
            response.headers["X-AstroPhoto-Runtime-ID"] = runtime.runtime_instance_id
        return response

    return observe(runtime, spec, dispatch)


async def _read_json_bytes(request, limit):
    if not request.can_read_body:
        return None
    if request.content_type != "application/json" or (request.content_length or 0) > limit:
        raise StorageError("INVALID_REQUEST")
    data = bytearray()
    async for chunk in request.content.iter_chunked(8192):
        if len(data) + len(chunk) > limit:
            raise StorageError("INVALID_REQUEST")
        data.extend(chunk)
    return data


def _json_payload(data, *, required):
    if data is None:
        if required:
            raise StorageError("INVALID_REQUEST")
        return {}
    try:
        return json.loads(data)
    except (ValueError, RecursionError) as exc:
        raise StorageError("INVALID_REQUEST") from exc


def handler(runtime, spec: RouteSpec):
    authorize, unauthorized_code = REQUEST_POLICIES[spec.auth]

    def respond(exc, receipt):
        receipt.error = exc.code
        return storage_error_response(exc, receipt.request_id, invalid_request_status=spec.invalid_request_status)

    def caller(request):
        agent = is_agent(request)
        if ((spec.caller is not None and spec.caller != ("agent" if agent else "browser"))
                or (spec.auth == "direct" and "Authorization" in request.headers)):
            raise StorageError(unauthorized_code)
        return agent

    def success(result, receipt):
        if isinstance(result, web.Response):
            return result
        if spec.status == 204:
            return web.Response(status=204, headers={"Cache-Control": "no-store"})
        if "operation_id" in result:
            receipt.operation_id = result["operation_id"]
        return web.json_response({**result, "request_id": receipt.request_id}, status=spec.status_from_result(result) if spec.status_from_result else spec.status,
                                 headers={"Cache-Control": "no-store"})

    def check_instance(request, service):
        expected = request.headers.get("X-AstroPhoto-Instance-ID")
        if expected is not None and (service is None or expected != service.workspaces.instance_id):
            raise StorageError("TARGET_INSTANCE_MISMATCH")

    @contextmanager
    def storage_scope(request):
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
                target = service if spec.requires_storage else runtime.lifecycle
                result = spec.action(target, call)
                if spec.status != 204 and not isinstance(result, web.Response):
                    result = spec.serialize(result)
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
                    receipt.error = unauthorized_code
                    return spec.unauthorized_response(receipt.request_id)
                raise StorageError(unauthorized_code)
            agent = caller(request)
            runtime_headers = request.headers.getall("X-AstroPhoto-Runtime-ID", [])
            if runtime_headers:
                if len(runtime_headers) != 1 or runtime_headers[0] != runtime.runtime_instance_id:
                    raise StorageError("TARGET_INSTANCE_MISMATCH")
                if direct_local_request(request, runtime):
                    request[_RUNTIME_VERIFIED] = True
            if spec.raw:
                data = await _read_json_bytes(request, spec.json_limit) if spec.body_model is not None else None
                task = asyncio.create_task(dispatch_raw(request, data, receipt, agent))
                try:
                    return await asyncio.shield(task)
                except asyncio.CancelledError:
                    # A raw action may be waiting on a worker. Keep its lease
                    # until the worker releases the storage resources.
                    outcome = (await asyncio.gather(task, return_exceptions=True))[0]
                    if isinstance(outcome, Exception) and not isinstance(outcome, StorageError):
                        logger.error("Interrupted AstroPhoto request failed during cleanup", exc_info=outcome)
                    raise
            data = await _read_json_bytes(request, spec.json_limit)
            return await asyncio.to_thread(dispatch_json, request, data, receipt, agent)
        except StorageError as exc:
            return respond(exc, receipt)
        except Timeout:
            return respond(StorageError("STORAGE_BUSY"), receipt)
        except OperationalError as exc:
            error_code = getattr(exc.orig, "sqlite_errorcode", None)
            if isinstance(error_code, int) and error_code & 0xff in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                return respond(StorageError("STORAGE_BUSY"), receipt)
            logger.exception("AstroPhoto database request %s failed", receipt.request_id)
            return respond(StorageError("DATABASE_INVALID"), receipt)
        except OSError as exc:
            if exc.errno == errno.ENOSPC or getattr(exc, "winerror", 0) == 112:
                return respond(StorageError("INSUFFICIENT_DISK_SPACE"), receipt)
            if exc.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
                return respond(StorageError("STORAGE_PATH_UNWRITABLE"), receipt)
            logger.exception("AstroPhoto filesystem request %s failed", receipt.request_id)
            return respond(StorageError("INTERNAL_STORAGE_ERROR"), receipt)
        except Exception:
            logger.exception("AstroPhoto API request %s failed", receipt.request_id)
            return respond(StorageError("INTERNAL_STORAGE_ERROR"), receipt)
    async def confirm_runtime(request, receipt):
        response = await dispatch(request, receipt)
        if request.get(_RUNTIME_VERIFIED) and not response.prepared:
            response.headers["X-AstroPhoto-Runtime-ID"] = runtime.runtime_instance_id
        return response

    return observe(runtime, spec, confirm_runtime)
