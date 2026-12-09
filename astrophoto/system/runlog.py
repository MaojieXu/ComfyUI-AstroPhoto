"""The single diagnostic event pipeline shared by every AstroPhoto producer.

Producers only enqueue immutable events. One daemon thread owns the SQLite
store, batch commits, retention and bounded read requests, so no other layer
touches the file. Failures inside the pipeline are counted, summarised into
``logging.records_lost`` and reported through the availability snapshot; they
never interrupt business work.
"""

from __future__ import annotations

import logging
import re
import secrets
import sqlite3
from collections import Counter, deque
from concurrent.futures import Future
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Condition, Event, Thread
from time import monotonic
from uuid import uuid4

from ..core.errors import FailureEvidence, StorageError
from .log_events import (
    Attachment, Correlation, EventFields, LogEvent, LogEventError, build_event,
)
from .log_store import (
    RETENTION_MS, DiagnosticSelector, EvidencePage, LogStore, LogStoreError, SearchFilters, SearchPage,
    diagnostics_reset_blocked,
)

logger = logging.getLogger(__name__)

MAX_QUEUE = 1024
MAX_QUEUE_BYTES = 8 * 1024 * 1024
NORMAL_SHARE = 0.75
MAX_BATCH = 64
MAX_BATCH_BYTES = 1 * 1024 * 1024
DETACH_WAIT_SECONDS = 5
BATCH_WAIT_SECONDS = 0.25
READ_WAIT_SECONDS = 2.0
RETRY_SECONDS = (0.1, 0.2, 0.4, 1.0)
FATAL_REASONS = frozenset({"legacy_files_present", "unsupported_sqlite", "unsupported_filesystem",
                           "store_path_unsafe", "store_schema_invalid"})

_TRACEPARENT = re.compile(r"00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}")
_HEX32 = re.compile(r"[0-9a-f]{32}")

_correlation: ContextVar[Correlation | None] = ContextVar("astrophoto_correlation", default=None)
_writer: ContextVar[RunLog | None] = ContextVar("astrophoto_writer", default=None)
_bound: "RunLog | None" = None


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
           failure_role: str | None = None, cause_event_id: str | None = None, source: str | None = None,
           attrs: dict | None = None, attachment: Attachment | None = None,
           initiator: str | None = None, user_visible: bool | None = None,
           correlation: Correlation | None = None, event_id: str | None = None, **ids) -> str | None:
    """Enqueue one event and return its id when the pipeline accepted it."""
    writer = _writer_for()
    if writer is None:
        return None
    return writer.record(name, phase, outcome=outcome, stage=stage, duration_ms=duration_ms,
                         error_code=error_code, reason_code=reason_code, failure_role=failure_role,
                         cause_event_id=cause_event_id, source=source, attrs=attrs, attachment=attachment,
                         initiator=initiator, user_visible=user_visible, correlation=correlation,
                         event_id=event_id, **ids)


def store_attachment(kind: str, text: str, original_utf8_bytes: int | None = None) -> Attachment:
    """Build a bounded attachment for a failure event produced next to it."""
    return Attachment(kind, text, original_utf8_bytes)


def record_item_failure(error: StorageError, stage: str, reason: str, *,
                        index: int | None = None, operation_id: str | None = None) -> dict:
    """Write a distinct failed item and return the evidence needed by its receipt."""
    evidence = error.diagnostic or FailureEvidence(stage, reason)
    result = {"code": error.code, "stage": evidence.stage, "reason_code": evidence.reason_code}
    event_id = record("operation.item", "observed", outcome="failed", error_code=error.code,
                      stage=evidence.stage, reason_code=evidence.reason_code, failure_role="primary",
                      source="host.storage", operation_id=operation_id, attrs={"item_index": index})
    if event_id is not None:
        result["event_id"] = event_id
    return result


@dataclass(frozen=True, slots=True)
class _ContinuousFailure:
    code: str
    stage: str
    reason: str
    event_id: str
    first_ms: int
    occurrences: int


def record_background(name: str, target: str, source: str, error: StorageError | None, *,
                      attrs: dict | None = None) -> str | None:
    """Observe failure or recovery of an operation that is repeated automatically."""
    writer = _writer_for()
    return None if writer is None else writer.record_background(name, target, source, error, attrs=attrs)


class RunLog:
    """Own the diagnostic queue, writer thread and store for one host runtime."""

    def __init__(self, runtime_id: str | None = None):
        self.runtime_id = runtime_id or str(uuid4())
        self._signing_key = secrets.token_bytes(32)
        self._generation = 0
        self._notification_bootstrap_id: str | None = str(uuid4())
        self._notification_store_id: str | None = None
        self._continuous_failures: dict[tuple[str, str], _ContinuousFailure] = {}
        self._queue: deque[LogEvent] = deque()
        self._queued_bytes = 0
        self._normal = 0
        self._lock = Condition()
        self._reads: deque[tuple[str, object, Future, float]] = deque()
        self._root: Path | None = None
        self._store: LogStore | None = None
        self._state = "unavailable"
        self._stage = "open"
        self._reason = "root_not_verified"
        self._stopping = Event()
        self._worker: Thread | None = None
        self._losses: Counter = Counter()
        self._inflight: dict[str, LogEvent] = {}
        self._pending_items = 0
        self._writing = False
        self._warning_at = float("-inf")
        self._pruned_at = 0.0
        self._fatal = False
        self._detach_request: tuple[Future, float] | None = None

    # -- producer surface -------------------------------------------------

    def record(self, name: str, phase: str, *, outcome: str | None = None, stage: str | None = None,
               duration_ms: float | None = None, error_code: str | None = None,
               reason_code: str | None = None, failure_role: str | None = None,
               cause_event_id: str | None = None, source: str | None = None,
               attrs: dict | None = None, attachment: Attachment | None = None,
               initiator: str | None = None, user_visible: bool | None = None,
               correlation: Correlation | None = None, event_id: str | None = None,
               **ids) -> str | None:
        """Build, validate and enqueue one event; the id only proves receipt."""
        if self._stopping.is_set():
            self._count("shutdown", 1)
            return None
        base = correlation or _correlation.get()
        try:
            event = build_event(
                name,
                _correlate(base, self.runtime_id, ids, initiator, user_visible),
                EventFields(
                    outcome=outcome, stage=stage,
                    duration_ms=None if duration_ms is None else max(0, round(duration_ms)),
                    error_code=error_code, reason_code=reason_code, failure_role=failure_role,
                    cause_event_id=cause_event_id, node_type=ids.get("node_type"), source=source or _default_source(name),
                    attrs=attrs or {}, attachment=attachment,
                ),
                phase=phase,
                event_id=event_id,
            )
        except LogEventError as exc:
            self._count("invalid_event", 1)
            self._warn("AstroPhoto dropped an invalid %s event (%s)", name, exc)
            return None
        return event.event_id if self._enqueue(event) else None

    def record_losses(self, counts: dict[str, int]) -> None:
        """Summarise a loss increment as one diagnostic event."""
        event = build_event(
            "logging.records_lost",
            Correlation(self.runtime_id, initiator="system"),
            EventFields(outcome="partial", source="diagnostics", attrs=dict(counts)),
            phase="observed",
        )
        self._enqueue(event)

    def record_background(self, name: str, target: str, source: str, error: StorageError | None, *,
                          attrs: dict | None = None) -> str | None:
        """Coalesce repeated observations and link the first verified recovery."""
        key = (name, target)
        with self._lock:
            previous = self._continuous_failures.get(key)
            observed = _now_ms()
            if error is None:
                if previous is None:
                    return None
                recovered = self.record(
                    "background.recovered", "observed", outcome="succeeded", source=source, stage=previous.stage,
                    attrs={"failure_event_id": previous.event_id, "occurrences": previous.occurrences},
                )
                if recovered is not None:
                    del self._continuous_failures[key]
                return recovered
            evidence = error.diagnostic
            if evidence is None:
                raise ValueError("A background failure requires specific evidence")
            if (previous is None or observed - previous.first_ms >= RETENTION_MS or
                    (previous.code, previous.stage, previous.reason) != (error.code, evidence.stage, evidence.reason_code)):
                previous = _ContinuousFailure(error.code, evidence.stage, evidence.reason_code, str(uuid4()), observed, 0)
            current = replace(previous, occurrences=previous.occurrences + 1)
            recorded = self.record(
                name, "observed", event_id=current.event_id, outcome="failed", error_code=current.code,
                stage=current.stage, reason_code=current.reason, failure_role="primary", source=source,
                attrs={**(attrs or {}), "occurrences": current.occurrences, "first_observed_ms": current.first_ms,
                       "last_observed_ms": observed},
            )
            if recorded is not None or key in self._continuous_failures:
                self._continuous_failures[key] = current
                if len(self._continuous_failures) > MAX_QUEUE:
                    del self._continuous_failures[next(iter(self._continuous_failures))]
            return recorded

    def _count(self, kind: str, count: int) -> None:
        with self._lock:
            self._losses[kind] += count

    def _enqueue(self, event: LogEvent) -> bool:
        size = event.encode_size()
        with self._lock:
            if self._stopping.is_set() or self._detach_request is not None:
                self._losses["shutdown"] += 1
                return False
            normal = event.failure_role is None and event.event_name != "logging.records_lost"
            over_items = self._pending_items >= MAX_QUEUE
            over_bytes = self._queued_bytes + size > MAX_QUEUE_BYTES
            over_normal = normal and (self._normal >= int(MAX_QUEUE * NORMAL_SHARE)
                                      or self._queued_bytes >= MAX_QUEUE_BYTES * NORMAL_SHARE)
            if over_items or over_bytes or over_normal:
                self._losses["queue_full"] += 1
                self._warn("AstroPhoto diagnostic queue is full; an event was dropped (%s)", event.event_name)
                return False
            self._queue.append(event)
            self._pending_items += 1
            self._queued_bytes += size
            if normal:
                self._normal += 1
            self._lock.notify_all()
            return True

    # -- lifecycle --------------------------------------------------------

    @property
    def root(self) -> Path | None:
        with self._lock:
            return self._root

    def attach(self, root: Path) -> None:
        """Hand one verified Data Root to the diagnostic thread."""
        with self._lock:
            if self._stopping.is_set():
                return
            if self._root == root and self._store is not None:
                return
            self._root = root
            self._state = "opening"
            self._stage = "open"
            self._reason = "opening_store"
            self._fatal = False
            if self._worker is None:
                self._worker = Thread(target=self._run, name="AstroPhoto diagnostics", daemon=True)
                self._worker.start()
            self._lock.notify_all()
        bind(self)

    def detach(self) -> None:
        """Drain accepted events and release the store before the root changes."""
        self._detach()

    def close(self) -> None:
        """Stop accepting events, drain within the batch budget and close the store."""
        self._detach(stop=True)

    def _detach(self, *, stop: bool = False) -> None:
        with self._lock:
            if self._stopping.is_set():
                return
            if stop:
                self._stopping.set()
            if self._worker is None:
                return
            if self._detach_request is None:
                self._detach_request = (Future(), monotonic() + DETACH_WAIT_SECONDS)
            future, _ = self._detach_request
            self._lock.notify_all()
        try:
            future.result(timeout=15)
        except TimeoutError as exc:
            with self._lock:
                if self._detach_request is not None and self._detach_request[0] is future and not stop:
                    self._detach_request = None
                    future.cancel()
                    self._lock.notify_all()
            raise diagnostics_reset_blocked("drain_diagnostics", "request_deadline_exceeded") from exc
        if _bound is self:
            bind(None)

    def flush(self) -> None:
        """Write every accepted event now; used before reading or a root change."""
        with self._lock:
            if not self._lock.wait_for(
                lambda: not (self._pending_items or self._writing or any(self._losses.values())),
                timeout=5,
            ):
                raise TimeoutError("The diagnostic writer did not flush within five seconds")

    def losses(self) -> dict:
        """Return the in-memory loss counters that are not yet summarised."""
        with self._lock:
            return {key: value for key, value in self._losses.items() if value}

    def capabilities(self) -> dict:
        """Publish read availability and its stable reason."""
        with self._lock:
            available = self._state == "available" and self._store is not None
            reason = None if available else self._reason
        return {"available": available, "reason": reason}

    # -- reads ------------------------------------------------------------

    def search(self, filters: SearchFilters) -> SearchPage:
        """Read one bounded page of recent primary failures."""
        return self._read("search", filters, filters.limit)

    def get(self, selector: DiagnosticSelector) -> EvidencePage:
        """Read one bounded page of a diagnostic selector."""
        return self._read("get", selector, 50)

    def range_events(self, since_ms: int, until_ms: int, limit: int) -> list[dict]:
        """Read an ascending event slice for a bounded export."""
        return self.export_events(since_ms, until_ms, limit, None)[0]

    def export_events(self, since_ms: int, until_ms: int, limit: int,
                      selector: DiagnosticSelector | None) -> tuple[list[dict], list[dict]]:
        """Read the export selection and its retention and loss notes."""
        return self._invoke("range", (since_ms, until_ms, limit, selector), "range")

    def export_snapshot(self) -> tuple[int, int | None, int | None, int | None]:
        """Get the archive's upper event sequence on the owner thread."""
        return self._invoke("export_snapshot", None, "export")

    def export_page(self, since_ms: int, until_ms: int | None, selector: DiagnosticSelector | None,
                    snapshot: int, after: tuple[int, int] | None):
        """Read one bounded page of the archive selection."""
        return self._invoke("export_page", (since_ms, until_ms, selector, snapshot, after), "export")

    def store_generation(self) -> int:
        """Read the active store generation for a request spanning multiple reads."""
        with self._lock:
            if self._store is None or self._detach_request is not None:
                raise StorageError("DIAGNOSTICS_UNAVAILABLE", "The diagnostics store is not attached",
                                   details={"stage": "export", "reason_code": "store_changed"})
            return self._generation

    def notification_generation(self) -> str:
        """Identify the data generation even while diagnostics are temporarily unavailable."""
        return self.notification_identity()["notification_generation"]

    def notification_identity(self) -> dict[str, str | None]:
        """Expose the current store generation and its pre-attachment alias atomically."""
        with self._lock:
            return {
                "notification_generation": self._notification_store_id or self._notification_bootstrap_id or self.runtime_id,
                "notification_alias": self._notification_bootstrap_id if self._notification_store_id is not None else None,
            }

    def reset_notification_generation(self) -> None:
        """Stop accepting reports from a committed, replaced Data Root."""
        with self._lock:
            self._notification_bootstrap_id = str(uuid4())
            self._notification_store_id = None
            self._continuous_failures.clear()

    def attachment(self, event_id: str) -> bytes | None:
        """Read one stored attachment body on the diagnostic thread."""
        return self._invoke("attachment", event_id, "attachment")

    def queued(self, event_id: str) -> LogEvent | None:
        """Find an event that is accepted but not yet committed."""
        with self._lock:
            found = next((event for event in self._queue if event.event_id == event_id), None)
            return found if found is not None else self._inflight.get(event_id)

    def submit_report(self, event: LogEvent, generation: str | None = None) -> str:
        """Compare and accept a browser report on the diagnostic thread."""
        return self._invoke("report", (event, generation), "report")

    def _accept_report(self, store: LogStore, event: LogEvent, generation: str | None) -> str:
        existing = store.report_identity(event.event_id)
        with self._lock:
            if self._detach_request is not None or self._stopping.is_set():
                raise LogStoreError("store_closing", "report")
            if self._state != "available":
                raise LogStoreError(self._reason or "store_io_failed", "report")
            if generation is not None and generation not in {store.store_id, self._notification_bootstrap_id}:
                raise StorageError("TARGET_INSTANCE_MISMATCH", "This notification belongs to a previous diagnostic store",
                                   diagnostic=FailureEvidence("report_notification", "store_changed"))
            queued = self.queued(event.event_id)
            if existing is None and queued is not None:
                existing = _report_identity(queued)
            if existing is not None:
                if existing == _report_identity(event):
                    return "duplicate"
                raise StorageError("IDEMPOTENCY_CONFLICT",
                                   "This event id is already used by a different diagnostic record",
                                   details={"event_id": event.event_id})
            if not self._enqueue(event):
                raise LogStoreError("report_queue_full", "report")
        return "accepted"


    def _invoke(self, kind: str, payload, stage: str):
        deadline = monotonic() + READ_WAIT_SECONDS
        future: Future = Future()
        with self._lock:
            if self._state != "available" or self._store is None or self._detach_request is not None:
                raise StorageError("DIAGNOSTICS_UNAVAILABLE", "Diagnostics are not readable",
                                   details={"stage": self._stage, "reason_code": self._reason})
            self._reads.append((kind, payload, future, deadline))
            self._lock.notify_all()
        try:
            return future.result(timeout=max(0.0, deadline - monotonic()) + 0.5)
        except TimeoutError as exc:
            with self._lock:
                self._reads = deque(item for item in self._reads if item[2] is not future)
            raise StorageError("DIAGNOSTICS_UNAVAILABLE", "The diagnostic query expired",
                               details={"stage": stage, "reason_code": "request_deadline_exceeded"}) from exc
        except LogStoreError as exc:
            if exc.reason == "invalid_cursor":
                raise StorageError("INVALID_REQUEST",
                                   "The diagnostic cursor is invalid or out of scope; start from the first page",
                                   details={"stage": exc.stage, "reason_code": exc.reason}) from exc
            raise StorageError("DIAGNOSTICS_UNAVAILABLE", "The diagnostic store could not be read",
                               details={"stage": exc.stage, "reason_code": exc.reason}) from exc

    def _read(self, kind: str, payload, limit: int):
        return self._invoke(kind, payload, kind)

    # -- writer thread ----------------------------------------------------

    def _run(self) -> None:
        retry = 0
        while True:
            with self._lock:
                work = bool(self._queue) or bool(self._reads) or any(self._losses.values())
                detach = self._detach_request
                close_requested = detach is not None and (
                    not work or self._store is None or monotonic() >= detach[1])
                needs_open = self._store is None and self._root is not None and not self._fatal
                maintenance_due = self._store is not None and monotonic() - self._pruned_at >= 60
                if not close_requested and not work and not needs_open and not maintenance_due:
                    self._lock.wait(BATCH_WAIT_SECONDS)
                    continue
                store = self._store
                root = self._root
                if not close_requested and store is None and (root is None or self._fatal):
                    self._lock.wait(BATCH_WAIT_SECONDS)
                    continue
                if not close_requested and store is not None:
                    read = self._reads.popleft() if self._reads else None
                    batch = self._take_batch()
                    losses = {key: value for key, value in self._losses.items() if value}
                    self._losses.clear()
                    self._writing = bool(batch or losses)
            if close_requested:
                if self._finish_detach(detach[0]):
                    return
                continue
            if store is None:
                if self._open(root) is None:
                    with self._lock:
                        self._lock.wait(RETRY_SECONDS[min(retry, 3)])
                    retry += 1
                else:
                    retry = 0
                continue
            try:
                retry = self._serve(store, read, batch, losses, retry)
            finally:
                with self._lock:
                    self._writing = False
                    self._lock.notify_all()

    def _open(self, root: Path) -> LogStore | None:
        try:
            store = LogStore.open(root, runtime_id=self.runtime_id, generation=self._generation + 1,
                                  signing_key=self._signing_key)
        except LogStoreError as exc:
            with self._lock:
                self._state = "unavailable"
                self._stage = exc.stage
                self._reason = exc.reason
                self._fatal = exc.reason in FATAL_REASONS
            self._warn("AstroPhoto diagnostics are unavailable (%s during %s)", exc.reason, exc.stage)
            return None
        except Exception as exc:
            with self._lock:
                self._state = "unavailable"
                self._stage = "open"
                self._reason = "store_io_failed"
                self._fatal = False
            self._warn("AstroPhoto diagnostics could not open (%s)", type(exc).__name__)
            return None
        with self._lock:
            self._store = store
            self._generation = store.generation
            if self._notification_store_id is not None and self._notification_store_id != store.store_id:
                self._notification_bootstrap_id = None
                self._continuous_failures.clear()
            self._notification_store_id = store.store_id
            self._state = "available"
            self._reason = None
            self._stage = "search"
            self._fatal = False
            self._pruned_at = 0.0
        return store

    def _serve(self, store: LogStore, read, batch: list[LogEvent], losses: dict,
               retry: int) -> int:
        if read is not None:
            kind, payload, future, deadline = read
            try:
                if monotonic() > deadline:
                    raise LogStoreError("request_deadline_exceeded", kind)
                result = self._accept_report(store, *payload) if kind == "report" else _dispatch_read(store, kind, payload)
                future.set_result(result)
            except (LogStoreError, StorageError) as exc:
                future.set_exception(exc)
            except Exception as exc:
                future.set_exception(LogStoreError("store_io_failed", kind))
                self._warn("AstroPhoto diagnostic read failed (%s)", type(exc).__name__)
        persisted_losses = False
        try:
            if losses:
                event = None
                if batch or not losses.get("shutdown"):
                    event = build_event(
                        "logging.records_lost",
                        Correlation(self.runtime_id, initiator="system"),
                        EventFields(outcome="partial", source="diagnostics", attrs=losses),
                        phase="observed",
                    )
                store.record_losses(event, losses)
                persisted_losses = True
            if batch:
                store.append_batch(batch)
                with self._lock:
                    for event in batch:
                        self._release_event(event)
        except LogStoreError as exc:
            with self._lock:
                for event in reversed(batch):
                    self._queue.appendleft(event)
                    self._inflight.pop(event.event_id, None)
                if not persisted_losses:
                    for key, value in losses.items():
                        self._losses[key] += value
                self._stage = exc.stage
                if exc.reason in {"checkpoint_blocked", "capacity_exhausted", "store_io_failed"}:
                    self._reason = exc.reason
                    self._state = "unavailable"
            self._warn("AstroPhoto diagnostics paused (%s during %s)", exc.reason, exc.stage)
            with self._lock:
                self._lock.wait(RETRY_SECONDS[min(retry, 3)])
            return retry + 1
        except Exception as exc:
            self._warn("AstroPhoto diagnostic write failed (%s)", type(exc).__name__)
            with self._lock:
                if self._detach_request is not None and not self._stopping.is_set():
                    future, _ = self._detach_request
                    self._detach_request = None
                    for event in reversed(batch):
                        self._queue.appendleft(event)
                        self._inflight.pop(event.event_id, None)
                    if not persisted_losses:
                        self._losses.update(losses)
                    future.set_exception(diagnostics_reset_blocked("drain_diagnostics", "store_io_failed"))
                    return retry + 1
                for event in batch:
                    self._release_event(event)
                if not persisted_losses:
                    self._losses.update(losses)
                self._losses["write_failure"] += len(batch)
                self._lock.wait(RETRY_SECONDS[min(retry, 3)])
            return retry + 1
        with self._lock:
            if self._state == "unavailable" and (batch or losses):
                self._state = "available"
                self._reason = None
        if monotonic() - self._pruned_at >= 60:
            self._pruned_at = monotonic()
            try:
                store.prune(_now_ms())
            except Exception as exc:
                self._warn("AstroPhoto diagnostic cleanup failed (%s)", type(exc).__name__)
        return 0

    def _take_batch(self) -> list[LogEvent]:
        batch: list[LogEvent] = []
        size = 0
        while self._queue and len(batch) < MAX_BATCH:
            event = self._queue[0]
            event_size = event.encode_size()
            if batch and size + event_size > MAX_BATCH_BYTES:
                break
            self._queue.popleft()
            batch.append(event)
            self._inflight[event.event_id] = event
            size += event_size
        return batch

    def _release_event(self, event: LogEvent) -> None:
        self._inflight.pop(event.event_id, None)
        self._pending_items -= 1
        self._queued_bytes -= event.encode_size()
        if event.failure_role is None and event.event_name != "logging.records_lost":
            self._normal -= 1

    def _finish_detach(self, future: Future) -> bool:
        """Close on the owning thread before allowing the data root to move."""
        with self._lock:
            if self._detach_request is None or self._detach_request[0] is not future:
                return False
            stopping = self._stopping.is_set()
            store = self._store
            if not stopping and (self._pending_items or any(self._losses.values())):
                self._detach_request = None
                future.set_exception(diagnostics_reset_blocked("drain_diagnostics", self._reason or "request_deadline_exceeded"))
                self._lock.notify_all()
                return False
        if store is not None and not stopping:
            try:
                store.checkpoint_for_reset()
            except (LogStoreError, OSError, sqlite3.Error) as exc:
                with self._lock:
                    if self._detach_request is not None and self._detach_request[0] is future:
                        self._detach_request = None
                        future.set_exception(diagnostics_reset_blocked(
                            "checkpoint_diagnostics", getattr(exc, "reason", "store_io_failed")))
                        self._lock.notify_all()
                return False
        with self._lock:
            if self._detach_request is None or self._detach_request[0] is not future:
                return False
            pending = self._pending_items
            for kind, _, read, _ in self._reads:
                read.set_exception(LogStoreError("store_changed", kind))
            store, self._store = self._store, None
            self._state, self._stage, self._reason = "unavailable", "close", "store_closing"
            self._queue.clear()
            self._reads.clear()
            self._queued_bytes = self._normal = self._pending_items = 0
        try:
            if store is not None:
                store.close()
        except Exception as exc:
            error = exc
        else:
            error = None
        with self._lock:
            stopping = self._stopping.is_set()
            self._root = None
            self._reason = "store_not_attached"
            self._losses.clear()
            self._detach_request = None
            if not future.cancelled():
                if error is None:
                    future.set_result(None)
                else:
                    future.set_exception(diagnostics_reset_blocked("close_diagnostics", "store_io_failed"))
            self._lock.notify_all()
        if pending:
            self._warn("AstroPhoto dropped %s diagnostic events while closing the store", pending)
        return stopping

    def _warn(self, message: str, *detail) -> None:
        now = monotonic()
        with self._lock:
            if now - self._warning_at < 30:
                return
            self._warning_at = now
        logger.warning(message, *detail)


def _dispatch_read(store: LogStore, kind: str, payload):
    if kind == "export_snapshot":
        return store.export_snapshot()
    if kind == "export_page":
        return store.export_page(*payload)
    if kind == "search":
        return store.search(payload)
    if kind == "get":
        return store.get(payload)
    if kind == "range":
        return store.range_events(*payload)
    if kind == "attachment":
        return store.attachment(payload)
    raise LogStoreError("invalid_selector", kind)


def _report_identity(event: LogEvent) -> tuple:
    return (event.source, event.event_name, event.request_id, event.operation_id, event.prompt_id,
            event.node_id, event.error_code, event.stage, event.reason_code, event.attrs)


def _now_ms() -> int:
    from .log_events import now_ms
    return now_ms()


def _default_source(name: str) -> str:
    if name.startswith("mcp.") or name == "operation.receipt":
        return "mcp.tool" if name == "mcp.tool" else "mcp.http" if name != "mcp.server" else "mcp.server"
    if name.startswith("node."):
        return "host.node"
    if name.startswith("operation.") or name == "history.compact":
        return "host.storage"
    if name.startswith("storage.") or name.startswith("host."):
        return "host.lifecycle"
    if name == "http.request":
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
