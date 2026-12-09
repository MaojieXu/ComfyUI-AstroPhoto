"""The one SQLite diagnostic store: schema, batches, retention and reads.

The store is owned by the single diagnostics thread inside ``RunLog``. Every
method runs on that thread, so the connection has no concurrent users.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import sqlite3
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from uuid import uuid4

from filelock import FileLock, Timeout

from ..core.errors import StorageError
from ..core.paths import checked_path
from .log_events import LogEvent, now_ms

MAX_LOG_BYTES = 500_000_000
RETENTION_MS = 14 * 24 * 60 * 60 * 1000
PAGE_SIZE = 4096
MAX_PAGE_COUNT = 59000
MAINTENANCE_PAGES = 256
STORE_FILE = "diagnostics.sqlite3"
LEGACY_DIRECTORIES = ("host", "mcp", "siril")
RESET_STAGING = ".reset-staging"
MIN_SQLITE = (3, 38, 0)
MAX_PAGE_ITEMS = 50
READ_SLICE_SECONDS = 0.1
CURSOR_SECONDS = 15 * 60

SCHEMA = """
BEGIN;
CREATE TABLE log_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE CHECK (length(event_id) = 36),
    occurred_at_ms INTEGER NOT NULL CHECK (occurred_at_ms >= 0),
    ingested_at_ms INTEGER NOT NULL CHECK (ingested_at_ms >= 0),
    runtime_id TEXT NOT NULL CHECK (length(runtime_id) = 36),
    source TEXT NOT NULL CHECK (source IN (
        'host', 'host.lifecycle', 'host.api', 'host.storage', 'host.node',
        'host.siril', 'host.preview', 'mcp.server', 'mcp.tool', 'mcp.http',
        'frontend', 'diagnostics'
    )),
    event_name TEXT NOT NULL CHECK (length(event_name) BETWEEN 1 AND 96),
    level TEXT NOT NULL CHECK (level IN ('INFO', 'WARNING', 'ERROR')),
    phase TEXT NOT NULL CHECK (phase IN ('started', 'progress', 'finished', 'observed')),
    outcome TEXT CHECK (outcome IN (
        'accepted', 'succeeded', 'failed', 'denied', 'rejected', 'cancelled', 'partial',
        'unconfirmed', 'deferred', 'reported'
    )),
    stage TEXT CHECK (length(stage) BETWEEN 1 AND 64),
    duration_ms INTEGER CHECK (duration_ms IS NULL OR (duration_ms >= 0 AND phase = 'finished')),
    initiator TEXT NOT NULL CHECK (initiator IN ('user', 'agent', 'system', 'unknown')),
    user_visible INTEGER NOT NULL DEFAULT 0 CHECK (user_visible IN (0, 1)),
    failure_role TEXT CHECK (failure_role IN ('primary', 'propagated')),
    error_code TEXT CHECK (length(error_code) BETWEEN 1 AND 64),
    reason_code TEXT CHECK (length(reason_code) BETWEEN 1 AND 64),
    trace_id TEXT CHECK (length(trace_id) = 32),
    span_id TEXT CHECK (length(span_id) = 16),
    parent_span_id TEXT CHECK (length(parent_span_id) = 16),
    prompt_id TEXT CHECK (length(prompt_id) BETWEEN 1 AND 128),
    node_id TEXT CHECK (length(node_id) BETWEEN 1 AND 128),
    node_type TEXT CHECK (length(node_type) BETWEEN 1 AND 128),
    operation_id TEXT CHECK (length(operation_id) = 36),
    request_id TEXT CHECK (length(request_id) = 36),
    mcp_call_id TEXT CHECK (length(mcp_call_id) = 36),
    preview_id TEXT CHECK (length(preview_id) = 36),
    siril_run_id TEXT CHECK (length(siril_run_id) = 32 AND siril_run_id NOT GLOB '*[^0-9a-f]*'),
    siril_result_id TEXT CHECK (length(siril_result_id) = 36),
    cause_event_id TEXT CHECK (length(cause_event_id) = 36 AND cause_event_id <> event_id),
    attrs_json TEXT NOT NULL DEFAULT '{}' CHECK (
        length(CAST(attrs_json AS BLOB)) <= 2048
        AND CASE WHEN json_valid(attrs_json) THEN json_type(attrs_json) = 'object' ELSE 0 END
    ),
    CHECK ((phase IN ('finished', 'observed')) = (outcome IS NOT NULL)),
    CHECK (outcome IS NULL OR outcome NOT IN ('failed', 'denied', 'rejected', 'unconfirmed') OR failure_role IS NOT NULL),
    CHECK (outcome IS NOT 'partial' OR event_name = 'logging.records_lost' OR failure_role IS NOT NULL),
    CHECK (event_name <> 'logging.records_lost' OR
           (source = 'diagnostics' AND phase = 'observed' AND outcome IS 'partial' AND failure_role IS NULL)),
    CHECK (failure_role IS NULL OR COALESCE(outcome IN ('failed', 'denied', 'rejected', 'partial', 'unconfirmed'), 0)),
    CHECK ((failure_role IS NULL AND outcome IS NOT 'reported')
           OR (stage IS NOT NULL AND error_code IS NOT NULL AND reason_code IS NOT NULL)),
    CHECK (outcome IS NOT 'reported' OR phase = 'observed'),
    CHECK ((failure_role IS 'propagated') = (cause_event_id IS NOT NULL)),
    CHECK (span_id IS NULL OR trace_id IS NOT NULL),
    CHECK (parent_span_id IS NULL OR (span_id IS NOT NULL AND parent_span_id <> span_id))
) STRICT;

CREATE TABLE log_attachments (
    attachment_id INTEGER PRIMARY KEY,
    event_seq INTEGER NOT NULL UNIQUE REFERENCES log_events(seq) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind = 'siril_output_tail'),
    payload BLOB NOT NULL CHECK (length(payload) BETWEEN 1 AND 131072),
    was_truncated INTEGER NOT NULL CHECK (was_truncated IN (0, 1)),
    original_utf8_bytes INTEGER CHECK (original_utf8_bytes >= length(payload)),
    CHECK (original_utf8_bytes IS NULL OR was_truncated = (original_utf8_bytes > length(payload)))
) STRICT;

CREATE TABLE log_meta (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    log_store_id TEXT NOT NULL UNIQUE CHECK (length(log_store_id) = 36),
    last_pruned_at_ms INTEGER CHECK (last_pruned_at_ms >= 0),
    time_cutoff_ms INTEGER CHECK (time_cutoff_ms >= 0),
    capacity_cutoff_ms INTEGER CHECK (capacity_cutoff_ms >= 0),
    capacity_cutoff_seq INTEGER CHECK (capacity_cutoff_seq > 0),
    lost_queue_full INTEGER NOT NULL DEFAULT 0 CHECK (lost_queue_full >= 0),
    lost_write_failure INTEGER NOT NULL DEFAULT 0 CHECK (lost_write_failure >= 0),
    lost_invalid_event INTEGER NOT NULL DEFAULT 0 CHECK (lost_invalid_event >= 0),
    lost_shutdown INTEGER NOT NULL DEFAULT 0 CHECK (lost_shutdown >= 0),
    CHECK ((capacity_cutoff_ms IS NULL) = (capacity_cutoff_seq IS NULL))
) STRICT;

CREATE INDEX ix_logs_time ON log_events(occurred_at_ms, seq);
CREATE INDEX ix_logs_failures ON log_events(occurred_at_ms DESC, seq DESC) WHERE failure_role = 'primary';
CREATE INDEX ix_logs_failure_source ON log_events(source, occurred_at_ms DESC, seq DESC) WHERE failure_role = 'primary';
CREATE INDEX ix_logs_failure_code ON log_events(error_code, occurred_at_ms DESC, seq DESC) WHERE failure_role = 'primary';
CREATE INDEX ix_logs_prompt ON log_events(prompt_id, occurred_at_ms, seq) WHERE prompt_id IS NOT NULL;
CREATE INDEX ix_logs_prompt_node ON log_events(prompt_id, node_id, occurred_at_ms, seq) WHERE prompt_id IS NOT NULL AND node_id IS NOT NULL;
CREATE INDEX ix_logs_trace ON log_events(trace_id, occurred_at_ms, seq) WHERE trace_id IS NOT NULL;
CREATE INDEX ix_logs_operation ON log_events(operation_id, occurred_at_ms, seq) WHERE operation_id IS NOT NULL;
CREATE INDEX ix_logs_request ON log_events(request_id, occurred_at_ms, seq) WHERE request_id IS NOT NULL;
CREATE INDEX ix_logs_mcp_call ON log_events(mcp_call_id, occurred_at_ms, seq) WHERE mcp_call_id IS NOT NULL;
CREATE INDEX ix_logs_preview ON log_events(preview_id, occurred_at_ms, seq) WHERE preview_id IS NOT NULL;
CREATE INDEX ix_logs_siril_run ON log_events(siril_run_id, occurred_at_ms, seq) WHERE siril_run_id IS NOT NULL;
CREATE INDEX ix_logs_siril_result ON log_events(siril_result_id, occurred_at_ms, seq) WHERE siril_result_id IS NOT NULL;
CREATE INDEX ix_logs_cause ON log_events(cause_event_id, occurred_at_ms, seq) WHERE cause_event_id IS NOT NULL;

PRAGMA user_version = 1;
COMMIT;
"""

# Columns written for one event, in statement order.
_COLUMNS = (
    "event_id", "occurred_at_ms", "runtime_id", "source", "event_name", "level", "phase", "outcome",
    "stage", "duration_ms", "initiator", "user_visible", "failure_role", "error_code", "reason_code",
    "trace_id", "span_id", "parent_span_id", "prompt_id", "node_id", "node_type", "operation_id",
    "request_id", "mcp_call_id", "preview_id", "siril_run_id", "siril_result_id", "cause_event_id",
    "attrs_json",
)
_INSERT = (f"INSERT INTO log_events ({', '.join(_COLUMNS)}, ingested_at_ms) "
           f"VALUES ({', '.join('?' for _ in _COLUMNS)}, ?) ON CONFLICT(event_id) DO NOTHING")
_SELECT = ("SELECT seq, " + ", ".join(_COLUMNS) + ", ingested_at_ms FROM log_events")
_ID_COLUMNS = ("trace_id", "prompt_id", "node_id", "operation_id", "request_id", "mcp_call_id",
               "preview_id", "siril_run_id", "siril_result_id", "span_id", "parent_span_id")
_SEARCH_ID_COLUMNS = ("trace_id", "prompt_id", "node_id", "operation_id", "request_id", "mcp_call_id",
                      "preview_id", "siril_run_id", "siril_result_id")
_SELECTOR_COLUMNS = {
    "event_id": "event_id",
    "trace_id": "trace_id",
    "prompt_id": "prompt_id",
    "operation_id": "operation_id",
    "request_id": "request_id",
    "mcp_call_id": "mcp_call_id",
    "preview_id": "preview_id",
    "siril_run_id": "siril_run_id",
    "siril_result_id": "siril_result_id",
}


class LogStoreError(Exception):
    """The store cannot serve a request; ``reason`` is a published availability reason."""

    def __init__(self, reason: str, stage: str):
        self.reason = reason
        self.stage = stage
        super().__init__(f"{reason} during {stage}")


def diagnostics_reset_blocked(stage: str, reason: str) -> StorageError:
    """Explain which diagnostic prerequisite prevented the storage reset."""
    return StorageError("DIAGNOSTICS_RESET_BLOCKED", f"Storage reset stopped during {stage}: {reason}",
                        details={"stage": stage, "reason_code": reason})


@dataclass(frozen=True, slots=True)
class SearchFilters:
    since_ms: int
    until_ms: int
    scope: str = "failures"
    source: str | None = None
    error_code: str | None = None
    limit: int = 20
    cursor: str | None = None
    default_since: bool = False
    default_until: bool = False


@dataclass(frozen=True, slots=True)
class DiagnosticSelector:
    kind: str
    id: str
    node_id: str | None = None
    occurred_at_ms: int | None = None
    cursor: str | None = None


@dataclass(frozen=True, slots=True)
class BatchResult:
    inserted: int
    duplicates: int


@dataclass(frozen=True, slots=True)
class RetentionResult:
    deleted: int
    time_cutoff_ms: int | None
    capacity_cutoff_ms: int | None


@dataclass(frozen=True, slots=True)
class EvidenceNote:
    code: str
    event_id: str | None = None
    id_kind: str | None = None
    id: str | None = None

    def as_dict(self) -> dict:
        return {key: value for key, value in
                (("code", self.code), ("event_id", self.event_id),
                 ("id_kind", self.id_kind), ("id", self.id)) if value is not None}


@dataclass(frozen=True, slots=True)
class SearchPage:
    items: list[dict]
    next_cursor: str | None
    evidence_notes: list[dict]


@dataclass(frozen=True, slots=True)
class EvidencePage:
    status: str
    events: list[dict]
    next_cursor: str | None
    evidence_notes: list[dict]
    operation_id: str | None = None


def _event_values(event: LogEvent, ingested_at_ms: int) -> tuple:
    return (event.event_id, event.occurred_at_ms, event.runtime_id, event.source, event.event_name,
            event.level, event.phase, event.outcome, event.stage, event.duration_ms, event.initiator,
            int(event.user_visible), event.failure_role, event.error_code, event.reason_code,
            event.trace_id, event.span_id, event.parent_span_id, event.prompt_id, event.node_id,
            event.node_type, event.operation_id, event.request_id, event.mcp_call_id, event.preview_id,
            event.siril_run_id, event.siril_result_id, event.cause_event_id, event.attrs_json,
            ingested_at_ms)


def _encode_cursor(key: bytes, payload: dict) -> str:
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    signature = hmac.new(key, body, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(body).decode("ascii").rstrip("=") + "." + \
        base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")


def _decode_cursor(key: bytes, token: str) -> dict:
    try:
        body_part, signature_part = token.split(".", 1)
        body = base64.urlsafe_b64decode(body_part + "=" * (-len(body_part) % 4))
        signature = base64.urlsafe_b64decode(signature_part + "=" * (-len(signature_part) % 4))
    except (ValueError, TypeError) as exc:
        raise LogStoreError("invalid_cursor", "cursor") from exc
    if not hmac.compare_digest(signature, hmac.new(key, body, hashlib.sha256).digest()):
        raise LogStoreError("invalid_cursor", "cursor")
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise LogStoreError("invalid_cursor", "cursor") from exc
    return payload if isinstance(payload, dict) else {}


class LogStore:
    """Own the diagnostic SQLite file for one verified Data Root."""

    def __init__(self, root: Path, conn: sqlite3.Connection, lock: FileLock, *, runtime_id: str,
                 generation: int, signing_key: bytes, store_id: str):
        self.root = root
        self._conn = conn
        self._lock = lock
        self.runtime_id = runtime_id
        self.generation = generation
        self.store_id = store_id
        self._key = signing_key
        self._deadline = 0.0
        self._closed = False
        conn.set_progress_handler(self._progress, 2000)

    @classmethod
    def open(cls, root: Path, *, runtime_id: str, generation: int, signing_key: bytes) -> "LogStore":
        """Open, validate and initialize the store for one verified Data Root."""
        if sqlite3.sqlite_version_info < MIN_SQLITE:
            raise LogStoreError("unsupported_sqlite", "open")
        logs = checked_path(root / "runtime/logs")
        for name in LEGACY_DIRECTORIES:
            legacy = logs / name
            try:
                legacy.lstat()
            except FileNotFoundError:
                continue
            raise LogStoreError("legacy_files_present", "open")
        store = checked_path(logs / STORE_FILE)
        _check_regular_or_missing(store)
        for suffix in ("-wal", "-shm", "-journal"):
            _check_regular_or_missing(Path(str(store) + suffix))
        lock = FileLock(str(checked_path(root / "runtime/locks/diagnostics.lock")), timeout=0)
        try:
            lock.acquire()
        except Timeout as exc:
            raise LogStoreError("store_lock_held", "open") from exc
        try:
            conn = sqlite3.connect(str(store), isolation_level=None, timeout=0.1)
            try:
                conn.execute(f"PRAGMA page_size={PAGE_SIZE}")
                if not store.exists() or store.stat().st_size == 0:
                    conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
                conn.execute(f"PRAGMA max_page_count={MAX_PAGE_COUNT}")
                if conn.execute("PRAGMA max_page_count").fetchone()[0] != MAX_PAGE_COUNT:
                    raise LogStoreError("store_io_failed", "open")
                conn.execute("PRAGMA locking_mode=EXCLUSIVE")
                if conn.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() != "wal":
                    raise LogStoreError("unsupported_filesystem", "open")
                conn.execute("PRAGMA cache_spill=OFF")
                conn.execute("PRAGMA wal_autocheckpoint=0")
                conn.execute("PRAGMA journal_size_limit=0")
                conn.execute("PRAGMA synchronous=FULL")
                conn.execute("PRAGMA temp_store=MEMORY")
                conn.execute("PRAGMA foreign_keys=ON")
                version = conn.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    conn.executescript(SCHEMA)
                elif version != 1:
                    raise LogStoreError("store_schema_invalid", "open")
                if conn.execute("PRAGMA user_version").fetchone()[0] != 1:
                    raise LogStoreError("store_schema_invalid", "open")
                store_id = cls._initialize_meta(conn)
                instance = cls(root, conn, lock, runtime_id=runtime_id, generation=generation,
                               signing_key=signing_key, store_id=store_id)
                instance._verify_files()
                return instance
            except BaseException:
                conn.close()
                raise
        except BaseException:
            lock.release()
            raise

    @staticmethod
    def _initialize_meta(conn: sqlite3.Connection) -> str:
        row = conn.execute("SELECT log_store_id FROM log_meta WHERE singleton = 1").fetchone()
        if row is not None:
            return row[0]
        store_id = str(uuid4())
        conn.execute("INSERT INTO log_meta (singleton, log_store_id) VALUES (1, ?)", (store_id,))
        return store_id

    def _verify_files(self) -> None:
        page_count = self._conn.execute("PRAGMA page_count").fetchone()[0]
        if page_count > MAX_PAGE_COUNT:
            raise LogStoreError("store_io_failed", "open")
        if self._conn.execute("PRAGMA page_size").fetchone()[0] != PAGE_SIZE:
            raise LogStoreError("store_io_failed", "open")

    # -- writes -----------------------------------------------------------

    def _progress(self) -> int:
        return 1 if self._deadline and monotonic() > self._deadline else 0

    def _checkpoint(self) -> None:
        wal = Path(str(checked_path(self.root / "runtime/logs" / STORE_FILE)) + "-wal")
        try:
            size = wal.stat().st_size
        except FileNotFoundError:
            size = 0
        if size:
            busy = self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
            try:
                size = wal.stat().st_size
            except FileNotFoundError:
                size = 0
            if busy or size:
                raise LogStoreError("checkpoint_blocked", "write")

    def _check_write_budget(self) -> None:
        self._checkpoint()
        page_count = self._conn.execute("PRAGMA page_count").fetchone()[0]
        freelist = self._conn.execute("PRAGMA freelist_count").fetchone()[0]
        if page_count - freelist >= MAX_PAGE_COUNT - MAINTENANCE_PAGES:
            raise LogStoreError("capacity_exhausted", "write")

    def append_batch(self, events: list[LogEvent]) -> BatchResult:
        """Commit one bounded batch of events and their attachments atomically."""
        if not events:
            return BatchResult(0, 0)
        inserted = duplicates = 0
        try:
            self._check_write_budget()
        except LogStoreError as exc:
            if exc.reason != "capacity_exhausted":
                raise
            self.prune(now_ms())
            self._check_write_budget()
        ingested = now_ms()
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            for event in events:
                cursor = self._conn.execute(_INSERT, _event_values(event, ingested))
                if cursor.rowcount == 0:
                    if (event.event_name in {"storage.open", "history.compact", "canvas.cache_sync"}
                            and event.failure_role == "primary"):
                        self._conn.execute(
                            "UPDATE log_events SET attrs_json = ? WHERE event_id = ? AND event_name = ?"
                            " AND json_extract(attrs_json, '$.occurrences') < json_extract(?, '$.occurrences')",
                            (event.attrs_json, event.event_id, event.event_name, event.attrs_json),
                        )
                    duplicates += 1
                    continue
                inserted += 1
                if event.attachment is not None:
                    payload = event.attachment.payload()
                    original = event.attachment.original_utf8_bytes
                    self._conn.execute(
                        "INSERT INTO log_attachments (event_seq, kind, payload, was_truncated, original_utf8_bytes)"
                        " VALUES (?, ?, ?, ?, ?)",
                        (cursor.lastrowid, event.attachment.kind, payload, 0, original))
            self._conn.commit()
        except sqlite3.Error as exc:
            self._conn.rollback()
            if getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL:
                self.prune(now_ms(), reserve_pages=MAINTENANCE_PAGES * 4)
                raise LogStoreError("capacity_exhausted", "write") from exc
            raise
        except BaseException:
            self._conn.rollback()
            raise
        return BatchResult(inserted, duplicates)

    def record_losses(self, event: LogEvent | None, counts: dict[str, int]) -> LogEvent | None:
        """Persist one loss summary and its counters in the same transaction."""
        if not counts:
            return event
        self._checkpoint()
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            self._conn.execute(
                "UPDATE log_meta SET lost_queue_full = lost_queue_full + ?,"
                " lost_write_failure = lost_write_failure + ?,"
                " lost_invalid_event = lost_invalid_event + ?,"
                " lost_shutdown = lost_shutdown + ? WHERE singleton = 1",
                (counts.get("queue_full", 0), counts.get("write_failure", 0),
                 counts.get("invalid_event", 0), counts.get("shutdown", 0)))
            result = None
            if event is not None:
                cursor = self._conn.execute(_INSERT, _event_values(event, now_ms()))
                if cursor.rowcount:
                    result = event
            self._conn.commit()
        except BaseException:
            self._conn.rollback()
            raise
        return result

    def prune(self, now_ms_value: int, *, reserve_pages: int = MAINTENANCE_PAGES) -> RetentionResult:
        """Delete expired rows first, then the oldest prefix for the page budget."""
        cutoff = now_ms_value - RETENTION_MS
        deleted = 0
        self._checkpoint()
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            time_cutoff = self._conn.execute(
                "SELECT max(occurred_at_ms) FROM log_events WHERE occurred_at_ms < ?", (cutoff,)).fetchone()[0]
            if time_cutoff is not None:
                cursor = self._conn.execute("DELETE FROM log_events WHERE occurred_at_ms < ?", (cutoff,))
                deleted += cursor.rowcount
            capacity_ms = capacity_seq = None
            while True:
                page_count = self._conn.execute("PRAGMA page_count").fetchone()[0]
                freelist = self._conn.execute("PRAGMA freelist_count").fetchone()[0]
                if page_count - freelist < MAX_PAGE_COUNT - reserve_pages:
                    break
                oldest = self._conn.execute(
                    "SELECT occurred_at_ms, seq FROM log_events ORDER BY occurred_at_ms, seq LIMIT 256").fetchall()
                if not oldest:
                    break
                self._conn.executemany("DELETE FROM log_events WHERE seq = ?",
                                       [(seq,) for _, seq in oldest])
                deleted += len(oldest)
                capacity_ms, capacity_seq = oldest[-1]
            self._conn.execute(
                "UPDATE log_meta SET last_pruned_at_ms = ?,"
                " time_cutoff_ms = COALESCE(?, time_cutoff_ms),"
                " capacity_cutoff_ms = COALESCE(?, capacity_cutoff_ms),"
                " capacity_cutoff_seq = COALESCE(?, capacity_cutoff_seq) WHERE singleton = 1",
                (now_ms_value, time_cutoff, capacity_ms, capacity_seq))
            self._conn.commit()
        except BaseException:
            self._conn.rollback()
            raise
        if deleted:
            try:
                self._checkpoint()
                self._conn.execute("PRAGMA incremental_vacuum(512)")
            except sqlite3.Error:
                pass
        meta = self._meta()
        return RetentionResult(deleted, meta.get("time_cutoff_ms"), meta.get("capacity_cutoff_ms"))

    def _meta(self) -> dict:
        row = self._conn.execute(
            "SELECT time_cutoff_ms, capacity_cutoff_ms, capacity_cutoff_seq, last_pruned_at_ms,"
            " lost_queue_full, lost_write_failure, lost_invalid_event, lost_shutdown"
            " FROM log_meta WHERE singleton = 1").fetchone()
        return dict(zip(("time_cutoff_ms", "capacity_cutoff_ms", "capacity_cutoff_seq", "last_pruned_at_ms",
                         "lost_queue_full", "lost_write_failure", "lost_invalid_event", "lost_shutdown"),
                        row))

    # -- reads ------------------------------------------------------------

    def _read(self, work):
        self._deadline = monotonic() + READ_SLICE_SECONDS
        try:
            return work()
        except sqlite3.OperationalError as exc:
            if "interrupted" in str(exc):
                raise LogStoreError("request_deadline_exceeded", "read") from exc
            raise LogStoreError("store_io_failed", "read") from exc
        finally:
            self._deadline = 0.0

    def _cursor_payload(self, kind: str, scope: str, until_ms: int | None, since_ms: int | None,
                        last_ms: int, last_seq: int, snapshot: int, expires: int) -> dict:
        return {"k": kind, "s": scope, "u": until_ms, "f": since_ms, "t": last_ms, "q": last_seq,
                "r": self.runtime_id, "l": self.store_id, "g": self.generation,
                "e": expires, "m": snapshot}

    def _snapshot(self) -> int:
        return self._conn.execute("SELECT COALESCE(MAX(seq), 0) FROM log_events").fetchone()[0]

    def _check_cursor(self, payload: dict, kind: str, scope: str) -> tuple[int, int]:
        if (payload.get("k") != kind or payload.get("s") != scope or payload.get("r") != self.runtime_id
                or payload.get("l") != self.store_id or payload.get("g") != self.generation):
            raise LogStoreError("invalid_cursor", "cursor")
        if type(payload.get("e")) is not int or payload["e"] < monotonic() * 1000:
            raise LogStoreError("invalid_cursor", "cursor")
        if type(payload.get("t")) is not int or type(payload.get("q")) is not int:
            raise LogStoreError("invalid_cursor", "cursor")
        return payload["t"], payload["q"]

    @staticmethod
    def _scope(filters: SearchFilters) -> str:
        raw = json.dumps([filters.scope, filters.source, filters.error_code, filters.limit])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def _visible_since(self, since: int) -> int:
        """Retention stops older records from being returned before they are deleted."""
        return max(since, now_ms() - RETENTION_MS)

    def search(self, filters: SearchFilters) -> SearchPage:
        """Return one bounded page of recent primary failures or presented notifications."""
        scope = self._scope(filters)
        requested_since, until = filters.since_ms, filters.until_ms
        after = None
        if filters.cursor:
            payload = _decode_cursor(self._key, filters.cursor)
            last_ms, last_seq = self._check_cursor(payload, "search", scope)
            until, requested_since = payload["u"], payload["f"]
            if ((not filters.default_since and filters.since_ms != requested_since)
                    or (not filters.default_until and filters.until_ms != until)):
                raise LogStoreError("invalid_cursor", "cursor")
            snapshot, expires = payload["m"], payload["e"]
            after = (last_ms, last_seq)
        else:
            snapshot = self._snapshot()
            expires = int((monotonic() + CURSOR_SECONDS) * 1000)
        since = self._visible_since(requested_since)

        def work():
            scope_clause = ("failure_role = 'primary'" if filters.scope == "failures"
                            else "event_name = 'notification.presented'")
            clauses = [scope_clause, "occurred_at_ms >= ?", "occurred_at_ms < ?", "seq <= ?"]
            params: list = [since, until, snapshot]
            if filters.source:
                clauses.append("source = ?")
                params.append(filters.source)
            if filters.error_code:
                clauses.append("error_code = ?")
                params.append(filters.error_code)
            if after is not None:
                clauses.append("(occurred_at_ms < ? OR (occurred_at_ms = ? AND seq < ?))")
                params.extend((after[0], after[0], after[1]))
            sql = (_SELECT + " WHERE " + " AND ".join(clauses)
                   + " ORDER BY occurred_at_ms DESC, seq DESC LIMIT ?")
            rows = self._conn.execute(sql, (*params, filters.limit + 1)).fetchall()
            return rows

        rows = self._read(work)
        more = len(rows) > filters.limit
        rows = rows[:filters.limit]
        items = [_search_item(row) for row in rows]
        next_cursor = None
        if more and rows:
            last = rows[-1]
            payload = self._cursor_payload("search", scope, until, requested_since, last[2], last[0], snapshot, expires)
            next_cursor = _encode_cursor(self._key, payload)
        notes = self._retention_notes(requested_since, until)
        notes.extend(self._loss_notes(since, until))
        return SearchPage(items, next_cursor, [note.as_dict() for note in notes])

    def get(self, selector: DiagnosticSelector) -> EvidencePage:
        """Return the events of one selector, oldest first, with evidence notes."""
        column = _SELECTOR_COLUMNS.get(selector.kind)
        if column is None:
            raise LogStoreError("invalid_selector", "select")
        scope = hashlib.sha256(json.dumps([selector.kind, selector.id, selector.node_id,
                                           selector.occurred_at_ms]).encode()).hexdigest()[:32]
        after = None
        if selector.cursor:
            payload = _decode_cursor(self._key, selector.cursor)
            last_ms, last_seq = self._check_cursor(payload, "get", scope)
            after = (last_ms, last_seq)
            snapshot, expires = payload["m"], payload["e"]
        else:
            snapshot = self._snapshot()
            expires = int((monotonic() + CURSOR_SECONDS) * 1000)

        visible = now_ms() - RETENTION_MS

        rows = self._select_events(visible, None, MAX_PAGE_ITEMS + 1, selector, snapshot, after)
        meta = self._meta()
        more = len(rows) > MAX_PAGE_ITEMS
        rows = rows[:MAX_PAGE_ITEMS]
        events, notes = self._project(rows)
        status = self._status(rows, meta, selector, notes)
        next_cursor = None
        if more and rows:
            last = rows[-1]
            payload = self._cursor_payload("get", scope, None, None, last[2], last[0], snapshot, expires)
            next_cursor = _encode_cursor(self._key, payload)
        operation_id = selector.id if selector.kind == "operation_id" else next(
            (item["ids"]["operation_id"] for item in events if "operation_id" in item["ids"]), None)
        return EvidencePage(status, events, next_cursor, [note.as_dict() for note in notes], operation_id)

    def _project(self, rows) -> tuple[list[dict], list[EvidenceNote]]:
        notes: list[EvidenceNote] = []
        events = []
        known = {row[1] for row in rows}
        attachment_rows = {}
        if rows:
            seqs = [row[0] for row in rows]
            marks = ",".join("?" for _ in seqs)
            for seq, kind, stored, truncated, original in self._conn.execute(
                    f"SELECT event_seq, kind, length(payload), was_truncated, original_utf8_bytes"
                    f" FROM log_attachments WHERE event_seq IN ({marks})", seqs):
                omitted = max(0, (original or 0) - stored) if original is not None else None
                attachment_rows[seq] = {key: value for key, value in (
                    ("kind", kind), ("stored_utf8_bytes", stored), ("was_truncated", bool(truncated)),
                    ("original_utf8_bytes", original), ("omitted_utf8_bytes", omitted)) if value is not None}
        for row in rows:
            event = _event_projection(row)
            if row[0] in attachment_rows:
                event["attachment"] = attachment_rows[row[0]]
            cause = event.get("cause_event_id") or (
                event["attrs"].get("failure_event_id") if event["event_name"] == "background.recovered" else None)
            if cause is not None and cause not in known:
                if self._conn.execute("SELECT 1 FROM log_events WHERE event_id = ?", (cause,)).fetchone() is None:
                    notes.append(EvidenceNote("missing_link", None, "event_id", cause))
            events.append(event)
        return events, notes

    def _status(self, rows, meta: dict, selector: DiagnosticSelector, notes: list[EvidenceNote]) -> str:
        if rows:
            return "partial" if notes else "found"
        recorded = meta.get("time_cutoff_ms")
        capacity = meta.get("capacity_cutoff_ms")
        hint = selector.occurred_at_ms
        if hint is not None and ((recorded is not None and hint <= recorded)
                                 or (capacity is not None and hint <= capacity)):
            notes.append(EvidenceNote("retention_window", None, selector.kind, selector.id))
            return "unverifiable"
        if recorded is not None or capacity is not None:
            notes.append(EvidenceNote("retention_window", None, selector.kind, selector.id))
            return "unverifiable"
        return "no_match"

    def _retention_notes(self, since: int, until: int) -> list[EvidenceNote]:
        meta = self._meta()
        notes = []
        recorded = meta.get("time_cutoff_ms")
        capacity = meta.get("capacity_cutoff_ms")
        if (recorded is not None and since <= recorded) or (capacity is not None and since <= capacity):
            notes.append(EvidenceNote("retention_window"))
        return notes

    def _loss_notes(self, since: int, until: int) -> list[EvidenceNote]:
        row = self._conn.execute(
            "SELECT event_id FROM log_events WHERE event_name = 'logging.records_lost'"
            " AND occurred_at_ms >= ? AND occurred_at_ms < ? ORDER BY occurred_at_ms DESC, seq DESC LIMIT 1",
            (since, until)).fetchone()
        return [] if row is None else [EvidenceNote("records_dropped", row[0])]

    def _select_events(self, since_ms: int, until_ms: int | None, limit: int,
                       selector: DiagnosticSelector | None, snapshot: int | None = None,
                       after: tuple[int, int] | None = None) -> list[tuple]:
        clauses = ["occurred_at_ms >= ?"]
        params = [self._visible_since(since_ms)]
        if until_ms is not None:
            clauses.append("occurred_at_ms < ?")
            params.append(until_ms)
        if snapshot is not None:
            clauses.append("seq <= ?")
            params.append(snapshot)
        if selector is not None:
            if selector.kind == "event_id":
                clauses.append("(event_id = ? OR cause_event_id = ? OR event_id ="
                               " (SELECT cause_event_id FROM log_events WHERE event_id = ?))")
                params.extend((selector.id,) * 3)
            else:
                clauses.append(f"{_SELECTOR_COLUMNS[selector.kind]} = ?")
                params.append(selector.id)
            if selector.kind == "prompt_id" and selector.node_id is not None:
                clauses.append("node_id = ?")
                params.append(selector.node_id)
        if after is not None:
            clauses.append("(occurred_at_ms, seq) > (?, ?)")
            params.extend(after)

        def work():
            return self._conn.execute(_SELECT + " WHERE " + " AND ".join(clauses)
                                      + " ORDER BY occurred_at_ms, seq LIMIT ?", (*params, limit)).fetchall()

        return self._read(work)

    def range_events(self, since_ms: int, until_ms: int, limit: int,
                     selector: DiagnosticSelector | None = None) -> tuple[list[dict], list[dict]]:
        """Return an ascending slice with its evidence notes for export."""
        rows = self._select_events(since_ms, until_ms, limit, selector)
        events, notes = self._read(lambda: self._project(rows))
        notes.extend(self._retention_notes(since_ms, until_ms))
        notes.extend(self._loss_notes(since_ms, until_ms))
        return events, [note.as_dict() for note in notes]

    def export_snapshot(self) -> tuple[int, int | None, int | None, int | None]:
        """Fix the maximum sequence and retention watermarks for one archive."""
        def work():
            meta = self._meta()
            return (self._snapshot(), meta['time_cutoff_ms'], meta['capacity_cutoff_ms'],
                    meta['capacity_cutoff_seq'])
        return self._read(work)

    def export_page(self, since_ms: int, until_ms: int | None, selector: DiagnosticSelector | None,
                    snapshot: int, after: tuple[int, int] | None) -> tuple[list[dict], list[dict], tuple[int, int] | None]:
        """Read a bounded archive slice on the diagnostic thread."""
        rows = self._select_events(since_ms, until_ms, MAX_PAGE_ITEMS, selector, snapshot, after)
        events, notes = self._read(lambda: self._project(rows))
        end = until_ms if until_ms is not None else now_ms() + 1
        notes.extend(self._retention_notes(since_ms, end))
        notes.extend(self._loss_notes(since_ms, end))
        cursor = (rows[-1][2], rows[-1][0]) if len(rows) == MAX_PAGE_ITEMS else None
        return events, [note.as_dict() for note in notes], cursor

    def attachment(self, event_id: str) -> bytes | None:
        """Return one stored attachment body for an acknowledged export."""
        def work():
            return self._conn.execute(
                "SELECT a.payload FROM log_attachments a JOIN log_events e ON e.seq = a.event_seq"
                " WHERE e.event_id = ?", (event_id,)).fetchone()

        row = self._read(work)
        return None if row is None else bytes(row[0])

    # -- lifecycle --------------------------------------------------------

    def checkpoint_for_reset(self) -> None:
        """Require an empty WAL before the closed database can be staged."""
        self._checkpoint()

    def report_identity(self, event_id: str) -> tuple | None:
        """Return the exact record's identity without expanding its causal links."""
        row = self._conn.execute(
            "SELECT source, event_name, request_id, operation_id, prompt_id, node_id,"
            " error_code, stage, reason_code, attrs_json FROM log_events WHERE event_id = ?", (event_id,),
        ).fetchone()
        return None if row is None else (*row[:-1], json.loads(row[-1]))

    def close(self) -> None:
        """Checkpoint and release the file lock owned by this store."""
        if self._closed:
            return
        self._closed = True
        self._conn.set_progress_handler(None, 0)
        try:
            self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass
        try:
            self._conn.close()
        finally:
            self._lock.release()


def _store_files(root: Path) -> list[Path]:
    logs = checked_path(root / "runtime/logs")
    store = logs / STORE_FILE
    return [path for path in (store, Path(str(store) + "-wal"), Path(str(store) + "-shm"),
                              Path(str(store) + "-journal")) if path.exists()]


@contextmanager
def guard_reset(root: Path):
    """Hold diagnostic file ownership before the reset makes business changes."""
    try:
        logs = checked_path(root / "runtime/logs")
        lock = FileLock(str(checked_path(root / "runtime/locks/diagnostics.lock")), timeout=0)
        lock.acquire()
    except Timeout as exc:
        raise diagnostics_reset_blocked("lock_diagnostics", "store_lock_held") from exc
    except (StorageError, OSError) as exc:
        raise diagnostics_reset_blocked("lock_diagnostics", "store_path_unsafe") from exc
    try:
        try:
            for suffix in ("", "-wal", "-shm", "-journal"):
                path = logs / (STORE_FILE + suffix)
                _check_regular_or_missing(path)
                if suffix in ("-wal", "-journal") and path.exists() and path.stat().st_size:
                    raise LogStoreError("checkpoint_blocked", "reset")
            staging = checked_path(logs / RESET_STAGING)
            if staging.exists() and (not staging.is_dir() or any(staging.iterdir())):
                raise LogStoreError("store_path_unsafe", "reset")
        except (StorageError, LogStoreError, OSError) as exc:
            raise diagnostics_reset_blocked("verify_diagnostics", getattr(exc, "reason", "store_path_unsafe")) from exc
        yield
    finally:
        lock.release()


def stage_reset(root: Path) -> list[str]:
    """Move the closed diagnostic files into the reset staging directory."""
    staging = checked_path(root / "runtime/logs" / RESET_STAGING)
    staging.mkdir(exist_ok=True)
    moved = []
    for path in _store_files(root):
        _check_regular_or_missing(path)
        target = staging / path.name
        if target.exists():
            raise LogStoreError("store_path_unsafe", "reset")
        path.rename(target)
        moved.append(path.name)
    return moved


def restore_reset(root: Path) -> None:
    """Put staged diagnostic files back after a rollback."""
    logs = checked_path(root / "runtime/logs")
    staging = logs / RESET_STAGING
    if not staging.is_dir():
        return
    for path in staging.iterdir():
        if path.name not in {STORE_FILE, STORE_FILE + "-wal", STORE_FILE + "-shm", STORE_FILE + "-journal"}:
            continue
        target = logs / path.name
        if not target.exists():
            path.rename(target)
    _remove_staging(staging)


def drop_reset(root: Path) -> None:
    """Delete the staged diagnostic history of a committed reset."""
    _remove_staging(checked_path(root / "runtime/logs" / RESET_STAGING))


def _remove_staging(staging: Path) -> None:
    if not staging.is_dir():
        return
    for path in staging.iterdir():
        if path.is_file() and not path.is_symlink():
            path.unlink()
    staging.rmdir()


def _check_regular_or_missing(path: Path) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or path.is_symlink():
        raise LogStoreError("store_path_unsafe", "open")


def _search_item(row) -> dict:
    values = dict(zip(("seq",) + _COLUMNS + ("ingested_at_ms",), row))
    item = {
        "event_id": values["event_id"],
        "occurred_at_ms": values["occurred_at_ms"],
        "source": values["source"],
        "event_name": values["event_name"],
        "level": values["level"],
        "ids": {name: values[name] for name in _SEARCH_ID_COLUMNS if values[name] is not None},
    }
    for key in ("outcome", "stage", "error_code", "reason_code"):
        if values[key] is not None:
            item[key] = values[key]
    return item


def _event_projection(row) -> dict:
    values = dict(zip(("seq",) + _COLUMNS + ("ingested_at_ms",), row))
    event = {
        "event_id": values["event_id"],
        "occurred_at_ms": values["occurred_at_ms"],
        "ingested_at_ms": values["ingested_at_ms"],
        "source": values["source"],
        "event_name": values["event_name"],
        "level": values["level"],
        "phase": values["phase"],
        "ids": {name: values[name] for name in _ID_COLUMNS if values[name] is not None},
        "attrs": json.loads(values["attrs_json"]),
    }
    for key in ("outcome", "stage", "error_code", "reason_code", "duration_ms", "failure_role",
                "cause_event_id", "node_type"):
        if values[key] is not None:
            event[key] = values[key]
    event["ids"] = {key: value for key, value in event["ids"].items() if value is not None}
    return event
