"""One Windows session log. Storage never moves or owns its file handle."""

import _winapi
import logging
import re
import stat
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from ..config.logging import DEFAULT_LOGGING, LoggingSettings
from ..paths import checked_path
from .processors import fallback, render_event

_STAMP = "%Y%m%dT%H%M%SZ"
_FILE = re.compile(r"astrophoto-(\d{8}T\d{6}Z)-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\.jsonl")


def _prune(directory: Path, current: Path, keep: int) -> None:
    """Only count regular, closed session files. Windows rejects exclusive opens of active writers."""
    closed = []
    failures = 0
    for path in directory.iterdir():
        match = _FILE.fullmatch(path.name)
        if path == current or match is None:
            continue
        try:
            started = datetime.strptime(match[1], _STAMP)
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                continue
            # Share mode zero conflicts with any open writer. Never create a missing candidate.
            handle = _winapi.CreateFile(str(path), _winapi.GENERIC_READ, 0, 0, _winapi.OPEN_EXISTING, 0, 0)
            _winapi.CloseHandle(handle)
            closed.append((started, info.st_birthtime_ns, path))
        except (ValueError, FileNotFoundError):
            continue
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (32, 33):
                failures += 1
    for _, _, path in sorted(closed, reverse=True)[keep:]:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            failures += 1
    if failures:
        fallback(f"stage=prune_sessions failures={failures}")


class SessionLog(logging.Handler):
    """Serialize writes, snapshots and shutdown using the handler's reentrant lock."""

    def __init__(
        self, directory: Path, runtime_id: str, *, settings: LoggingSettings = DEFAULT_LOGGING, owner: logging.Logger | None = None
    ) -> None:
        self.runtime_id = str(UUID(runtime_id))
        self._settings = settings
        super().__init__()
        self._owner = owner
        stamp = datetime.now(UTC).strftime(_STAMP)
        self.path = directory / f"astrophoto-{stamp}-{self.runtime_id}.jsonl"
        self._stream: BinaryIO | None = None
        self._pending_close: BinaryIO | None = None
        try:
            checked_path(directory).mkdir(parents=True, exist_ok=True)
            # A buffered close can retry an incomplete write after an I/O failure.
            self._stream = checked_path(self.path).open("xb", buffering=0)
        except (OSError, ValueError) as exc:
            fallback(f"stage=open_session exception={type(exc).__name__}")
            return
        if owner is None:
            self.prune_history()

    def prune_history(self) -> None:
        """Managed sessions prune only after their predecessor releases its file."""
        if not self.available:
            return
        try:
            _prune(self.path.parent, self.path, self._settings.retained_sessions)
        except OSError as exc:
            fallback(f"stage=prune_sessions exception={type(exc).__name__}")

    @property
    def available(self) -> bool:
        return self._stream is not None

    def emit(self, record: logging.LogRecord) -> None:
        if getattr(record, "astrophoto_session", None) is self and isinstance(record.msg, bytes):
            self._append(record.msg)

    def record(self, event: str, *, level: int = logging.INFO, **fields: object) -> bool:
        """Return a write receipt for diagnostic endpoints that require confirmation."""
        line = render_event(logging.getLevelName(level), {**fields, "event": event}, self.runtime_id)
        if line is None:
            return False
        with self.lock:
            return self._append(line)

    def _append(self, line: bytes) -> bool:
        if self._stream is not None:
            stage = "write_session"
            try:
                if self._stream.write(line) != len(line):
                    raise OSError("Incomplete session log write")
                stage = "flush_session"
                self._stream.flush()
                return True
            except OSError as exc:
                self._close_stream()
                fallback(f"stage={stage} exception={type(exc).__name__}")
        fallback(f"session unavailable: {line.decode().rstrip()}")
        return False

    def _close_stream(self) -> None:
        stream = self._stream if self._stream is not None else self._pending_close
        self._stream = self._pending_close = None
        if stream is not None:
            try:
                stream.close()
            except OSError as exc:
                # Retire the writer immediately, but keep an open handle for shutdown retry.
                if not stream.closed:
                    self._pending_close = stream
                fallback(f"stage=close_session exception={type(exc).__name__}")

    def snapshot(self) -> tuple[str, bytes]:
        with self.lock:
            if not self.available:
                raise OSError("Session log unavailable")
            return self.path.name, self.path.read_bytes()

    def close(self) -> None:
        if self._owner is not None:
            self._owner.removeHandler(self)
        with self.lock:
            self._close_stream()
            if self._pending_close is not None:
                raise OSError("Session stream still open")
        super().close()
