"""Status and diagnostic routes."""

import logging
from functools import partial

from ..api.contract import RouteSpec
from . import diagnostics
from .schemas import (
    ExportRequest, FrontendErrorReport, FrontendReportResponse, GetRequest, GetResponse,
    NotificationReport, NotificationReportResponse, SearchRequest, SearchResponse, SystemStatus,
)
from .status import status_payload

logger = logging.getLogger(__name__)

DIAGNOSTICS_GROUP = "diagnostics"


def status_handler(runtime, _lifecycle, _call):
    return status_payload(runtime)


def search_handler(runtime, _lifecycle, call):
    return diagnostics.search(runtime, call.body)


def get_handler(runtime, _lifecycle, call):
    return diagnostics.get(runtime, call.body)


def report_handler(runtime, _lifecycle, call):
    return diagnostics.report(runtime, call.body, call.peer or "loopback")


def notification_handler(runtime, _lifecycle, call):
    return diagnostics.report_notification(runtime, call.body, call.peer or "loopback")


def export_handler(runtime, _lifecycle, call):
    body, filename = diagnostics.build(runtime, call.body)
    from aiohttp import web
    from aiohttp.payload import IOBasePayload

    return web.Response(body=IOBasePayload(body), headers={
        "Content-Type": "application/zip",
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })


def _diagnostic(path, action, auth, body_model, response_model, *, status=200, limit=8192, quiet=True):
    return RouteSpec("POST", path, action, group=DIAGNOSTICS_GROUP, auth=auth, typed=True,
                     native=False, requires_storage=False, instance_scope="runtime",
                     body_model=body_model, response_model=response_model, status=status,
                     json_limit=limit, quiet=quiet)


def routes(runtime):
    return [
        RouteSpec("GET", "/status", partial(status_handler, runtime), group="status", auth="public",
                  response_model=SystemStatus, requires_storage=False),
        _diagnostic("/diagnostics/search", search_handler, "diagnostics_read",
                    SearchRequest, SearchResponse),
        _diagnostic("/diagnostics/get", get_handler, "diagnostics_read",
                    GetRequest, GetResponse),
        _diagnostic("/diagnostics/frontend-errors", report_handler, "diagnostics_write",
                    FrontendErrorReport, FrontendReportResponse, status=202, limit=4096),
        _diagnostic("/diagnostics/notifications", notification_handler, "diagnostics_write",
                    NotificationReport, NotificationReportResponse, status=202, limit=4096),
        _diagnostic("/diagnostics/export", export_handler, "diagnostics_write",
                    ExportRequest, None),
    ]
