"""Coordinate opening and closing the one library attached to a host."""

from __future__ import annotations

import errno
import logging
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from filelock import Timeout

from ..core.errors import StorageError
from ..system.runlog import record
from .config import load_storage_settings

if TYPE_CHECKING:
    from .runtime import StorageRuntime

logger = logging.getLogger(__name__)

StoragePhase = Literal["not_open", "opening", "ready", "failed", "closing", "closed"]

_PUBLIC_MESSAGES = {
    "Asset database is missing. Restore the original database and try again.",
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
    root: Path, environ: Mapping[str, str], *, processing_bundle=None, host_temp=None, coordinate: bool = True,
) -> StorageRuntime:
    from .data_root import DataRoots
    from .runtime import StorageRuntime

    def initialize(path):
        return StorageRuntime.initialize(path, environ, processing_bundle=processing_bundle,
                                         recover_cache=coordinate, host_temp=host_temp, validate_default=coordinate)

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
    def __init__(
        self, root: Path, open_resources: Callable[[], StorageRuntime], *,
        on_ready: Callable[[StorageRuntime], None] | None = None, source: str = "default",
        config_error: StorageError | None = None,
    ):
        self._root = root
        self._source = source
        self._open_resources = open_resources
        self._on_ready = on_ready
        self._config_error = config_error
        self._lock = Lock()
        self._close_lock = Lock()
        self._phase: StoragePhase = "failed" if config_error else "not_open"
        self._error = config_error
        self._storage: StorageRuntime | None = None
        self._cleanup: StorageRuntime | None = None
        self._attempt: Future | None = None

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

    def _status_locked(self) -> dict:
        ready = self._phase == "ready"
        storage = self._storage if ready else self._cleanup
        result = {
            "status": self._phase,
            "lifecycle_status": self._phase,
            "data_root": {"path": str(storage.root if storage is not None else self._root), "source": self._source},
            "storage_instance_id": storage.workspaces.instance_id if ready else None,
            "capabilities": {"write": ready, "import": ready},
        }
        if self._error is not None:
            result["reason"] = self._error.code
            result["error"] = {"code": self._error.code, "message": str(self._error)}
            if self._error.details is not None:
                result["error"]["details"] = self._error.details.copy()
        return result

    def status(self) -> dict:
        return self.view()[0]

    def view(self) -> tuple[dict, StorageRuntime | None]:
        with self._lock:
            return self._status_locked(), self._storage if self._phase == "ready" else None

    def open(self) -> dict:
        with self._lock:
            if self._phase == "ready":
                return self._status_locked()
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE")
            if self._config_error is not None:
                error = self._config_error
                raise StorageError(error.code, str(error), details=error.details)
            attempt = self._attempt
            start = attempt is None
            if start:
                attempt = self._attempt = Future()
                self._phase = "opening"
                self._error = None
        if start:
            self._finish_open(attempt)
        receipt, error = attempt.result()
        if error is not None:
            raise StorageError(error.code, str(error), details=error.details)
        return receipt

    def _finish_open(self, attempt: Future) -> None:
        storage = None
        failure = None
        unclosed = self._cleanup
        started = monotonic()
        record("storage.open", "started")
        try:
            if unclosed is not None:
                unclosed.close()
                unclosed = None
            storage = self._open_resources()
            if self._on_ready is not None:
                self._on_ready(storage)
        except BaseException as exc:
            if storage is not None:
                _cleanup_failed_open(storage, exc)
            unclosed = getattr(exc, "_astrophoto_unclosed_runtime", unclosed)
            diagnostic_id = str(uuid4())
            logger.exception("AstroPhoto storage open failed (%s)", diagnostic_id)
            failure = _public_failure(exc, diagnostic_id)
            if not isinstance(exc, Exception):
                raise
        finally:
            with self._lock:
                self._cleanup = unclosed
                self._storage = storage if failure is None else None
                if self._phase == "closing":
                    failure = failure or StorageError("STORAGE_UNAVAILABLE")
                else:
                    self._phase = "failed" if failure else "ready"
                    self._error = failure
                attempt.set_result((self._status_locked(), failure))
                self._attempt = None
            record("storage.open", "finished", outcome="failed" if failure else "ready",
                   error_code=failure.code if failure else None, duration_ms=(monotonic() - started) * 1000)

    def close(self) -> None:
        with self._close_lock:
            with self._lock:
                if self._phase == "closed":
                    return
                self._phase = "closing"
                attempt = self._attempt
            if attempt is not None:
                attempt.result()
            storage = self._storage or self._cleanup
            if storage is not None:
                storage.close()
            with self._lock:
                self._storage = self._cleanup = None
                self._error = None
                self._phase = "closed"
