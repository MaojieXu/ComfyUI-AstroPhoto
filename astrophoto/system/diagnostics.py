"""Accept validated frontend failures and notification reports."""

from dataclasses import dataclass, replace
from time import monotonic

from ..core.errors import FailureEvidence, StorageError
from .log_events import Correlation, REASONS
from .runlog import RunLog, current_correlation
from .schemas import FrontendErrorReport, NotificationReport

REPORT_WINDOW_SECONDS = 60
REPORT_PER_AREA = 12
REPORT_GLOBAL = 60
NOTIFICATION_PER_AREA = 120
NOTIFICATION_GLOBAL = 600

_FRONTEND = {
    "component_error": ("render_component", "component_exception", "FRONTEND_COMPONENT_FAILED", "render_component"),
    "network_error": ("send_request", "response_not_received", "FRONTEND_NETWORK_FAILED", "network"),
    "response_decode_error": ("decode_response", "response_contract_invalid",
                              "FRONTEND_RESPONSE_DECODE_FAILED", "decode"),
    "clipboard_error": ("copy_to_clipboard", "clipboard_write_failed", "FRONTEND_CLIPBOARD_FAILED", "clipboard"),
}


@dataclass
class _Window:
    areas: dict[str, list[float]]
    total: list[float]


_windows: dict[str, _Window] = {}
_notification_windows: dict[str, _Window] = {}


def report(runtime, report: FrontendErrorReport, peer: str) -> dict:
    """Accept one independent browser failure."""
    stage, reason, code, kind = _FRONTEND[report.kind]
    _check_rate(f"{getattr(runtime, 'runtime_instance_id', 'host')}|{peer}", report.area,
                _windows, REPORT_PER_AREA, REPORT_GLOBAL)
    log = _runlog(runtime)
    attrs = {"kind": kind, "area": report.area, "http_status": report.http_status,
             "failure_detail": report.failure_detail, "timeout_ms": report.timeout_ms,
             "operation": report.operation}
    if report.kind == "network_error" and report.failure_detail != "timeout":
        attrs["missing_evidence"] = "http_response_or_transport_cause"
    elif report.kind == "component_error":
        attrs["missing_evidence"] = "component_exception_details"
    context = current_correlation() or Correlation(log.runtime_id, initiator="user")
    correlation = replace(context, runtime_id=log.runtime_id, request_id=report.request_id, user_visible=True)
    if not log.record("frontend.error", "observed", correlation=correlation, outcome="failed", stage=stage,
                      reason_code=reason, error_code=code, failure_role="primary", source="frontend", attrs=attrs):
        raise StorageError("DIAGNOSTICS_UNAVAILABLE", "Could not append browser failure",
                           diagnostic=FailureEvidence("write_session_log", "store_io_failed"))
    return {"status": "accepted"}


def report_notification(runtime, report: NotificationReport, peer: str) -> dict:
    """Record one business notification the frontend actually presented."""
    _check_rate(f"{getattr(runtime, 'runtime_instance_id', 'host')}|{peer}|notification", report.area,
                _notification_windows, NOTIFICATION_PER_AREA, NOTIFICATION_GLOBAL)
    log = _runlog(runtime)
    context = current_correlation() or Correlation(log.runtime_id, initiator="user")
    correlation = replace(context, runtime_id=log.runtime_id, user_visible=True,
                          operation_id=report.operation_id, request_id=report.request_id,
                          prompt_id=report.prompt_id, node_id=report.node_id)
    if report.reason_code is not None and report.reason_code not in REASONS:
        raise StorageError("INVALID_REQUEST", "Notification reason code is not registered")
    if not log.record("notification.presented", "observed", correlation=correlation, outcome="succeeded",
                      stage=report.stage, error_code=report.error_code, reason_code=report.reason_code,
                      source="frontend", attrs={"kind": report.kind, "area": report.area}):
        raise StorageError("DIAGNOSTICS_UNAVAILABLE", "Could not append browser notification",
                           diagnostic=FailureEvidence("write_session_log", "store_io_failed"))
    return {"status": "accepted"}


def _check_rate(peer: str, area: str, windows: dict[str, _Window], per_area: int, total: int) -> None:
    now = monotonic()
    window = windows.setdefault(peer, _Window({}, []))
    area_hits = window.areas.setdefault(area, [])
    for bucket in (area_hits, window.total):
        while bucket and now - bucket[0] > REPORT_WINDOW_SECONDS:
            bucket.pop(0)
    if len(area_hits) >= per_area or len(window.total) >= total:
        raise StorageError("DIAGNOSTICS_REPORT_RATE_LIMITED",
                           "Too many browser reports; retry after the current window",
                           details={"retry_after_seconds": REPORT_WINDOW_SECONDS})
    area_hits.append(now)
    window.total.append(now)


def _runlog(runtime) -> RunLog:
    log = getattr(runtime, "runlog", None)
    if not isinstance(log, RunLog):
        raise StorageError("DIAGNOSTICS_UNAVAILABLE", "This runtime has no diagnostics",
                           details={"stage": "open", "reason_code": "store_not_attached"})
    return log
