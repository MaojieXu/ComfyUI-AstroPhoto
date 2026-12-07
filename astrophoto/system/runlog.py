"""Bounded host diagnostics, correlated with independent MCP requests."""

from __future__ import annotations

import json
import logging
import re
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from time import monotonic, time
from uuid import uuid4

from filelock import FileLock, Timeout

from ..core.error_catalog import spec_for
from ..core.errors import StorageError
from ..storage.paths import checked_path

logger = logging.getLogger(__name__)
_TRACEPARENT = re.compile(r"00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}")
_LOG_FILE = re.compile(r"^\d{4}-\d{2}-\d{2}-[0-9a-f]{32}-\d{6}\.jsonl(?:\.active)?$")
_RAW_FILE = re.compile(r"^[0-9a-f]{32}\.log$")
_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_SOURCE = re.compile(r"[a-z][a-z0-9_.]{1,63}")
_ROUTE = re.compile(r"[A-Za-z0-9_./{}:-]{1,160}")
_LEVELS = {"INFO", "WARNING", "ERROR"}
_FIELDS = {"method", "route", "http_status", "count", "threshold_ms", "slow",
           "call_id", "run_id", "node_id", "prompt_id", "stage"}
_FILE_BYTES = 5 * 1024**2
_TOTAL_BYTES = 100 * 1024**2
_KEEP_SECONDS = 7 * 24 * 60 * 60

_writer: ContextVar[RunLog | None] = ContextVar("astrophoto_log_writer", default=None)
_bound: "RunLog | None" = None
_trace: ContextVar[str | None] = ContextVar("astrophoto_trace_id", default=None)
_request: ContextVar[str | None] = ContextVar("astrophoto_request_id", default=None)


def new_trace_id(header: str | None) -> str:
    match = _TRACEPARENT.fullmatch(header or "")
    if match and int(match[1], 16) and int(match[2], 16):
        return match[1]
    return uuid4().hex


@contextmanager
def context(writer: RunLog | None, trace_id: str, request_id: str | None = None):
    tokens = (_writer.set(writer), _trace.set(trace_id), _request.set(request_id))
    try:
        yield
    finally:
        _request.reset(tokens[2])
        _trace.reset(tokens[1])
        _writer.reset(tokens[0])


def trace_id() -> str | None:
    return _trace.get()


@contextmanager
def operation_context(original_trace_id: str | None):
    # A resumed operation keeps the trace attached to its durable receipt.
    change = original_trace_id is not None and original_trace_id != trace_id()
    token = _trace.set(original_trace_id) if change else None
    try:
        yield
    finally:
        if token is not None:
            _trace.reset(token)


def bind(writer: "RunLog | None") -> None:
    global _bound
    _bound = writer


def store_diagnostic(run_id: str, text: str) -> None:
    writer = _writer.get() or _bound
    if writer is not None:
        writer.store_diagnostic(run_id, text)


def record(event, phase, *, outcome=None, error_code=None, operation_id=None, duration_ms=None,
           source=None, level=None, **fields):
    writer = _writer.get() or _bound
    if writer is not None:
        writer.record(event, phase, outcome=outcome, error_code=error_code, operation_id=operation_id,
                      duration_ms=duration_ms, trace_id=_trace.get(), request_id=_request.get(),
                      source=source, level=level, **fields)


class RunLog:
    def __init__(self):
        self._entries: Queue[dict] = Queue(maxsize=2048)
        self._stopping = Event()
        self._worker: Thread | None = None
        self._root: Path | None = None
        self._lock = Lock()
        self._lost = 0
        self._warning_at = float("-inf")

    @property
    def root(self) -> Path | None:
        with self._lock:
            return self._root

    def attach(self, root: Path) -> None:
        """Drain into the active Data Root, switching files when it moves."""
        with self._lock:
            self._root = root
            if self._worker is None and not self._stopping.is_set():
                thread = Thread(target=self._drain, name="AstroPhoto run log", daemon=True)
                thread.start()
                self._worker = thread
        bind(self)

    def store_diagnostic(self, run_id: str, text: str) -> None:
        """Persist raw external output for an explicit diagnostics export."""
        if not re.fullmatch(r"[0-9a-f]{32}", run_id or "") or not text:
            return
        with self._lock:
            root = self._root
        if root is None:
            return
        try:
            directory = checked_path(root / "runtime/logs/siril")
            directory.mkdir(parents=True, exist_ok=True)
            path = checked_path(directory / f"{run_id}.log")
            path.write_text(text, encoding="utf-8", errors="replace")
        except (OSError, StorageError):
            self._warn("AstroPhoto could not persist Siril diagnostics (%s)", run_id)

    def record(self, event, phase, *, outcome=None, error_code=None, operation_id=None, duration_ms=None,
               trace_id=None, request_id=None, source=None, level=None, **fields):
        if self._stopping.is_set():
            return
        if level is None:
            level = spec_for(error_code).level if error_code else (
                "WARNING" if outcome in {"failed", "denied", "partial"} else "INFO")
        if level not in _LEVELS:
            level = "INFO"
        entry = {
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "source": source if isinstance(source, str) and _SOURCE.fullmatch(source) else "host",
            "level": level,
            "event": event,
            "phase": phase,
        }
        for field, value in {
            "outcome": outcome, "error_code": error_code, "operation_id": operation_id,
            "trace_id": trace_id, "request_id": request_id,
        }.items():
            if isinstance(value, str) and _ID.fullmatch(value):
                entry[field] = value
        if duration_ms is not None:
            entry["duration_ms"] = round(duration_ms, 2)
        for field, value in fields.items():
            if field not in _FIELDS:
                continue
            if field == "route" and isinstance(value, str) and _ROUTE.fullmatch(value):
                entry[field] = value
            elif isinstance(value, str) and _ID.fullmatch(value):
                entry[field] = value
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                entry[field] = value
            elif isinstance(value, bool):
                entry[field] = value
        try:
            self._entries.put_nowait(entry)
        except Full:
            self._note_loss(1)
        if level == "WARNING" and self._worker is None:
            self._warn("AstroPhoto log directory not ready (%s)", error_code or outcome)

    def _note_loss(self, count, detail="queue full"):
        with self._lock:
            self._lost += count
        self._warn("AstroPhoto could not persist run log entries (%s)", detail)

    def _warn(self, message, detail):
        now = monotonic()
        with self._lock:
            if now - self._warning_at < 30:
                return
            self._warning_at = now
        logger.warning(message, detail)

    def _drain(self):
        files = None
        active_root = None
        while not self._stopping.is_set() or not self._entries.empty():
            try:
                first = self._entries.get(timeout=.15)
            except Empty:
                continue
            with self._lock:
                root = self._root
            if files is None or root != active_root:
                if files is not None:
                    try:
                        files.close()
                    except Exception as exc:
                        self._warn("AstroPhoto log close failed (%s)", type(exc).__name__)
                files, active_root = _LogFiles(root / "runtime/logs"), root
            batch = [first]
            while len(batch) < 64:
                try:
                    batch.append(self._entries.get_nowait())
                except Empty:
                    break
            with self._lock:
                lost = self._lost
                self._lost = 0
            if lost:
                batch.insert(0, {"timestamp": first["timestamp"], "source": "host", "level": "WARNING",
                                 "event": "logging.records_lost", "phase": "finished", "count": lost})
            try:
                files.append(batch)
            except Exception as exc:
                self._note_loss(len(batch) - bool(lost) + lost, type(exc).__name__)
        try:
            if files is not None:
                files.close()
        except Exception as exc:
            self._warn("AstroPhoto log close failed (%s)", type(exc).__name__)

    def close(self):
        with self._lock:
            self._stopping.set()
            worker = self._worker
        if worker is not None:
            worker.join()
        if _bound is self:
            bind(None)


class _LogFiles:
    def __init__(self, root: Path):
        self.root = root
        self.run_id = uuid4().hex
        self.sequence = 0
        self.active: Path | None = None
        self.guard: FileLock | None = None
        self.size = 0

    def _retention_lock(self):
        return FileLock(checked_path(self.root / ".retention.lock"), timeout=.2)

    def _rotate(self):
        if self.active is not None:
            if self.active.exists():
                self.active.rename(self.active.with_suffix(""))
            guard = self.guard
            self.active = self.guard = None
            self.size = 0
            guard.release()
            Path(guard.lock_file).unlink(missing_ok=True)

    def _recover(self, candidate):
        lock_path = checked_path(Path(str(candidate) + ".lock"))
        guard = FileLock(lock_path, timeout=0)
        try:
            with guard:
                closed = candidate.with_suffix("")
                candidate.rename(closed)
        except Timeout:
            return candidate
        lock_path.unlink(missing_ok=True)
        return closed

    def _make_space(self, amount):
        cutoff = time() - _KEEP_SECONDS
        closed = []
        used = 0
        for name in ("host", "mcp", "siril"):
            directory = self.root / name
            if not directory.is_dir() or directory.is_symlink() or directory.is_junction():
                continue
            for candidate in directory.iterdir():
                if candidate.is_symlink() or candidate.is_junction():
                    continue
                if name == "siril":
                    if not _RAW_FILE.fullmatch(candidate.name):
                        continue
                    info = candidate.stat()
                    if not candidate.is_file() or info.st_nlink != 1:
                        continue
                    if info.st_mtime < cutoff:
                        candidate.unlink()
                        continue
                    closed.append((info.st_mtime, info.st_size, candidate))
                    used += info.st_size
                    continue
                if not _LOG_FILE.fullmatch(candidate.name):
                    continue
                info = candidate.stat()
                if not candidate.is_file() or info.st_nlink != 1:
                    continue
                if candidate.suffix == ".active" and candidate != self.active:
                    candidate = self._recover(candidate)
                if candidate.suffix == ".jsonl":
                    if info.st_mtime < cutoff:
                        candidate.unlink()
                        continue
                    closed.append((info.st_mtime, info.st_size, candidate))
                used += info.st_size
        for _, size, path in sorted(closed):
            if used + amount <= _TOTAL_BYTES:
                break
            path.unlink()
            used -= size
        if used + amount > _TOTAL_BYTES:
            raise OSError("AstroPhoto logs exceed retention limit")

    def append(self, entries):
        payload = b"".join(json.dumps(row, ensure_ascii=False).encode("utf-8") + b"\n" for row in entries)
        day = datetime.now(UTC).date().isoformat()
        directory = checked_path(self.root / "host")
        directory.mkdir(parents=True, exist_ok=True)
        with self._retention_lock():
            if self.active is not None and (self.size + len(payload) > _FILE_BYTES or not self.active.name.startswith(day)):
                self._rotate()
            self._make_space(len(payload))
            if self.active is None:
                self.sequence += 1
                path = directory / f"{day}-{self.run_id}-{self.sequence:06d}.jsonl.active"
                guard = FileLock(checked_path(Path(str(path) + ".lock")), timeout=0)
                guard.acquire()
                self.active, self.guard = path, guard
            with self.active.open("ab") as stream:
                stream.write(payload)
            self.size += len(payload)

    def close(self):
        if self.active is not None:
            try:
                with self._retention_lock():
                    self._rotate()
            finally:
                if self.guard is not None:
                    self.guard.release()
