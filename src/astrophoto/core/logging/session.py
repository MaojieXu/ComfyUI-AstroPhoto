"""Own one session log, including its file handle and history retention."""

import logging
import re
import stat
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from ..config.system import RUNTIME_DEFAULT_LOGGING_SETTINGS, RuntimeLoggingSettings
from ..filesystem import local_filesystem_driver
from ..filesystem.paths import ensure_no_links, resolve_checked_path
from .processors import write_fallback_message

_LOG_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%SZ"
_LOG_FILENAME_PATTERN = re.compile(r"astrophoto-(\d{8}T\d{6}Z)-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\.jsonl")


def prune_closed_logs(
    runtime_log_dir: Path, current_log_path: Path, retained_log_count: int, log_filename_pattern: re.Pattern[str] = _LOG_FILENAME_PATTERN
) -> None:
    """Delete the oldest closed logs after probing eligible single-link files for exclusive access.

    Args:
        runtime_log_dir: Directory searched for managed session log files.
        current_log_path: Active session log excluded from deletion.
        retained_log_count: Number of newest closed session logs kept before older logs are removed.
        log_filename_pattern: Owned filename pattern with a UTC timestamp capture.
    """
    closed_log_entries = []
    prune_failure_count = 0
    for session_log_path in runtime_log_dir.iterdir():
        log_filename_match = log_filename_pattern.fullmatch(session_log_path.name)
        if session_log_path == current_log_path or log_filename_match is None:
            continue
        try:
            session_start_time = datetime.strptime(log_filename_match[1], _LOG_TIMESTAMP_FORMAT)
            log_stat_record = session_log_path.lstat()
            if (
                not stat.S_ISREG(log_stat_record.st_mode)
                or log_stat_record.st_nlink != 1
                or local_filesystem_driver.is_reparse_point(log_stat_record)
            ):
                continue
            # Share mode zero conflicts with any open writer. Never create a missing candidate.
            local_filesystem_driver.probe_exclusive_file(session_log_path)
            closed_log_entries.append(
                (
                    session_start_time,
                    getattr(log_stat_record, "st_birthtime_ns", log_stat_record.st_mtime_ns),
                    session_log_path,
                    log_stat_record,
                )
            )
        except (ValueError, FileNotFoundError):
            continue
        except OSError as log_probe_error:
            if not local_filesystem_driver.is_transient_sharing_error(log_probe_error):
                prune_failure_count += 1
    for _, _, session_log_path, original_log_stat in sorted(closed_log_entries, reverse=True)[retained_log_count:]:
        try:
            current_log_stat = ensure_no_links(session_log_path)
            if (
                current_log_stat is None
                or current_log_stat.st_nlink != 1
                or (current_log_stat.st_dev, current_log_stat.st_ino, current_log_stat.st_size, current_log_stat.st_mtime_ns)
                != (original_log_stat.st_dev, original_log_stat.st_ino, original_log_stat.st_size, original_log_stat.st_mtime_ns)
            ):
                continue
            session_log_path.unlink(missing_ok=True)
        except (FileNotFoundError, ValueError):
            continue
        except OSError:
            prune_failure_count += 1
    if prune_failure_count:
        write_fallback_message(f"stage=prune_sessions failures={prune_failure_count}")


class RuntimeLogHandler(logging.Handler):
    """Serialize writes, snapshots and shutdown using the handler's reentrant lock."""

    def __init__(
        self,
        runtime_log_dir: Path,
        application_runtime_id: UUID,
        *,
        session_log_settings: RuntimeLoggingSettings = RUNTIME_DEFAULT_LOGGING_SETTINGS,
        parent_session_logger: logging.Logger | None = None,
    ) -> None:
        """Create one session log file and optionally prune older sessions.

        Args:
            runtime_log_dir: Directory that stores managed session log files.
            application_runtime_id: Validated runtime identifier.
            session_log_settings: Retention settings used when pruning closed session logs.
            parent_session_logger: Owning logger for a replacement handler; None marks the initial session.
        """
        self.application_runtime_id = str(application_runtime_id)
        self._runtime_log_settings = session_log_settings
        super().__init__()
        self._owner_session_logger = parent_session_logger
        log_timestamp_text = datetime.now(UTC).strftime(_LOG_TIMESTAMP_FORMAT)
        self.session_log_path = runtime_log_dir / f"astrophoto-{log_timestamp_text}-{self.application_runtime_id}.jsonl"
        self._session_log_stream: BinaryIO | None = None
        self._pending_close_stream: BinaryIO | None = None
        try:
            resolve_checked_path(runtime_log_dir).mkdir(parents=True, exist_ok=True)
            # A buffered close can retry an incomplete write after an I/O failure.
            self._session_log_stream = resolve_checked_path(self.session_log_path).open("xb", buffering=0)
        except (OSError, ValueError) as session_open_error:
            write_fallback_message(f"stage=open_session exception={type(session_open_error).__name__}")
            return
        if parent_session_logger is None:
            self.prune_log_history()

    def prune_log_history(self) -> None:
        """Managed sessions prune only after their predecessor releases its file."""
        if not self.is_session_available:
            return
        try:
            prune_closed_logs(
                self.session_log_path.parent,
                self.session_log_path,
                self._runtime_log_settings.retained_session_log_count,
            )
        except (OSError, NotImplementedError) as session_pruning_error:
            write_fallback_message(f"stage=prune_sessions exception={type(session_pruning_error).__name__}")

    @property
    def is_session_available(self) -> bool:
        """Return whether the handler still has a writer, excluding failed closes awaiting retry."""
        return self._session_log_stream is not None

    def emit(self, record: logging.LogRecord) -> None:
        """Append a byte payload only when it is tagged for this session handler.

        Args:
            record: Log record whose payload is written only when tagged for this handler.
        """
        if getattr(record, "astrophoto_session", None) is not self or not isinstance(record.msg, bytes):
            return
        encoded_log_bytes = record.msg
        if self._session_log_stream is not None:
            log_write_stage = "write_session"
            try:
                if self._session_log_stream.write(encoded_log_bytes) != len(encoded_log_bytes):
                    raise OSError("Incomplete session log write")
                log_write_stage = "flush_session"
                self._session_log_stream.flush()
                return
            except OSError as session_write_error:
                self._close_log_stream()
                write_fallback_message(f"stage={log_write_stage} exception={type(session_write_error).__name__}")
        write_fallback_message(f"session unavailable: {encoded_log_bytes.decode().rstrip()}")

    def _close_log_stream(self) -> None:
        """Close the active stream and retain a failed handle for shutdown retry."""
        log_stream_to_close = self._session_log_stream if self._session_log_stream is not None else self._pending_close_stream
        self._session_log_stream = self._pending_close_stream = None
        if log_stream_to_close is not None:
            try:
                log_stream_to_close.close()
            except OSError as session_close_error:
                # Retire the writer immediately, but keep an open handle for shutdown retry.
                if not log_stream_to_close.closed:
                    self._pending_close_stream = log_stream_to_close
                write_fallback_message(f"stage=close_session exception={type(session_close_error).__name__}")

    def close(self) -> None:
        """Detach from the owner logger, close the stream, and fail if a pending handle remains."""
        if self._owner_session_logger is not None:
            self._owner_session_logger.removeHandler(self)
        with self.lock:
            self._close_log_stream()
            if self._pending_close_stream is not None:
                raise OSError("Session stream still open")
        super().close()
