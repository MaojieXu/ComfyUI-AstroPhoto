"""Status and diagnostic routes."""

import logging
from functools import partial

from ..api.contract import Empty, RouteSpec
from ..core.errors import FailureEvidence, StorageError
from . import diagnostics
from .schemas import (
    FrontendErrorReport, FrontendReportResponse, NotificationReport, NotificationReportResponse, SystemStatus,
)
from .status import status_payload

logger = logging.getLogger(__name__)

DIAGNOSTICS_GROUP = "diagnostics"


def status_handler(runtime, _lifecycle, _call):
    return status_payload(runtime)


def session_log_handler(runtime, _lifecycle, _call):
    """Return a snapshot of the current host session JSONL."""
    from aiohttp import web

    if runtime.startup_log is None:
        raise StorageError("DIAGNOSTICS_UNAVAILABLE", "The session log is not initialized",
                           diagnostic=FailureEvidence("read_session_log", "store_not_attached"))
    filename, content = runtime.startup_log.snapshot()
    return web.Response(body=content, headers={
        "Content-Type": "application/x-ndjson; charset=utf-8",
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
    })


def report_handler(runtime, _lifecycle, call):
    return diagnostics.report(runtime, call.body, call.peer or "loopback")


def frontend_started_handler(runtime, _lifecycle, _call):
    """Record one successful browser initialization in the host startup log."""
    if not runtime.runlog.record("frontend.started", "finished", outcome="succeeded", source="frontend"):
        raise StorageError("DIAGNOSTICS_UNAVAILABLE", "Could not append the browser startup event",
                           diagnostic=FailureEvidence("record_frontend_startup", "store_io_failed"))


def sidebar_refresh_handler(runtime, _lifecycle, _call):
    """Record a browser request to refresh the sidebar."""
    if not runtime.runlog.record("sidebar.refresh", "observed", outcome="accepted", source="frontend", initiator="user"):
        raise StorageError("DIAGNOSTICS_UNAVAILABLE", "Could not append the sidebar refresh event",
                           diagnostic=FailureEvidence("record_sidebar_refresh", "store_io_failed"))


def notification_handler(runtime, _lifecycle, call):
    return diagnostics.report_notification(runtime, call.body, call.peer or "loopback")


def _diagnostic(path, action, auth, body_model, response_model, *, status=200, limit=8192, quiet=True):
    return RouteSpec("POST", path, action, group=DIAGNOSTICS_GROUP, auth=auth, typed=True,
                     native=False, requires_storage=False, instance_scope="runtime",
                     body_model=body_model, response_model=response_model, status=status,
                     json_limit=limit, quiet=quiet)


def routes(runtime):
    return [
        RouteSpec("GET", "/status", partial(status_handler, runtime), group="status", auth="public",
                  response_model=SystemStatus, requires_storage=False),
        RouteSpec("GET", "/diagnostics/session-log", session_log_handler,
                  group=DIAGNOSTICS_GROUP, auth="diagnostics_write", typed=True, requires_storage=False,
                  instance_scope="runtime", quiet=True),
        _diagnostic("/diagnostics/frontend-errors", report_handler, "diagnostics_write",
                    FrontendErrorReport, FrontendReportResponse, status=202, limit=4096),
        _diagnostic("/diagnostics/frontend-started", frontend_started_handler, "diagnostics_write",
                    Empty, None, status=204, limit=256),
        _diagnostic("/diagnostics/sidebar-refresh", sidebar_refresh_handler, "diagnostics_write",
                    Empty, None, status=204, limit=256),
        _diagnostic("/diagnostics/notifications", notification_handler, "diagnostics_write",
                    NotificationReport, NotificationReportResponse, status=202, limit=4096),
    ]
