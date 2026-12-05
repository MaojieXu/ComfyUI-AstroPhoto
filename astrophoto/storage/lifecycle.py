"""Coordinate opening and closing the one library attached to a host."""

from __future__ import annotations

import errno
import logging
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Condition, Lock, Thread, Timer
from time import monotonic
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from filelock import Timeout

from ..core.errors import StorageError
from ..system.runlog import record
from .config import load_storage_settings
from .initializer import DATABASE_FILE

if TYPE_CHECKING:
    from .runtime import StorageRuntime

logger = logging.getLogger(__name__)

StoragePhase = Literal["not_open", "opening", "waiting_retry", "waiting_user", "ready", "closing", "closed"]
StorageStep = Literal["checking_directory", "preparing_config", "preparing_database", "preparing_storage", "finalizing"]

_PUBLIC_MESSAGES = {
    "Asset database is missing. Restore the original database and try again.",
    "Database backup cannot verify the default workspace",
    "Database backup does not match the current workspace locations",
    "Data Root coordination record cannot be read",
    "Data Root coordination record is missing",
    "Default Workspace location cannot be verified",
    "Invalid or missing storage settings",
    "Invalid storage manifest",
    "Registered Data Root has an incomplete manifest",
    "Storage exists without its manifest",
    "Storage settings are missing",
}


def open_storage_resources(
    root: Path, environ: Mapping[str, str], *, processing_bundle=None, host_temp=None, coordinate: bool = True, progress=None,
) -> StorageRuntime:
    from .data_root import DataRoots
    from .runtime import StorageRuntime

    def initialize(path):
        return StorageRuntime.initialize(path, environ, processing_bundle=processing_bundle,
                                         recover_cache=coordinate, host_temp=host_temp, validate_default=coordinate, progress=progress)

    if progress is not None:
        progress("checking_directory")
    storage = (DataRoots(root).open(root, initialize) if coordinate else initialize(root))
    try:
        load_storage_settings(storage.root)
    except BaseException as exc:
        _cleanup_failed_open(storage, exc)
        raise
    return storage


def _cleanup_failed_open(storage: StorageRuntime, failure: BaseException) -> None:
    try:
        storage.close(startup_failure=True)
    except Exception:
        logger.exception("AstroPhoto storage cleanup after open failure failed")
        storage.retain_for_cleanup()
        failure._astrophoto_unclosed_runtime = storage


def _public_failure(exc: Exception, diagnostic_id: str) -> StorageError:
    details: dict = {"diagnostic_id": diagnostic_id}
    message = None
    code = "STORAGE_INITIALIZATION_FAILED"
    if isinstance(exc, StorageError):
        code = exc.code
        if code == "DEV_SCHEMA_RESET_REQUIRED":
            message = "This asset database is incompatible with V1. Restore a supported asset database and try again."
        elif code == "RECOVERY_REQUIRED" and str(exc).startswith("Active Data Root is unavailable: "):
            message = "The active Data Root is unavailable or its storage manifest is missing"
        elif str(exc) in _PUBLIC_MESSAGES:
            message = str(exc)
        if exc.details:
            for key in ("path", "missing_config", "workspace_id", "schema", "expected_schema"):
                if key in exc.details:
                    details[key] = exc.details[key]
    elif isinstance(exc, Timeout):
        code = "STORAGE_BUSY"
    elif isinstance(exc, OSError):
        if exc.errno == errno.ENOSPC or getattr(exc, "winerror", 0) == 112:
            code = "INSUFFICIENT_DISK_SPACE"
        elif exc.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
            code = "STORAGE_PATH_UNWRITABLE"
    return StorageError(code, message, details=details)


class StorageLifecycle:
    RETRY_SECONDS = 30
    USER_ERRORS = {"DATABASE_INVALID", "DEV_SCHEMA_RESET_REQUIRED", "RECOVERY_REQUIRED", "TARGET_NOT_EMPTY",
                   "INVALID_STORAGE_PATH"}

    def __init__(self, root: Path, open_resources: Callable[[], StorageRuntime], *,
                 on_ready: Callable[[StorageRuntime], None] | None = None, source: str = "default",
                 config_error: StorageError | None = None, coordinate: bool = False):
        self._root, self._source = root, source
        self._open_resources, self._on_ready = open_resources, on_ready
        self._config_error = config_error
        self._coordinate = coordinate
        self._lock, self._close_lock = Condition(), Lock()
        self._notice_writes = 0
        self._phase: StoragePhase = "not_open"
        self._step: StorageStep | None = None
        self._error: StorageError | None = None
        self._storage: StorageRuntime | None = None
        self._cleanup: StorageRuntime | None = None
        self._attempt: Future | None = None
        self._recovery_source: str | None = None
        self._retry_source: str | None = None
        self._timer: Timer | None = None
        self._next_retry_at: str | None = None

    @property
    def phase(self) -> StoragePhase:
        with self._lock:
            return self._phase

    @property
    def storage(self) -> StorageRuntime | None:
        with self._lock:
            return self._storage if self._phase == "ready" else None

    @property
    def error(self) -> StorageError | None:
        with self._lock:
            return self._error

    def set_step(self, step: StorageStep) -> None:
        with self._lock:
            if self._phase == "opening":
                self._step = step

    def _status_locked(self) -> dict:
        ready = self._phase == "ready"
        storage = self._storage if ready else self._cleanup
        error = None
        if self._error is not None:
            details = (self._error.details or {}).copy()
            diagnostic_id = details.pop("diagnostic_id", None)
            error = {"code": self._error.code, "message": str(self._error),
                     "details": details or None, "diagnostic_id": diagnostic_id}
        return {"status": self._phase, "lifecycle_status": self._phase, "step": self._step,
                "data_root": {"path": str(storage.root if storage is not None else self._root), "source": self._source},
                "storage_instance_id": storage.workspaces.instance_id if ready else None,
                "capabilities": {"write": ready, "import": ready}, "error": error,
                "next_retry_at": self._next_retry_at}

    def _with_notices(self, result: dict) -> dict:
        from .notices import list_notices

        try:
            root = Path(result["data_root"]["path"]) if result["status"] == "ready" else self._active_root()
            result["data_root"]["path"] = str(root)
            result["notices"] = list_notices(root)
            result["notice_error"] = None
        except Exception as exc:
            diagnostic_id = str(uuid4())
            logger.exception("AstroPhoto notice read failed (%s)", diagnostic_id)
            failure = _public_failure(exc, diagnostic_id)
            details = (failure.details or {}).copy()
            details.pop("diagnostic_id", None)
            result["notices"] = []
            result["notice_error"] = {"code": failure.code, "message": str(failure),
                                      "details": details or None, "diagnostic_id": diagnostic_id}
        return result

    def _active_root(self) -> Path:
        if not self._coordinate:
            return self._root
        from .data_root import DataRoots

        return DataRoots(self._root).active_root()

    def _lock_active_root(self):
        if not self._coordinate:
            return nullcontext(self._root)
        from .data_root import DataRoots

        return DataRoots(self._root).lock_active_root()

    def status(self) -> dict:
        return self.view()[0]

    def view(self) -> tuple[dict, StorageRuntime | None]:
        with self._lock:
            result, storage = self._status_locked(), self._storage if self._phase == "ready" else None
        return self._with_notices(result), storage

    def _start_locked(self, source: str | None = None) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        self._next_retry_at = None
        self._phase, self._step = "opening", "checking_directory"
        self._recovery_source = source
        attempt = self._attempt = Future()
        Thread(target=self._finish_open, args=(attempt, source), daemon=True, name="astrophoto-storage-open").start()

    def open(self) -> dict:
        with self._lock:
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE")
            if self._phase != "ready" and self._attempt is None:
                self._start_locked(self._retry_source)
            result = self._status_locked()
        return self._with_notices(result)

    def recover_database(self, source: str) -> dict:
        from .paths import checked_path
        source = str(checked_path(source))
        with self._lock:
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE")
            if self._attempt is not None:
                if self._recovery_source != source:
                    raise StorageError("STORAGE_BUSY")
            elif self._phase == "ready":
                raise StorageError("TARGET_NOT_EMPTY")
            else:
                target = self._active_root() / DATABASE_FILE
                if any(Path(str(target) + suffix).exists() for suffix in ("", "-wal", "-shm", "-journal")):
                    raise StorageError("TARGET_NOT_EMPTY")
                self._start_locked(source)
            result = self._status_locked()
        return self._with_notices(result)

    def acknowledge_notices(self, ids: list[str]) -> dict:
        from .notices import acknowledge_notices

        with self._lock:
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE")
            if self._config_error is not None:
                raise self._config_error
            storage = self._storage if self._phase == "ready" else None
            self._notice_writes += 1
        try:
            if storage is not None:
                return acknowledge_notices(storage.root, ids)
            with self._lock_active_root() as root:
                return acknowledge_notices(root, ids)
        finally:
            with self._lock:
                self._notice_writes -= 1
                self._lock.notify_all()

    def wait(self) -> dict:
        with self._lock:
            attempt = self._attempt
        if attempt is not None:
            attempt.result()
        return self.status()

    def _schedule_locked(self) -> None:
        self._next_retry_at = (datetime.now(timezone.utc) + timedelta(seconds=self.RETRY_SECONDS)).isoformat().replace("+00:00", "Z")
        self._timer = Timer(self.RETRY_SECONDS, self._retry)
        self._timer.daemon = True
        self._timer.start()

    def _retry(self) -> None:
        with self._lock:
            self._timer = None
            if self._phase in {"waiting_retry", "waiting_user"} and self._attempt is None:
                self._start_locked(self._retry_source)

    def _finish_open(self, attempt: Future, source: str | None) -> None:
        storage = None
        failure = None
        unclosed = self._cleanup
        started = monotonic()
        record("storage.open", "started")
        try:
            if unclosed is not None:
                unclosed.close()
                unclosed = None
            if self._config_error is not None:
                raise self._config_error
            if source is not None:
                from .recovery import recover_database
                self.set_step("preparing_database")
                with self._lock_active_root() as root:
                    recover_database(root, source)
                source = None
            storage = self._open_resources()
            if self._on_ready is not None:
                self._on_ready(storage)
            with self._lock:
                if self._phase != "closing":
                    from .notices import publish_notices
                    publish_notices(storage.root)
                    self._storage = storage
                    self._phase, self._step, self._error = "ready", None, None
                    self._retry_source = None
        except BaseException as exc:
            if storage is not None:
                _cleanup_failed_open(storage, exc)
            unclosed = getattr(exc, "_astrophoto_unclosed_runtime", unclosed)
            diagnostic_id = str(uuid4())
            logger.exception("AstroPhoto storage open failed (%s)", diagnostic_id)
            failure = _public_failure(exc, diagnostic_id)
        finally:
            with self._lock:
                self._cleanup = unclosed
                self._storage = storage if failure is None else None
                if self._phase != "closing":
                    if failure:
                        self._phase = "waiting_user" if failure.code in self.USER_ERRORS else "waiting_retry"
                        self._error = failure
                        self._retry_source = source if self._phase == "waiting_retry" else None
                        self._schedule_locked()
                    else:
                        self._phase, self._step, self._error = "ready", None, None
                        self._retry_source = None
                self._attempt = None
                self._recovery_source = None
                attempt.set_result(None)
            record("storage.open", "finished", outcome="failed" if failure else "ready",
                   error_code=failure.code if failure else None, duration_ms=(monotonic() - started) * 1000)

    def close(self) -> None:
        with self._close_lock:
            with self._lock:
                if self._phase == "closed":
                    return
                self._phase, self._step, self._next_retry_at = "closing", None, None
                if self._timer is not None:
                    self._timer.cancel()
                    self._timer = None
                attempt = self._attempt
                self._lock.wait_for(lambda: self._notice_writes == 0)
            if attempt is not None:
                attempt.result()
            storage = self._storage or self._cleanup
            if storage is not None:
                storage.close()
            with self._lock:
                self._storage = self._cleanup = None
                self._error = None
                self._phase = "closed"
