"""Bind the host's route declaration to aiohttp's request and response boundary."""

import asyncio
import errno
import json
import logging
import sqlite3
from uuid import uuid4

from aiohttp import web
from filelock import Timeout
from sqlalchemy.exc import OperationalError

from ..core.errors import StorageError
from .contract import RouteSpec
from .errors import storage_error_response
from .security import REQUEST_POLICIES, is_agent
from .storage import init_storage, snapshot

logger = logging.getLogger(__name__)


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


def handler(runtime, spec: RouteSpec):
    authorize, unauthorized_code = REQUEST_POLICIES[spec.auth]
    equipment = spec.auth == "equipment"

    def respond(exc, request_id):
        return storage_error_response(exc, request_id, equipment=equipment)

    def bind(request, payload):
        agent = is_agent(request)
        if ((spec.caller is not None and spec.caller != ("agent" if agent else "browser"))
                or (spec.auth == "direct" and "Authorization" in request.headers)):
            raise StorageError("UNAUTHORIZED_LIBRARY_OPERATION")
        return spec.parse(request.match_info, request.query, payload, agent=agent)

    def success(result, request_id):
        if isinstance(result, web.Response):
            result.headers["X-Request-ID"] = request_id
            return result
        if spec.status == 204:
            return web.Response(status=204, headers={"Cache-Control": "no-store", "X-Request-ID": request_id})
        return web.json_response({**result, "request_id": request_id}, status=spec.status,
                                 headers={"Cache-Control": "no-store"})

    def dispatch_json(service, request, data, request_id):
        if data is None:
            payload = None if spec.action is init_storage else {}
        else:
            try:
                payload = json.loads(data)
            except (ValueError, RecursionError) as exc:
                raise StorageError("INVALID_REQUEST") from exc
        if spec.typed:
            call = bind(request, payload)
            result = spec.action(service, call)
            if spec.status != 204:
                result = spec.serialize(result)
        else:
            result = spec.action(service, runtime, request, payload)
        return success(result, request_id)

    async def wrapped(request):
        request_id = str(uuid4())
        try:
            if not authorize(request, runtime):
                if spec.action is snapshot:
                    return web.json_response({"status": "unavailable",
                                              "reason": "UNAUTHORIZED_STORAGE_OPERATION",
                                              "capabilities": {"write": False, "import": False},
                                              "request_id": request_id}, headers={"Cache-Control": "no-store"})
                raise StorageError(unauthorized_code)
            service = runtime.storage
            if service is None:
                code = runtime.storage_error or ("EQUIPMENT_UNAVAILABLE" if equipment else "STORAGE_UNAVAILABLE")
                if spec.action is not snapshot:
                    message = runtime.storage_error_message if spec.action is init_storage else None
                    return respond(StorageError(code, message), request_id)
                return web.json_response({"status": "error", "reason": code, "error": {"code": code, "message": code},
                                          "capabilities": {"write": False, "import": False}, "request_id": request_id},
                                         status=503, headers={"Cache-Control": "no-store"})
            expected_instance = request.headers.get("X-AstroPhoto-Instance-ID")
            if expected_instance is not None and expected_instance != service.workspaces.instance_id:
                raise StorageError("TARGET_INSTANCE_MISMATCH")
            if spec.raw:
                call = bind(request, {})
                result = spec.serialize(await spec.action(service, call, request))
                return success(result, request_id)
            data = await _read_json_bytes(request, spec.json_limit)
            return await asyncio.to_thread(dispatch_json, service, request, data, request_id)
        except StorageError as exc:
            return respond(exc, request_id)
        except Timeout:
            return respond(StorageError("STORAGE_BUSY"), request_id)
        except OperationalError as exc:
            error_code = getattr(exc.orig, "sqlite_errorcode", None)
            if isinstance(error_code, int) and error_code & 0xff in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                return respond(StorageError("STORAGE_BUSY"), request_id)
            logger.exception("AstroPhoto database request %s failed", request_id)
            return respond(StorageError("DATABASE_INVALID"), request_id)
        except OSError as exc:
            if exc.errno == errno.ENOSPC or getattr(exc, "winerror", 0) == 112:
                return respond(StorageError("INSUFFICIENT_DISK_SPACE"), request_id)
            if exc.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
                return respond(StorageError("STORAGE_PATH_UNWRITABLE"), request_id)
            logger.exception("AstroPhoto filesystem request %s failed", request_id)
            return respond(StorageError("INTERNAL_STORAGE_ERROR"), request_id)
        except Exception:
            logger.exception("AstroPhoto API request %s failed", request_id)
            return respond(StorageError("INTERNAL_STORAGE_ERROR"), request_id)
    return wrapped
