"""Status and user-triggered diagnostics routes."""

import json
import logging
from functools import partial
from uuid import uuid4

from aiohttp import web
from pydantic import ValidationError

from ..api.contract import RouteSpec
from ..api.errors import storage_error_response
from ..core.errors import StorageError
from . import diagnostics
from .schemas import DiagnosticsRequest, SystemStatus
from .status import status_payload

logger = logging.getLogger(__name__)


def status_handler(runtime, _lifecycle, _call):
    return status_payload(runtime)


async def export_diagnostics(runtime, request):
    request_id = str(uuid4())

    async def failure(exc):
        return storage_error_response(exc, request_id)

    try:
        if request.content_type not in (None, "application/json"):
            raise StorageError("INVALID_REQUEST")
        raw = await request.content.read(65537)
        if len(raw) > 65536:
            raise StorageError("INVALID_REQUEST")
        filters = DiagnosticsRequest.model_validate_json(raw or b"{}")
        body, filename = diagnostics.build(runtime, filters.model_dump())
        return web.Response(body=body, headers={
            "Content-Type": "application/zip",
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Request-ID": request_id,
        })
    except StorageError as exc:
        return await failure(exc)
    except (ValidationError, ValueError, json.JSONDecodeError):
        return await failure(StorageError("INVALID_REQUEST"))
    except Exception:
        logger.exception("AstroPhoto diagnostics export %s failed", request_id)
        return await failure(StorageError("DIAGNOSTICS_EXPORT_FAILED"))


def routes(runtime):
    return [
        RouteSpec("GET", "/status", partial(status_handler, runtime), group="status", auth="public",
                  response_model=SystemStatus, requires_storage=False),
        RouteSpec("POST", "/diagnostics/export", partial(export_diagnostics, runtime), group="status",
                  auth="storage_open", native=True, requires_storage=False),
    ]
