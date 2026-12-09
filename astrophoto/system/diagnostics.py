"""Diagnostic queries, frontend reports and redacted ZIP export.

All reads go through ``RunLog``, which owns the SQLite connection. Business
task receipts are read separately under the existing short storage lease so a
closed library only removes the receipt, not the diagnostic evidence.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from time import monotonic

from ..core.errors import StorageError
from .log_events import Correlation, EventFields, build_event
from .log_store import DiagnosticSelector, EvidencePage, SearchFilters, SearchPage
from .runlog import RunLog, current_correlation
from .schemas import (
    ExportRequest, ExportSelector, FrontendErrorReport, GetRequest, NotificationReport, SearchRequest,
)

logger = logging.getLogger(__name__)

MAX_RANGE = timedelta(days=14)
SEARCH_RANGE = timedelta(minutes=30)
SKEW = timedelta(minutes=5)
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
}


@dataclass
class _Window:
    areas: dict[str, list[float]]
    total: list[float]


_windows: dict[str, _Window] = {}
_notification_windows: dict[str, _Window] = {}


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
        _ms(start), _ms(end), request.scope, request.source, request.error_code, request.limit, request.cursor,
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
    _check_rate(f"{getattr(runtime, 'runtime_instance_id', 'host')}|{peer}", report.area,
                _windows, REPORT_PER_AREA, REPORT_GLOBAL)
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


def report_notification(runtime, report: NotificationReport, peer: str) -> dict:
    """Record one business notification the frontend actually presented."""
    _check_rate(f"{getattr(runtime, 'runtime_instance_id', 'host')}|{peer}|notification", report.area,
                _notification_windows, NOTIFICATION_PER_AREA, NOTIFICATION_GLOBAL)
    log = _runlog(runtime)
    context = current_correlation() or Correlation(log.runtime_id, initiator="user")
    correlation = replace(context, runtime_id=log.runtime_id, user_visible=True,
                          operation_id=report.operation_id, request_id=report.request_id,
                          prompt_id=report.prompt_id, node_id=report.node_id)
    now = datetime.now(UTC)
    occurred = _parse(report.occurred_at, now, "occurred_at")
    if occurred is None or not now - MAX_RANGE <= occurred <= now + SKEW:
        occurred = now
    event = build_event(
        "notification.presented", correlation,
        EventFields(outcome="succeeded", stage=report.stage, error_code=report.error_code,
                    reason_code=report.reason_code, source="frontend",
                    attrs={"kind": report.kind, "area": report.area}),
        report.event_id, phase="observed", occurred_at_ms=_ms(occurred),
    )
    return {"status": log.submit_report(event, report.generation), "event_id": event.event_id}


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


def build(runtime, request: ExportRequest):
    """Build the complete run chain and time context into a temporary ZIP."""
    now = datetime.now(UTC)
    if request.selector is None:
        raise StorageError("INVALID_REQUEST", "A diagnostic selector is required for export")
    selector = _selector(request.selector)
    occurred = _parse(request.selector.occurred_at, now, "occurred_at")
    if occurred is None:
        occurred = now
    if occurred > now + SKEW:
        raise StorageError("INVALID_REQUEST", "The failure time is in the future")
    start = occurred - timedelta(minutes=10)
    end = min(now, occurred + timedelta(minutes=5)) + timedelta(milliseconds=1)
    log = _runlog(runtime)
    generation = log.store_generation()
    snapshot, *retention = log.export_snapshot()
    output = tempfile.TemporaryFile(mode="w+b")
    try:
        with tempfile.TemporaryDirectory(prefix="astrophoto-diagnostic-export-") as directory:
            with closing(sqlite3.connect(f"{directory}/selection.sqlite3")) as selected:
                selected.execute("CREATE TABLE events (id TEXT PRIMARY KEY, data TEXT NOT NULL, related INTEGER NOT NULL)")
                pending = {(selector.kind, selector.id)}
                seen = set()
                operations = set()
                notes = []

                def collect(current, since, until, related):
                    cursor = None
                    while True:
                        if generation != log.store_generation():
                            raise StorageError("DIAGNOSTICS_UNAVAILABLE", "The diagnostic store changed during export",
                                               details={"stage": "export", "reason_code": "store_changed"})
                        events, page_notes, cursor = log.export_page(since, until, current, snapshot, cursor)
                        for note in page_notes:
                            if note not in notes:
                                notes.append(note)
                        for event in events:
                            ids = event["ids"]
                            if related:
                                for kind in ("prompt_id", "operation_id", "trace_id", "mcp_call_id", "request_id"):
                                    if kind in ids:
                                        pending.add((kind, ids[kind]))
                                if event.get("cause_event_id"):
                                    pending.add(("event_id", event["cause_event_id"]))
                                if "operation_id" in ids:
                                    operations.add(ids["operation_id"])
                            selected.execute("INSERT INTO events VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET related = MAX(related, excluded.related)",
                                             (event["event_id"], json.dumps(event, ensure_ascii=False), int(related)))
                        if cursor is None:
                            break

                while pending:
                    kind, identifier = pending.pop()
                    if (kind, identifier) in seen:
                        continue
                    seen.add((kind, identifier))
                    if kind == "operation_id":
                        operations.add(identifier)
                    collect(DiagnosticSelector(kind, identifier), 0, None, True)
                if selected.execute("SELECT count(*) FROM events WHERE related = 1").fetchone()[0] == 0:
                    notes.append({"code": "missing_link", "id_kind": selector.kind, "id": selector.id})
                if request.selector.occurred_at is None:
                    field = "$.event_id" if selector.kind == "event_id" else f"$.ids.{selector.kind}"
                    row = selected.execute(
                        "SELECT json_extract(data, '$.occurred_at_ms') FROM events "
                        "WHERE json_extract(data, ?) = ? AND json_extract(data, '$.failure_role') = 'primary' "
                        "ORDER BY json_extract(data, '$.occurred_at_ms') DESC LIMIT 1", (field, selector.id),
                    ).fetchone()
                    if row is not None:
                        occurred = datetime.fromtimestamp(row[0] / 1000, UTC)
                        start = occurred - timedelta(minutes=10)
                        end = min(now, occurred + timedelta(minutes=5)) + timedelta(milliseconds=1)
                    else:
                        notes.append({"code": "failure_time_unavailable", "id_kind": selector.kind, "id": selector.id})
                collect(None, _ms(start), _ms(end), False)
                tasks = []
                for operation_id in sorted(operations):
                    projection, note = _operation(runtime, operation_id)
                    if projection is not None:
                        tasks.append(projection)
                    elif note:
                        notes.extend(note)
                event_count = selected.execute("SELECT count(*) FROM events").fetchone()[0]
                if not event_count and not tasks:
                    raise StorageError("DIAGNOSTICS_NOT_FOUND", "No diagnostic events or task receipts match this export")
                attachments = []
                with zipfile.ZipFile(output, "w", zipfile.ZIP_STORED, allowZip64=True) as archive:
                    with archive.open("events.json", "w", force_zip64=True) as stream:
                        stream.write(b"[")
                        for index, (data, related) in enumerate(selected.execute("SELECT data, related FROM events")):
                            event = json.loads(data)
                            event["scope"] = "related" if related else "time_context"
                            stream.write(("," if index else "").encode() + json.dumps(event, ensure_ascii=False).encode())
                            if "attachment" in event:
                                attachments.append((event["event_id"], event["attachment"]))
                        stream.write(b"]")
                    for event_id, metadata in attachments:
                        payload = log.attachment(event_id)
                        if payload is None or len(payload) != metadata["stored_utf8_bytes"]:
                            raise StorageError("DIAGNOSTICS_UNAVAILABLE", "A selected attachment changed during export",
                                               details={"stage": "read_attachment", "reason_code": "store_changed"})
                        archive.writestr(f"attachments/{event_id}.siril-output.txt", payload)
                    archive.writestr("tasks.json", json.dumps(tasks, ensure_ascii=False))
                    manifest = {"schema_version": 2, "created_at_ms": _ms(now), "since_ms": _ms(start),
                                "until_ms": _ms(end), "selector": request.selector.model_dump(),
                                "event_count": event_count, "task_count": len(tasks),
                                "attachment_count": len(attachments), "evidence_notes": notes,
                                "attachments": [{"event_id": event_id,
                                                 "path": f"attachments/{event_id}.siril-output.txt", **metadata}
                                                for event_id, metadata in attachments],
                                "raw_output_included": bool(attachments)}
                    archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
        if generation != log.store_generation():
            raise StorageError("DIAGNOSTICS_UNAVAILABLE", "The diagnostic store changed during export",
                               details={"stage": "export", "reason_code": "store_changed"})
        if list(log.export_snapshot()[1:]) != retention:
            raise StorageError("DIAGNOSTICS_UNAVAILABLE", "Diagnostic retention changed during export; retry",
                               details={"stage": "export", "reason_code": "store_changed"})
        output.seek(0)
        return output, f"astrophoto-diagnostics-{now.strftime('%Y%m%d-%H%M%S')}.zip"
    except sqlite3.Error as exc:
        output.close()
        code = getattr(exc, 'sqlite_errorcode', 0)
        if code & 0xff == sqlite3.SQLITE_FULL:
            raise StorageError("INSUFFICIENT_DISK_SPACE", "The temporary diagnostic selection ran out of disk space",
                               details={"stage": "collect_events"}) from exc
        raise StorageError("DIAGNOSTICS_EXPORT_FAILED", "The temporary diagnostic selection could not be read or written",
                           details={"stage": "collect_events"}) from exc
    except (StorageError, OSError):
        output.close()
        raise
    except Exception as exc:
        output.close()
        logger.exception("AstroPhoto diagnostics archive generation failed")
        raise StorageError("DIAGNOSTICS_EXPORT_FAILED", "The diagnostic archive could not be generated",
                           details={"stage": "package"}) from exc
    except BaseException:
        output.close()
        raise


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
