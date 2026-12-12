"""Session diagnostic events and correlation for AstroPhoto."""

from __future__ import annotations

import logging
import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, fields, replace
from datetime import UTC, datetime
from threading import RLock
from uuid import uuid4

from ..core.errors import FailureEvidence, StorageError
from .log_events import Attachment, Correlation, EventFields, LogEvent, LogEventError, build_event, now_ms
from .startup_log import StartupLog

logger = logging.getLogger(__name__)

_TRACEPARENT = re.compile(r"00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}")
_HEX32 = re.compile(r"[0-9a-f]{32}")

_correlation: ContextVar[Correlation | None] = ContextVar("astrophoto_correlation", default=None)
_writer: ContextVar[RunLog | None] = ContextVar("astrophoto_writer", default=None)
_bound: "RunLog | None" = None

_EVENT_MESSAGES = {
    "backend.started": "AstroPhoto backend initialized",
    "backend.failed": "AstroPhoto backend initialization failed",
    "frontend.started": "AstroPhoto frontend initialized",
    "sidebar.refresh": "Sidebar refresh requested",
    "mcp.started": "MCP server is listening",
    "storage.ready": "AstroPhoto storage opened",
    "storage.failed": "AstroPhoto storage initialization failed",
}


def new_trace_id(header: str | None) -> str:
    """Reuse a valid upstream trace id or start a new one."""
    match = _TRACEPARENT.fullmatch(header or "")
    if match and int(match[1], 16) and int(match[2], 16):
        return match[1]
    return uuid4().hex


@contextmanager
def context(writer: "RunLog | None", correlation: Correlation):
    """Bind one call's correlation and writer for nested producers."""
    tokens = (_writer.set(writer), _correlation.set(correlation))
    try:
        yield
    finally:
        _correlation.reset(tokens[1])
        _writer.reset(tokens[0])


def current_correlation() -> Correlation | None:
    return _correlation.get()


@contextmanager
def operation_context(original_trace_id: str | None):
    """Restore the trace recorded by a durable task receipt."""
    correlation = _correlation.get()
    if correlation is None or original_trace_id is None or original_trace_id == correlation.trace_id:
        yield
        return
    token = _correlation.set(replace(correlation, trace_id=original_trace_id))
    try:
        yield
    finally:
        _correlation.reset(token)


@contextmanager
def origin_context(origin: dict | None):
    """Restore the correlation a durable task stored when it was created."""
    writer = _writer_for()
    if writer is None or not isinstance(origin, dict):
        yield
        return
    fields = {key: origin.get(key) for key in
              ("trace_id", "span_id", "parent_span_id", "prompt_id", "node_id", "operation_id",
               "request_id", "mcp_call_id", "preview_id", "siril_run_id", "siril_result_id")}
    correlation = Correlation(
        writer.runtime_id,
        initiator=origin.get("initiator") if origin.get("initiator") in
        {"user", "agent", "system", "unknown"} else "system",
        **{key: value for key, value in fields.items() if value is not None},
    )
    with context(writer, correlation):
        yield


def origin_fields() -> dict:
    """Describe the current correlation for persistence on a task row."""
    correlation = _correlation.get()
    if correlation is None:
        return {}
    origin = {"initiator": correlation.initiator}
    for key in ("trace_id", "span_id", "parent_span_id", "prompt_id", "node_id", "request_id",
                "mcp_call_id", "preview_id"):
        value = getattr(correlation, key)
        if value is not None:
            origin[key] = value
    return origin

def bind(writer: "RunLog | None") -> None:
    global _bound
    _bound = writer


def _writer_for() -> "RunLog | None":
    return _writer.get() or _bound


def record(name: str, phase: str, *, outcome: str | None = None, stage: str | None = None,
           duration_ms: float | None = None, error_code: str | None = None, reason_code: str | None = None,
           failure_role: str | None = None, source: str | None = None,
           attrs: dict | None = None, attachment: Attachment | None = None,
           initiator: str | None = None, user_visible: bool | None = None,
           correlation: Correlation | None = None, **ids) -> bool:
    """Append an event through the current session logger."""
    writer = _writer_for()
    if writer is None:
        return False
    return writer.record(name, phase, outcome=outcome, stage=stage, duration_ms=duration_ms,
                         error_code=error_code, reason_code=reason_code, failure_role=failure_role,
                         source=source, attrs=attrs, attachment=attachment, initiator=initiator,
                         user_visible=user_visible, correlation=correlation, **ids)


def store_attachment(kind: str, text: str, original_utf8_bytes: int | None = None) -> Attachment:
    """Build a bounded attachment for a failure event produced next to it."""
    return Attachment(kind, text, original_utf8_bytes)


def record_item_failure(error: StorageError, stage: str, reason: str, *,
                        index: int | None = None, operation_id: str | None = None) -> dict:
    """Write a distinct failed item and return the evidence needed by its receipt."""
    evidence = error.diagnostic or FailureEvidence(stage, reason)
    result = {"code": error.code, "stage": evidence.stage, "reason_code": evidence.reason_code}
    record("operation.item", "observed", outcome="failed", error_code=error.code,
                      stage=evidence.stage, reason_code=evidence.reason_code, failure_role="primary",
                      source="host.storage", operation_id=operation_id, attrs={"item_index": index})
    return result


@dataclass(frozen=True, slots=True)
class _ContinuousFailure:
    code: str
    stage: str
    reason: str
    first_ms: int
    occurrences: int
    last_ms: int
    attrs: dict
    first_request_id: str | None


def record_background(name: str, target: str, source: str, error: StorageError | None, *,
                      attrs: dict | None = None) -> bool:
    """Observe failure or recovery of an operation that is repeated automatically."""
    writer = _writer_for()
    return writer is not None and writer.record_background(name, target, source, error, attrs=attrs)



class RunLog:
    """Write validated diagnostic events to the current host session."""

    def __init__(self, runtime_id: str | None = None):
        self.runtime_id = runtime_id or str(uuid4())
        self._log: StartupLog | None = None
        self._lock = RLock()
        self._continuous_failures: dict[tuple[str, str], _ContinuousFailure] = {}
        self._closed = False
        self._write_failed = False
        self._lost: dict[str, int] = {}

    def start(self, log: StartupLog) -> None:
        """Bind the session file before any producer starts."""
        self._log = log
        bind(self)

    def record(self, name: str, phase: str, *, outcome: str | None = None, stage: str | None = None,
               duration_ms: float | None = None, error_code: str | None = None,
               reason_code: str | None = None, failure_role: str | None = None,
               source: str | None = None,
               attrs: dict | None = None, attachment: Attachment | None = None,
               initiator: str | None = None, user_visible: bool | None = None,
               correlation: Correlation | None = None, **ids) -> bool:
        """Validate and append one event."""
        try:
            event = build_event(
                name, _correlate(correlation or _correlation.get(), self.runtime_id, ids, initiator, user_visible),
                EventFields(outcome=outcome, stage=stage,
                            duration_ms=None if duration_ms is None else max(0, round(duration_ms)),
                            error_code=error_code, reason_code=reason_code, failure_role=failure_role,
                            node_type=ids.get("node_type"),
                            source=source or _default_source(name), attrs=attrs or {}, attachment=attachment),
                phase=phase)
        except LogEventError as exc:
            logger.warning("AstroPhoto rejected diagnostic event %s: %s", name, exc)
            self._note_lost("invalid_event")
            return False
        return self._append(event)

    def _note_lost(self, reason: str) -> None:
        with self._lock:
            self._lost[reason] = self._lost.get(reason, 0) + 1

    def _append(self, event: LogEvent) -> bool:
        with self._lock:
            if self._closed or self._log is None:
                logger.warning("AstroPhoto cannot write %s: session log is unavailable", event.event_name)
                self._note_lost("shutdown")
                return False
            if not self._log.append_event(_entry(event)):
                self._write_failed = True
                self._note_lost("write_failure")
                return False
            self._write_failed = False
            self._flush_lost(event)
            return True

    def _flush_lost(self, written: LogEvent) -> None:
        """Report earlier write losses once a later record reaches the file."""
        if not self._lost or written.event_name == "logging.records_lost":
            return
        counts, self._lost = self._lost, {}
        try:
            loss = build_event("logging.records_lost", Correlation(self.runtime_id),
                               EventFields(source="diagnostics", outcome="partial", attrs=counts),
                               phase="observed")
        except LogEventError:
            return
        self._log.append_event(_entry(loss))

    def record_background(self, name: str, target: str, source: str, error: StorageError | None, *,
                          attrs: dict | None = None) -> bool:
        """Record the first repeated failure and its eventual recovery."""
        key = (name, target)
        with self._lock:
            previous = self._continuous_failures.get(key)
            if error is None:
                if previous is None:
                    return False
                result = self.record("background.recovered", "observed", outcome="succeeded", source=source,
                                     stage=previous.stage, attrs={
                                         **previous.attrs, **(attrs or {}), "operation": name,
                                         "previous_error_code": previous.code,
                                         "previous_reason_code": previous.reason,
                                         "first_request_id": previous.first_request_id,
                                         "occurrences": previous.occurrences,
                                         "first_observed_ms": previous.first_ms,
                                         "last_observed_ms": previous.last_ms})
                if result:
                    del self._continuous_failures[key]
                return result
            evidence = error.diagnostic
            if evidence is None:
                raise ValueError("A background failure requires specific evidence")
            if previous and (previous.code, previous.stage, previous.reason) == (
                    error.code, evidence.stage, evidence.reason_code):
                self._continuous_failures[key] = replace(
                    previous, occurrences=previous.occurrences + 1, last_ms=now_ms())
                return False
            observed = now_ms()
            observed_attrs = {**(attrs or {}), "occurrences": 1,
                              "first_observed_ms": observed, "last_observed_ms": observed}
            written = self.record(name, "observed", outcome="failed", error_code=error.code,
                                     stage=evidence.stage, reason_code=evidence.reason_code, failure_role="primary",
                                     source=source, attrs=observed_attrs)
            if written:
                correlation = current_correlation()
                self._continuous_failures[key] = _ContinuousFailure(
                    error.code, evidence.stage, evidence.reason_code, observed, 1, observed, observed_attrs,
                    correlation.request_id if correlation is not None else None)
            return written

    def capabilities(self) -> dict:
        """Report session writer availability."""
        with self._lock:
            available = self._log is not None and not self._closed and not self._write_failed
            reason = "store_io_failed" if self._write_failed else "store_not_attached"
            return {"available": available, "reason": None if available else reason}

    def close(self) -> None:
        """Close this runtime's diagnostic writer."""
        with self._lock:
            self._closed = True
            if _bound is self:
                bind(None)


def _entry(event: LogEvent) -> dict[str, object]:
    attributes = event.attrs
    for field in fields(event):
        if field.name in _LOG_ENTRY_FIELDS:
            continue
        if (value := getattr(event, field.name)) is not None:
            attributes[field.name] = value
    if event.attachment is not None:
        attachment = event.attachment
        raw = {"kind": attachment.kind, "text": attachment.text}
        if attachment.original_utf8_bytes is not None:
            raw["original_utf8_bytes"] = attachment.original_utf8_bytes
        attributes["attachment"] = raw
    if event.source != "frontend":
        attributes["component"] = event.source
    source = "mcp" if event.source.startswith("mcp.") else "frontend" if event.source == "frontend" else "backend"
    action = attributes.get("route") or attributes.get("tool_name") or event.event_name.replace(".", " ").capitalize()
    if event.event_name == "frontend.error":
        action = f"Browser {attributes.get('area')} {attributes.get('kind')}"
        if operation := attributes.get("operation"):
            action += f" ({operation})"
    if event.event_name == "background.recovered":
        action = f"{attributes.get('route') or attributes.get('operation')} recovered"
    if event.event_name == "canvas.connection":
        action = f"Canvas connection ({event.stage})"
    if event.event_name == "siril.software":
        action = f"Siril software {attributes.get('action')}"
    if event.event_name == "equipment.change":
        action = f"Equipment {attributes['entity_type']} {attributes['action']}"
    if event.event_name in {"asset.change", "project.change"}:
        action = f"{attributes['entity_type'].replace('_', ' ').capitalize()} {attributes['action'].replace('_', ' ')}"
    if event.event_name in {"operation.queued", "operation.transition", "operation.attempt"}:
        if operation := attributes.get("operation_kind"):
            action = f"{operation.replace('_', ' ').capitalize()} {attributes.get('action') or attributes.get('operation_phase') or 'submission'}"
    if event.event_name == "http.request" and str(action).startswith(("/equipment", "/optical-trains")):
        if operation := attributes.get("action"):
            action = f"{action} ({operation})"
    if step := attributes.get("step"):
        if event.event_name in {"host.startup", "host.shutdown", "mcp.server"}:
            action = f"{action} ({step})"
    body = _EVENT_MESSAGES.get(event.event_name) or \
        f"{action}: {event.outcome or ('in progress' if event.phase == 'progress' else event.phase)}"
    if event.event_name == "logging.records_lost":
        lost = ", ".join(f"{key}={value}" for key, value in sorted(attributes.items())
                          if key in {"queue_full", "write_failure", "shutdown", "invalid_event"} and value)
        body = f"Diagnostic records were lost ({lost or 'unspecified'})"
    if event.error_code is not None:
        body += f" ({event.error_code})"
        if event.stage and event.reason_code:
            body += f" at {event.stage}: {event.reason_code}"
        if validation_type := attributes.get("validation_type"):
            location = attributes.get("validation_location", "input")
            field = attributes.get("validation_field")
            target = f"{location}.{field}" if field else location
            body += f" ({target}: {validation_type})"
        if detail := attributes.get("failure_detail"):
            body += f" ({detail})"
        if event.reason_code == "retired_diagnostics_field":
            body += ". Reload AstroPhoto in the client that sent this report."
    return {
        "timestamp": datetime.fromtimestamp(event.occurred_at_ms / 1000, UTC).isoformat(
            timespec="milliseconds").replace("+00:00", "Z"),
        "severity_text": "WARN" if event.level == "WARNING" else event.level,
        "source": source,
        "event_name": event.event_name,
        "body": body,
        "attributes": attributes,
    }


_LOG_ENTRY_FIELDS = frozenset({"occurred_at_ms", "runtime_id", "source", "event_name", "level", "attrs_json", "attachment"})


def _default_source(name: str) -> str:
    if name.startswith("mcp."):
        return "mcp.tool" if name == "mcp.tool" else "mcp.http" if name != "mcp.server" else "mcp.server"
    if name.startswith("node."):
        return "host.node"
    if name.startswith("operation.") or name == "history.compact":
        return "host.storage"
    if name.startswith("storage.") or name.startswith("host."):
        return "host.lifecycle"
    if name in {"http.request", "http.poll"}:
        return "host.api"
    if name.startswith("frontend."):
        return "frontend"
    if name == "logging.records_lost":
        return "diagnostics"
    return "host"


def _correlate(base: Correlation | None, runtime_id: str, ids: dict, initiator: str | None,
               user_visible: bool | None) -> Correlation:
    values = {
        "runtime_id": runtime_id,
        "initiator": initiator if initiator is not None else (base.initiator if base else "system"),
        "user_visible": user_visible if user_visible is not None else (base.user_visible if base else False),
    }
    for key in ("trace_id", "span_id", "parent_span_id", "prompt_id", "node_id", "operation_id",
                "request_id", "mcp_call_id", "preview_id", "siril_run_id", "siril_result_id"):
        value = ids.get(key)
        if value is None and base is not None:
            value = getattr(base, key)
        values[key] = value
    if values["siril_run_id"] is None and isinstance(ids.get("run_id"), str) and _HEX32.fullmatch(ids["run_id"]):
        values["siril_run_id"] = ids["run_id"]
    return Correlation(**values)
