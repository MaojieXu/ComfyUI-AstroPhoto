"""Diagnostic queries, frontend reports and redacted ZIP export.

All reads go through ``RunLog``, which owns the SQLite connection. Business
task receipts are read separately under the existing short storage lease so a
closed library only removes the receipt, not the diagnostic evidence.
"""

from __future__ import annotations

import io
import json
import logging
import zipfile
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from time import monotonic

from ..core.errors import StorageError
from .log_events import Correlation, EventFields, build_event
from .log_store import DiagnosticSelector, EvidencePage, SearchFilters, SearchPage
from .runlog import RunLog, current_correlation
from .schemas import ExportRequest, ExportSelector, FrontendErrorReport, GetRequest, SearchRequest

logger = logging.getLogger(__name__)

MAX_RANGE = timedelta(days=14)
SEARCH_RANGE = timedelta(minutes=30)
EXPORT_RANGE = timedelta(days=1)
EXPORT_BYTES = 25 * 1024 * 1024
SKEW = timedelta(minutes=5)
EXPORT_EVENTS = 2000
REPORT_WINDOW_SECONDS = 60
REPORT_PER_AREA = 12
REPORT_GLOBAL = 60

_FRONTEND = {
    "component_error": ("render_component", "component_exception", "FRONTEND_COMPONENT_FAILED", "render_component"),
    "network_error": ("send_request", "response_not_received", "FRONTEND_NETWORK_FAILED", "network"),
    "response_decode_error": ("decode_response", "response_contract_invalid",
                              "FRONTEND_RESPONSE_DECODE_FAILED", "decode"),
}


@dataclass
class _Window:
    area: list[float]
    total: list[float]


_windows: dict[str, _Window] = {}


def _ms(value: datetime) -> int:
    return int(value.timestamp() * 1000)


def _parse(value: str | None, now: datetime, name: str) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise StorageError("INVALID_REQUEST", f"The {name} time is not a valid RFC 3339 value") from exc
    if parsed.tzinfo is None:
        raise StorageError("INVALID_REQUEST", f"The {name} time requires a timezone offset")
    return parsed.astimezone(UTC)


def _window(since: str | None, until: str | None, *, now: datetime, maximum: timedelta,
            default: timedelta) -> tuple[datetime, datetime]:
    end = _parse(until, now, "until") or now
    if end - now > SKEW:
        raise StorageError("INVALID_REQUEST", "The diagnostics window starts in the future")
    start = _parse(since, now, "since") or end - default
    if start >= end:
        raise StorageError("INVALID_REQUEST", "The diagnostics window must start before it ends")
    if end - start > maximum:
        raise StorageError("INVALID_REQUEST", "The diagnostics window exceeds the supported range",
                           details={"maximum_days": maximum.days})
    return start, end


def _selector(request: GetRequest | ExportSelector) -> DiagnosticSelector:
    occurred = _parse(request.occurred_at, datetime.now(UTC), "occurred_at")
    return DiagnosticSelector(request.kind, request.id, request.node_id,
                              None if occurred is None else _ms(occurred),
                              request.cursor if isinstance(request, GetRequest) else None)


def search(runtime, request: SearchRequest) -> dict:
    """Search recent primary failures."""
    now = datetime.now(UTC)
    if request.cursor is None:
        start, end = _window(request.since, request.until, now=now, maximum=MAX_RANGE, default=SEARCH_RANGE)
    else:
        # The store verifies any explicit times and restores the signed first page window.
        start = _parse(request.since, now, "since") or now
        end = _parse(request.until, now, "until") or now
    page: SearchPage = _runlog(runtime).search(SearchFilters(
        _ms(start), _ms(end), request.source, request.error_code, request.limit, request.cursor,
        default_since=request.since is None, default_until=request.until is None))
    return {"items": page.items, "evidence_notes": page.evidence_notes,
            "next_cursor": page.next_cursor}


def get(runtime, request: GetRequest) -> dict:
    """Fetch one selector's evidence plus its task receipt when one exists."""
    selector = _selector(request)
    page: EvidencePage = _runlog(runtime).get(selector)
    notes = list(page.evidence_notes)
    operation, receipt_note = _operation(runtime, page.operation_id)
    if receipt_note is not None and page.status == "found":
        page = EvidencePage("partial", page.events, page.next_cursor, notes, page.operation_id)
    notes.extend(receipt_note or [])
    summary = _summary(page.events)
    return {
        "status": page.status,
        "selector": request.model_dump(),
        "events": page.events,
        "evidence_notes": notes,
        "summary": summary,
        "operation": operation,
        "next_cursor": page.next_cursor,
    }


def report(runtime, report: FrontendErrorReport, peer: str) -> dict:
    """Accept one independent browser failure, deduplicated by its event id."""
    stage, reason, code, kind = _FRONTEND[report.kind]
    _check_rate(f"{getattr(runtime, 'runtime_instance_id', 'host')}|{peer}", report.area)
    log = _runlog(runtime)
    attrs = {"kind": kind, "area": report.area}
    if report.http_status is not None:
        attrs["http_status"] = report.http_status
    context = current_correlation() or Correlation(log.runtime_id, initiator="user")
    correlation = replace(context, runtime_id=log.runtime_id, request_id=report.request_id, user_visible=True)
    now = datetime.now(UTC)
    occurred = _parse(report.occurred_at, now, "occurred_at")
    event = build_event(
        "frontend.error", correlation,
        EventFields(outcome="failed", stage=stage, reason_code=reason, error_code=code,
                    failure_role="primary", source="frontend", attrs=attrs),
        report.event_id, phase="observed",
        occurred_at_ms=_ms(occurred if occurred is not None and abs(occurred - now) <= SKEW else now),
    )
    return {"status": log.submit_report(event), "event_id": event.event_id}


def _check_rate(peer: str, area: str) -> None:
    now = monotonic()
    window = _windows.setdefault(peer, _Window([], []))
    for bucket in (window.area, window.total):
        while bucket and now - bucket[0] > REPORT_WINDOW_SECONDS:
            bucket.pop(0)
    if len(window.area) >= REPORT_PER_AREA or len(window.total) >= REPORT_GLOBAL:
        raise StorageError("DIAGNOSTICS_REPORT_RATE_LIMITED",
                           "Too many browser error reports; retry after the current window",
                           details={"retry_after_seconds": REPORT_WINDOW_SECONDS})
    window.area.append(now)
    window.total.append(now)


def build(runtime, request: ExportRequest) -> tuple[bytes, str]:
    """Build a redacted diagnostics archive for one selector or time window."""
    now = datetime.now(UTC)
    if request.include_raw_output != request.raw_acknowledged:
        raise StorageError("INVALID_REQUEST",
                           "Raw Siril output requires both the include and acknowledgement flags")
    log = _runlog(runtime)
    generation = log.store_generation()
    start, end = _window(request.since, request.until, now=now, maximum=EXPORT_RANGE, default=SEARCH_RANGE)
    selector = None
    if request.selector is not None:
        selector = _selector(request.selector)
    events, notes = log.export_events(_ms(start), _ms(end), EXPORT_EVENTS + 1, selector)
    if len(events) > EXPORT_EVENTS:
        raise StorageError("DIAGNOSTICS_TOO_LARGE", "More than 2,000 events match; narrow the export window")
    operation_ids = {event["ids"]["operation_id"] for event in events if "operation_id" in event["ids"]}
    if selector is not None and selector.kind == "operation_id":
        operation_ids.add(selector.id)
    tasks = []
    for operation_id in sorted(operation_ids):
        projection, note = _operation(runtime, operation_id)
        if projection is not None:
            tasks.append(projection)
        elif note:
            notes.extend(note)
    if not events and not tasks:
        raise StorageError("DIAGNOSTICS_NOT_FOUND", "No diagnostic events or task receipts match this export")
    attachments = [
        {"event_id": event["event_id"], "path": f'attachments/{event["event_id"]}.siril-output.txt',
         **event["attachment"]}
        for event in events if request.include_raw_output and "attachment" in event
    ]
    manifest = {
        "schema_version": 1,
        "created_at_ms": _ms(now),
        "since_ms": _ms(start),
        "until_ms": _ms(end),
        "event_count": len(events),
        "task_count": len(tasks),
        "attachment_count": len(attachments),
        "evidence_notes": notes,
        "attachments": attachments,
        "raw_output_included": bool(attachments),
    }
    if request.selector is not None:
        manifest["selector"] = request.selector.model_dump()
    files = {name: json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")
             for name, value in (("manifest.json", manifest), ("events.json", events), ("tasks.json", tasks))}
    entries = [(name, len(content)) for name, content in files.items()]
    entries.extend((item["path"], item["stored_utf8_bytes"]) for item in attachments)
    # Stored ZIP entries have a local header and a central directory record.
    if 22 + sum(size + 76 + 2 * len(name.encode("utf-8")) for name, size in entries) > EXPORT_BYTES:
        raise StorageError("DIAGNOSTICS_TOO_LARGE", "The selected diagnostics exceed the 25 MiB export limit")
    buffer = io.BytesIO()
    try:
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
            for name, content in files.items():
                archive.writestr(name, content)
            for item in attachments:
                payload = log.attachment(item["event_id"])
                if payload is None or len(payload) != item["stored_utf8_bytes"]:
                    raise StorageError("DIAGNOSTICS_UNAVAILABLE", "A selected attachment changed during export",
                                       details={"stage": "read_attachment", "reason_code": "store_changed"})
                archive.writestr(item["path"], payload)
    except StorageError:
        raise
    except Exception as exc:
        logger.exception("AstroPhoto diagnostics export failed")
        raise StorageError("DIAGNOSTICS_EXPORT_FAILED", "The diagnostics archive could not be built",
                           details={"stage": "package"}) from exc
    body = buffer.getvalue()
    if generation != log.store_generation():
        raise StorageError("DIAGNOSTICS_UNAVAILABLE", "The diagnostics store changed during export",
                           details={"stage": "export", "reason_code": "store_changed"})
    if len(body) > EXPORT_BYTES:
        raise StorageError("DIAGNOSTICS_TOO_LARGE", "The selected diagnostics exceed the 25 MiB export limit")
    stamp = now.strftime("%Y%m%d-%H%M%S")
    return body, f"astrophoto-diagnostics-{stamp}.zip"


def _runlog(runtime) -> RunLog:
    log = getattr(runtime, "runlog", None)
    if not isinstance(log, RunLog):
        raise StorageError("DIAGNOSTICS_UNAVAILABLE", "This runtime has no diagnostics",
                           details={"stage": "open", "reason_code": "store_not_attached"})
    return log


def _summary(events: list[dict]) -> dict | None:
    primary = next((event for event in events if event.get("failure_role") == "primary"), None)
    if primary is None:
        return None
    item = {key: primary[key] for key in
            ("event_id", "occurred_at_ms", "source", "event_name", "level") if key in primary}
    for key in ("outcome", "stage", "error_code", "reason_code"):
        if primary.get(key) is not None:
            item[key] = primary[key]
    item["ids"] = primary["ids"]
    return item


def _operation(runtime, operation_id: str | None) -> tuple[dict | None, list[dict] | None]:
    """Read the task receipt under a short business lease."""
    if not operation_id:
        return None, None
    lifecycle = getattr(runtime, "lifecycle", None)
    if lifecycle is None:
        return None, [{"code": "receipt_unavailable", "id_kind": "operation_id", "id": operation_id}]
    try:
        with lifecycle.storage_request() as storage:
            if storage is None:
                return None, [{"code": "receipt_unavailable", "id_kind": "operation_id", "id": operation_id}]
            return _read_operation(storage, operation_id)
    except StorageError:
        return None, [{"code": "receipt_unavailable", "id_kind": "operation_id", "id": operation_id}]


def _read_operation(storage, operation_id: str) -> tuple[dict | None, list[dict] | None]:
    from ..database.library_models import LibraryRecord
    from ..database.models import StorageOperation
    try:
        with storage.db.session() as session:
            row = session.get(StorageOperation, operation_id)
            if row is not None:
                receipt = row.receipt if isinstance(row.receipt, dict) else {}
                counts = {key: receipt[key] for key in
                          ("processed", "total", "copied", "failed", "pending")
                          if isinstance(receipt.get(key), int)}
                finished = receipt.get("finished_ns")
                return ({
                    "operation_id": row.id,
                    "kind": row.kind,
                    "phase": row.phase,
                    "counts": counts,
                    "error_code": row.error,
                    "created_at_ms": row.created_ns // 1_000_000 if isinstance(row.created_ns, int) else None,
                    "finished_at_ms": finished // 1_000_000 if isinstance(finished, int) else None,
                }, None)
            job = session.get(LibraryRecord, operation_id)
            if job is not None and job.kind == "direct_import" and isinstance(job.data, dict):
                data = job.data
                finished = data.get("finished_ns")
                return ({
                    "operation_id": job.id,
                    "kind": "direct_import",
                    "phase": data.get("phase") or "unknown",
                    "counts": {key: data[key] for key in ("total", "copied") if isinstance(data.get(key), int)},
                    "error_code": (data.get("binding_error") or {}).get("code")
                    if isinstance(data.get("binding_error"), dict) else None,
                    "created_at_ms": data.get("created_ns", 0) // 1_000_000
                    if isinstance(data.get("created_ns"), int) else None,
                    "finished_at_ms": finished // 1_000_000 if isinstance(finished, int) else None,
                }, None)
    except Exception:
        logger.exception("AstroPhoto diagnostic receipt read failed for %s", operation_id)
    return None, [{"code": "receipt_unavailable", "id_kind": "operation_id", "id": operation_id}]
