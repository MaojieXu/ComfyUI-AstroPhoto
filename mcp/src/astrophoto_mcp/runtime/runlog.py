"""Bounded, process-local JSONL logging for MCP tools and their HTTP requests."""

import asyncio
import json
import os
import re
import stat
import sys
import time
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from uuid import uuid4

from fastmcp.server.middleware import Middleware
from filelock import FileLock, Timeout

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
RETENTION_SECONDS = 7 * 24 * 60 * 60
LOG_FILE = re.compile(r"\d{4}-\d{2}-\d{2}-[0-9a-f]{32}-\d{6}\.jsonl(?:\.active)?")
CODE = re.compile(r"[A-Z][A-Z0-9_]{0,79}")
SAFE_ID = re.compile(r"[0-9a-fA-F-]{32,36}")
_active_call = ContextVar("astrophoto_mcp_call", default=None)
_dispatch_target = ContextVar("astrophoto_mcp_dispatch_target", default=None)


def log_root():
    configured = os.environ.get("ASTROPHOTO_MCP_LOG_DATA_ROOT") or os.environ.get("ASTROPHOTO_HOME")
    return Path(configured).expanduser() if configured else Path.home() / ".astrophoto"


def valid_id(value):
    return value if isinstance(value, str) and SAFE_ID.fullmatch(value) else None


def error_code(error):
    candidate = str(error).partition(":")[0]
    return candidate if CODE.fullmatch(candidate) else "INTERNAL_ERROR"


def _checked_directory(path):
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return
    if (not stat.S_ISDIR(metadata.st_mode) or path.is_symlink()
            or getattr(metadata, "st_file_attributes", 0) & 0x400):
        raise OSError("log directory is not an ordinary directory")


def _prepare_data_root(root):
    raw = str(root)
    if (not root.is_absolute() or raw.startswith(("//", "\\\\")) or ".." in root.parts
            or root == root.parent or Path.home().is_relative_to(root)):
        raise OSError("log data root must be an absolute directory below the user or volume root")
    if any(PureWindowsPath(part).is_reserved() or part.endswith((" ", "."))
           or any(char in '<>:"|?*' or ord(char) < 32 for char in part) for part in root.parts[1:]):
        raise OSError("log data root has an invalid component")
    for directory in [*reversed(root.parents), root]:
        _checked_directory(directory)
    # Only the designated data root itself may be created. Missing ancestors
    # must be prepared by the operator, and storage setup belongs to the host.
    root.mkdir(exist_ok=True)


class LogFiles:
    """Use the same retention lock and active-file marker as the host writer."""

    def __init__(self, root):
        self.root = root
        self.parent = root / "runtime" / "logs"
        self.run_id = uuid4().hex
        self.sequence = 0
        self.day = None
        self.path = None
        self.lease = None

    def close(self):
        if self.lease is not None:
            try:
                if self.path.exists():
                    self.path.rename(self.path.with_suffix(""))
            finally:
                self.lease.release()
                self.lease = self.path = None

    def _entries(self):
        for source in ("host", "mcp"):
            directory = self.parent / source
            if directory.is_symlink() or directory.is_junction():
                raise OSError("log directory is a link")
            for path in directory.iterdir() if directory.is_dir() else ():
                if path.is_symlink() or not path.is_file() or LOG_FILE.fullmatch(path.name) is None:
                    continue
                if path.suffix == ".active" and path != self.path:
                    lease_path = path.with_name(path.name + ".lock")
                    if not lease_path.is_symlink():
                        lease = FileLock(lease_path)
                        try:
                            with lease.acquire(timeout=0):
                                closed = path.with_suffix("")
                                if path.exists() and not closed.exists():
                                    path.rename(closed)
                                if closed.exists():
                                    path = closed
                        except Timeout:
                            pass
                try:
                    yield path, path.stat()
                except FileNotFoundError:
                    continue

    def _ensure_capacity(self, extra):
        cutoff = time.time() - RETENTION_SECONDS
        closed = []
        total = 0
        for path, info in self._entries():
            if path.suffix == ".jsonl":
                if info.st_mtime < cutoff:
                    path.unlink()
                    continue
                closed.append((info.st_mtime, path, info.st_size))
            total += info.st_size
        for _, path, size in sorted(closed):
            if total + extra <= MAX_TOTAL_BYTES:
                break
            path.unlink()
            total -= size
        if total + extra > MAX_TOTAL_BYTES:
            raise OSError("active log files fill the retention limit")

    def append(self, data):
        _prepare_data_root(self.root)
        for directory in (self.root / "runtime", self.parent, self.parent / "mcp"):
            _checked_directory(directory)
        self.parent.mkdir(parents=True, exist_ok=True)
        retention_lock = self.parent / ".retention.lock"
        if retention_lock.is_symlink():
            raise OSError("log retention lock is a link")
        with FileLock(retention_lock, timeout=1):
            day = datetime.now(UTC).date().isoformat()
            if self.path is not None:
                try:
                    size = self.path.stat().st_size
                except FileNotFoundError:
                    size = 0
                if day != self.day or size + len(data) > MAX_FILE_BYTES:
                    self.close()
            self._ensure_capacity(len(data))
            if self.path is None:
                self.day = day
                self.sequence += 1
                directory = self.parent / "mcp"
                directory.mkdir(exist_ok=True)
                path = directory / f"{day}-{self.run_id}-{self.sequence:06d}.jsonl.active"
                lease = FileLock(path.with_name(path.name + ".lock"), timeout=0)
                lease.acquire()
                self.lease, self.path = lease, path
            with self.path.open("ab") as stream:
                stream.write(data)


class RunLog:
    def __init__(self, root, *, root_provider=None):
        self.root_provider = root_provider
        self.files = LogFiles(root)
        self.queue = Queue(maxsize=1024)
        self.stopping = Event()
        self.diagnostic_lock = Lock()
        self.last_diagnostic = float("-inf")
        self.losses = 0
        self.thread = None

    def diagnose(self, message):
        with self.diagnostic_lock:
            now = time.monotonic()
            if now - self.last_diagnostic < 60:
                return
            self.last_diagnostic = now
            try:
                print(f"AstroPhoto MCP log: {message}", file=sys.stderr)
            except OSError:
                pass

    @staticmethod
    def event(source, event, phase, **fields):
        return {
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "source": source,
            "level": ("ERROR" if fields.get("outcome") in {"failed", "unconfirmed"} else
                      "WARNING" if fields.get("outcome") in {"rejected", "denied", "partial"} else "INFO"),
            "event": event, "phase": phase,
            **{key: value for key, value in fields.items() if value is not None},
        }

    def record(self, source, event, phase, **fields):
        try:
            self.queue.put_nowait(self.event(source, event, phase, **fields))
        except Full:
            with self.diagnostic_lock:
                self.losses += 1
            self.diagnose("queue is full; some events could not be written")

    def write(self):
        try:
            while not self.stopping.is_set() or not self.queue.empty():
                try:
                    records = [self.queue.get(timeout=0.1)]
                except Empty:
                    continue
                while len(records) < 32:
                    try:
                        records.append(self.queue.get_nowait())
                    except Empty:
                        break
                with self.diagnostic_lock:
                    losses = self.losses
                    self.losses = 0
                if losses:
                    records.insert(0, self.event("mcp.log", "events.dropped", "finished",
                                                 outcome="partial", dropped=losses))
                data = "".join(json.dumps(record, separators=(",", ":")) + "\n" for record in records).encode("utf-8")
                try:
                    if self.root_provider is not None:
                        root = self.root_provider()
                        if root is None:
                            print(data.decode('utf-8'), end='', file=sys.stderr)
                            continue
                        root = Path(root)
                        if self.files.root != root:
                            self.files.close()
                            self.files = LogFiles(root)
                    self.files.append(data)
                except (OSError, Timeout):
                    with self.diagnostic_lock:
                        self.losses += losses + len(records) - bool(losses)
                    self.diagnose("cannot write events to the configured data directory")
        finally:
            if self.files.lease is not None:
                try:
                    with FileLock(self.files.parent / ".retention.lock", timeout=1):
                        self.files.close()
                except (OSError, Timeout):
                    if self.files.lease is not None:
                        self.files.lease.release()
                    self.diagnose("cannot close the active log file")

    @asynccontextmanager
    async def lifespan(self):
        self.stopping.clear()
        self.thread = Thread(target=self.write, name="astrophoto-mcp-log", daemon=True)
        self.thread.start()
        self.record("mcp.server", "process", "started")
        try:
            yield
        finally:
            self.record("mcp.server", "process", "finished", outcome="succeeded")
            self.stopping.set()
            await asyncio.to_thread(self.thread.join, 3)
            if self.thread.is_alive():
                self.diagnose("shutdown ended before the log could be flushed")


def trace_headers():
    call = _active_call.get()
    return {"traceparent": f"00-{call[1]['trace_id']}-{uuid4().hex[:16]}-01"} if call else {}


def record_request(phase, method, *, started=None, status=None, request_id=None, error=None):
    call = _active_call.get()
    if call is None:
        return
    log, ids = call
    fields = {"method": method, "http_status": status, "request_id": valid_id(request_id)}
    if started is not None:
        fields["duration_ms"] = round((time.monotonic() - started) * 1000, 1)
        fields["outcome"] = "failed" if error else "rejected" if status is not None and status >= 400 else "succeeded"
    if error:
        fields["error_code"] = error
    log.record("mcp.http", "request", phase, **ids, **fields)


def record_operation(operation_id):
    call = _active_call.get()
    operation = valid_id(operation_id)
    if call is not None and operation is not None:
        log, ids = call
        log.record("mcp.http", "operation.receipt", "finished", **ids, operation_id=operation)


class ToolRunLog(Middleware):
    def __init__(self, log):
        self.log = log

    async def on_call_tool(self, context, call_next):
        name = context.message.name
        # The dispatcher invokes the selected tool through FastMCP; its own
        # successful forwarding needs only the selected tool's event.
        if name == "call_tool":
            dispatched = []
            dispatch_token = _dispatch_target.set(dispatched)
            started = time.monotonic()
            try:
                return await call_next(context)
            except Exception as exc:
                if not dispatched:
                    ids = {"trace_id": uuid4().hex, "call_id": str(uuid4())}
                    self.log.record("mcp.tool", "call_tool", "started", **ids)
                    self.log.record("mcp.tool", "call_tool", "finished", **ids, outcome="rejected",
                                    duration_ms=round((time.monotonic() - started) * 1000, 1), error_code=error_code(exc))
                raise
            finally:
                _dispatch_target.reset(dispatch_token)
        dispatched = _dispatch_target.get()
        if dispatched is not None:
            dispatched.append(name)
        ids = {"trace_id": uuid4().hex, "call_id": str(uuid4())}
        token = _active_call.set((self.log, ids))
        started = time.monotonic()
        event = name if re.fullmatch(r"[a-z][a-z_]{0,79}", name) else "unknown_tool"
        self.log.record("mcp.tool", event, "started", **ids)
        fields = {"outcome": "succeeded"}
        try:
            result = await call_next(context)
            data = getattr(result, "structured_content", None)
            if isinstance(data, dict):
                fields["operation_id"] = valid_id(data.get("operation_id"))
                if data.get("connection_state") == "no_candidates":
                    fields.update(outcome="failed", error_code="COMFYUI_NOT_FOUND")
                elif data.get("state") in ("unconfirmed", "rejected", "cancelled", "failed"):
                    fields["outcome"] = data["state"]
            return result
        except asyncio.CancelledError:
            fields["outcome"] = "cancelled"
            raise
        except Exception as exc:
            fields.update(outcome="failed", error_code=error_code(exc), operation_id=valid_id(getattr(exc, "operation_id", None)))
            raise
        finally:
            self.log.record("mcp.tool", event, "finished", **ids,
                            duration_ms=round((time.monotonic() - started) * 1000, 1), **fields)
            _active_call.reset(token)
