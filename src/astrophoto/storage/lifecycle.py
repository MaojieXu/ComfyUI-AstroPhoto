"""Coordinate opening and closing the one library attached to a host."""

from __future__ import annotations

import errno
import logging
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from contextlib import contextmanager, nullcontext
from contextvars import copy_context
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Condition, Lock, Thread, Timer
from time import monotonic
from typing import TYPE_CHECKING, Literal

from filelock import Timeout

from ..core.errors import FailureEvidence, StorageError
from ..system.runlog import current_correlation, record, record_background
from .config import load_storage_settings
from .initializer import DATABASE_FILE
from .root_rebuild import acquire_root_lock, complete_rebuild, prepare_rebuild, rebuild_record_path

if TYPE_CHECKING:
    from ..app import AstroPhotoRuntime

logger = logging.getLogger(__name__)

StoragePhase = Literal["not_open", "opening", "waiting_retry", "waiting_user", "ready", "resetting",
                        "closing", "closed"]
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
    "The Data Root is in use by another host",
    "Could not rename the Data Root to its backup",
    "The Data Root rebuild journal is invalid",
    "The Data Root or its backup changed during rebuild",
    "The Data Root to back up is missing",
}


def open_storage_resources(
    root: Path, environ: Mapping[str, str], *, processing_bundle=None, host_temp=None, coordinate: bool = True, progress=None,
) -> AstroPhotoRuntime:
    from ..app import AstroPhotoRuntime
    from .data_root import DataRoots
    from .reset import committed_reset, load_reset, reset_storage

    def initialize(path):
        journal = load_reset(path)
        if journal is not None and journal["format_version"] == 2 and committed_reset(path, journal) is None:
            reset_storage(path)
        return AstroPhotoRuntime.initialize(path, environ, processing_bundle=processing_bundle,
                                            recover_cache=coordinate, host_temp=host_temp,
                                            validate_default=coordinate, progress=progress)

    if progress is not None:
        progress("checking_directory")
    storage = (DataRoots(root, expected_root=root).open(root, initialize) if coordinate else initialize(root))
    try:
        load_storage_settings(storage.root)
    except BaseException as exc:
        _cleanup_failed_open(storage, exc)
        raise
    return storage


def _cleanup_failed_open(storage: AstroPhotoRuntime, failure: BaseException) -> None:
    try:
        storage.close(startup_failure=True)
    except Exception:
        logger.exception("AstroPhoto storage cleanup after open failure failed")
        storage.retain_for_cleanup()
        failure._astrophoto_unclosed_runtime = storage


def _public_failure(exc: BaseException, *, stage: str = "open_storage") -> StorageError:
    details: dict = {}
    message = None
    code = "STORAGE_INITIALIZATION_FAILED"
    evidence = FailureEvidence(stage, "handler_exception")
    if isinstance(exc, StorageError):
        code = exc.code
        reason = "store_lock_held" if isinstance(exc.__cause__, Timeout) else "state_conflict"
        evidence = exc.diagnostic or FailureEvidence(stage, reason)
        if code == "DEV_SCHEMA_RESET_REQUIRED":
            message = "This asset database is incompatible with V1. Restore a supported asset database and try again."
        elif code == "RECOVERY_REQUIRED" and str(exc).startswith("Active Data Root is unavailable: "):
            message = "The active Data Root is unavailable or its storage manifest is missing"
        elif code == "DIAGNOSTICS_RESET_BLOCKED":
            message = str(exc)
        elif str(exc) in _PUBLIC_MESSAGES:
            message = str(exc)
        if exc.details:
            for key in ("path", "missing_config", "workspace_id", "schema", "expected_schema", "reason",
                        "config_invalid", "database_recovery_available", "entries", "stage", "reason_code"):
                if key in exc.details:
                    details[key] = exc.details[key]
    elif isinstance(exc, Timeout):
        code = "STORAGE_BUSY"
        evidence = FailureEvidence(stage, "request_deadline_exceeded")
    elif isinstance(exc, OSError):
        evidence = FailureEvidence(stage, "read_failed")
        if exc.errno == errno.ENOSPC or getattr(exc, "winerror", 0) == 112:
            code = "INSUFFICIENT_DISK_SPACE"
            evidence = FailureEvidence(stage, "insufficient_disk_space")
        elif exc.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
            code = "STORAGE_PATH_UNWRITABLE"
            evidence = FailureEvidence(stage, "storage_path_permission_denied")
    correlation = current_correlation()
    if correlation is not None and correlation.request_id is not None:
        details["request_id"] = correlation.request_id
    return StorageError(code, message, details=details, diagnostic=evidence)


def _failure_envelope(error: StorageError) -> dict:
    details = (error.details or {}).copy()
    envelope = {"code": error.code, "message": str(error), "details": details or None}
    if error.diagnostic is not None:
        envelope.update(stage=error.diagnostic.stage, reason_code=error.diagnostic.reason_code)
    return envelope


class StorageLifecycle:
    RETRY_SECONDS = 30
    USER_ERRORS = {"DATABASE_INVALID", "DEV_SCHEMA_RESET_REQUIRED", "RECOVERY_REQUIRED", "TARGET_NOT_EMPTY",
                   "INVALID_STORAGE_PATH", "WORKSPACE_IDENTITY_MISMATCH"}

    def __init__(self, root: Path, open_resources: Callable[[], AstroPhotoRuntime], *,
                 on_ready: Callable[[AstroPhotoRuntime], None] | None = None, source: str = "default",
                 config_error: StorageError | None = None, coordinate: bool = False,
                 on_reset: Callable[[], None] | None = None):
        self._root, self._source = root, source
        self._open_resources, self._on_ready = open_resources, on_ready
        self._on_reset = on_reset
        self._config_error = config_error
        self._coordinate = coordinate
        self._lock, self._close_lock = Condition(), Lock()
        self._notice_writes = 0
        self._requests = 0
        self._phase: StoragePhase = "not_open"
        self._step: StorageStep | None = None
        self._error: StorageError | None = None
        self._storage: AstroPhotoRuntime | None = None
        self._cleanup: AstroPhotoRuntime | None = None
        self._attempt: Future | None = None
        self._recovery_source: str | None = None
        self._retry_source: str | None = None
        self._timer: Timer | None = None
        self._next_retry_at: str | None = None
        self._reset: dict | None = None

    @property
    def phase(self) -> StoragePhase:
        with self._lock:
            return self._phase

    @property
    def storage(self) -> AstroPhotoRuntime | None:
        with self._lock:
            return self._storage if self._phase == "ready" else None

    def binding(self) -> dict:
        """Return the lifecycle phase and published storage identity without probing the library."""
        with self._lock:
            ready = self._phase == "ready"
            return {"phase": self._phase,
                    "storage_instance_id": self._storage.workspaces.instance_id if ready else None}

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
        error = None if self._error is None else _failure_envelope(self._error)
        active_path = self._root
        if storage is not None:
            active_path = storage.root
        return {"status": self._phase, "lifecycle_status": self._phase, "step": self._step,
                "data_root": {"path": str(active_path), "source": self._source},
                "storage_instance_id": storage.workspaces.instance_id if ready else None,
                "capabilities": {"write": ready, "import": ready}, "error": error,
                "next_retry_at": self._next_retry_at, "reset": self._reset}

    def _with_notices(self, result: dict) -> dict:
        from .notices import list_notices
        from .reset import load_reset, reset_backup_status

        if result["status"] == "resetting":
            return {**result, "notices": [], "notice_error": None}

        try:
            root = Path(result["data_root"]["path"]) if result["status"] == "ready" else self._active_root()
            result["data_root"]["path"] = str(root)
            result["notices"] = list_notices(root)
            result["notice_error"] = None
        except Exception as exc:
            failure = _public_failure(exc, stage="read_notices")
            record_background("storage.open", "notices", "host.lifecycle", failure)
            result["notices"] = []
            result["notice_error"] = _failure_envelope(failure)
        else:
            record_background("storage.open", "notices", "host.lifecycle", None)
        receipt = result.get("reset")
        if receipt and receipt["step"] == "failed" and result["status"] in {"ready", "waiting_user", "waiting_retry"}:
            try:
                journal = load_reset(Path(result["data_root"]["path"]))
                if journal is not None:
                    result["reset"] = {**receipt, **reset_backup_status(journal)}
            except (StorageError, OSError):
                pass  # The recorded failure remains visible when its journal cannot be inspected.
        return result

    def _active_root(self) -> Path:
        if not self._coordinate:
            return self._root
        from .data_root import DataRoots

        return DataRoots(self._root, expected_root=self._root).active_root()

    def _lock_active_root(self):
        if not self._coordinate:
            return nullcontext(self._root)
        from .data_root import DataRoots

        return DataRoots(self._root, expected_root=self._root).lock_active_root()

    def status(self) -> dict:
        return self.view()[0]

    def view(self) -> tuple[dict, AstroPhotoRuntime | None]:
        with self._lock:
            result, storage = self._status_locked(), self._storage if self._phase == "ready" else None
        return self._with_notices(result), storage

    def _start_locked(self, source: str | None = None, *, automatic: bool = False) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        self._next_retry_at = None
        self._phase, self._step = "opening", "checking_directory"
        self._recovery_source = source
        attempt = self._attempt = Future()
        Thread(target=copy_context().run, args=(self._finish_open, attempt, source, automatic), daemon=True,
               name="astrophoto-storage-open").start()

    def start(self) -> None:
        """Schedule the initial open without reading status files on the host event loop."""
        with self._lock:
            if self._phase == "not_open":
                self._start_locked()

    def open(self) -> dict:
        with self._lock:
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE",
                                   diagnostic=FailureEvidence("open_storage", "storage_closing"))
            if self._phase == "resetting":
                raise StorageError("STORAGE_BUSY",
                                   diagnostic=FailureEvidence("open_storage", "state_conflict"))
            if self._phase != "ready" and self._attempt is None:
                self._start_locked(self._retry_source)
            result = self._status_locked()
        return self._with_notices(result)

    def reset(self) -> dict:
        """Back up the entire Data Root, then initialize a fresh library."""
        from .reset import require_idle

        if self._config_error is not None:
            raise self._config_error
        with self._lock:
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE",
                                   diagnostic=FailureEvidence("reset_storage", "storage_closing"))
            if self._phase == "resetting" or self._attempt is not None:
                raise StorageError("STORAGE_BUSY",
                                   diagnostic=FailureEvidence("reset_storage", "state_conflict"))
            previous = self._phase, self._step, self._error, self._reset
            storage = self._storage if self._phase == "ready" else None
            # Fence new requests first so none of them can reach the old database
            # while it is being moved, then let in-flight requests finish.
            self._phase, self._step, self._error = "resetting", None, None
            self._reset = {"step": "preparing", "backup_path": None, "moved": [], "error": None}
            self._lock.wait_for(lambda: self._requests == 0 and self._notice_writes == 0)
        try:
            if storage is not None:
                require_idle(storage)
            with self._lock:
                if self._phase != "resetting":
                    raise StorageError("STORAGE_UNAVAILABLE",
                                       diagnostic=FailureEvidence("reset_storage", "storage_closing"))
                if self._storage is not storage:
                    raise StorageError("STORAGE_BUSY",
                                       diagnostic=FailureEvidence("reset_storage", "state_conflict"))
                self._next_retry_at = None
                self._retry_source = self._recovery_source = None
                if self._timer is not None:
                    self._timer.cancel()
                    self._timer = None
                attempt = self._attempt = Future()
        except BaseException:
            with self._lock:
                if self._phase == "resetting" and self._attempt is None:
                    self._phase, self._step, self._error, self._reset = previous
                    self._lock.notify_all()
            raise
        Thread(target=copy_context().run, args=(self._finish_reset, attempt), daemon=True,
               name="astrophoto-storage-reset").start()
        result = self._status_locked()
        return self._with_notices(result)

    @contextmanager
    def storage_request(self):
        """Lease the live runtime so a reset can stop it between requests."""
        with self._lock:
            storage = self._storage if self._phase == "ready" else None
            if storage is not None:
                self._requests += 1
        try:
            yield storage
        finally:
            if storage is not None:
                with self._lock:
                    self._requests -= 1
                    if not self._requests:
                        self._lock.notify_all()

    def _report_reset(self, step, **metrics) -> None:
        with self._lock:
            if self._reset is None:
                return
            self._reset["step"] = step
            self._reset.update(metrics)

    def _finish_reset(self, attempt: Future) -> None:
        storage = self._storage or self._cleanup
        reopened = None
        failure = None
        lease = None
        started = monotonic()
        record("storage.reset", "started", source="host.lifecycle", attrs={"step": "preparing"})
        try:
            if storage is not None:
                with self._lock:
                    self._storage = None
                    self._cleanup = storage
                storage.close(retain_coordination=True)
                lease, storage.coordination_lock = storage.coordination_lock, None
                with self._lock:
                    self._cleanup = None
            if lease is None:
                lease = acquire_root_lock(self._root)
            self._report_reset("backing_up")
            backup = prepare_rebuild(self._root, start=True, park_log=self._on_reset)
            self._report_reset("rebuilding", backup_path=str(backup), pending=True)
            reopened = self._open_resources()
            if self._on_ready is not None:
                self._on_ready(reopened)
            from .notices import publish_notices
            publish_notices(reopened.root)
            complete_rebuild(self._root)
            reopened.coordination_lock, lease = lease, None
            self._report_reset("completed", pending=False)
        except BaseException as exc:
            failure = _public_failure(exc, stage=f"reset_{self._reset['step']}")
            if reopened is not None:
                _cleanup_failed_open(reopened, exc)
                reopened = None
            self._cleanup = getattr(exc, "_astrophoto_unclosed_runtime", self._cleanup)
            if self._cleanup is not None and lease is not None:
                self._cleanup.coordination_lock, lease = lease, None
        finally:
            try:
                self._apply_reset_outcome(reopened, failure)
                evidence = failure.diagnostic if failure else None
                record("storage.reset", "finished", outcome="failed" if failure else "succeeded",
                       source="host.lifecycle", duration_ms=(monotonic() - started) * 1000,
                       error_code=failure.code if failure else None,
                       stage=evidence.stage if evidence else None,
                       reason_code=evidence.reason_code if evidence else None,
                       failure_role="primary" if failure else None,
                       attrs={"step": "failed" if failure else "completed"})
            finally:
                if lease is not None:
                    lease.release()
                with self._lock:
                    self._attempt = None
                    attempt.set_result(None)

    def _apply_reset_outcome(self, reopened, failure, open_failure=None) -> None:
        close_reopened = False
        with self._lock:
            if self._phase == "closing":
                close_reopened = reopened is not None
            elif reopened is not None:
                self._storage = reopened
                self._phase, self._step, self._error = "ready", None, None
                self._retry_source = None
            elif failure is not None:
                error = open_failure or failure
                self._storage = None
                self._phase = "waiting_user" if error.code in self.USER_ERRORS else "waiting_retry"
                self._error = error
                self._schedule_locked()
            if self._reset is not None:
                self._reset["step"] = "failed" if failure is not None else "completed"
                if failure is not None:
                    self._reset["error"] = _failure_envelope(failure)
            self._lock.notify_all()
        if close_reopened:
            reopened.close()

    def recover_database(self, source: str) -> dict:
        from .paths import checked_path
        source = str(checked_path(source))
        with self._lock:
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE", diagnostic=FailureEvidence(
                    "recover_asset_database", "storage_closing"))
            if self._attempt is not None:
                if self._recovery_source != source:
                    raise StorageError("STORAGE_BUSY", diagnostic=FailureEvidence(
                        "recover_asset_database", "state_conflict"))
            elif self._phase == "ready":
                raise StorageError("TARGET_NOT_EMPTY", diagnostic=FailureEvidence(
                    "recover_asset_database", "state_conflict"))
            else:
                target = self._active_root() / DATABASE_FILE
                if any(Path(str(target) + suffix).exists() for suffix in ("", "-wal", "-shm", "-journal")):
                    raise StorageError("TARGET_NOT_EMPTY", diagnostic=FailureEvidence(
                        "recover_asset_database", "duplicate_resource"))
                self._start_locked(source)
            result = self._status_locked()
        return self._with_notices(result)

    def acknowledge_notices(self, ids: list[str]) -> dict:
        from .notices import acknowledge_notices

        with self._lock:
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE",
                                   diagnostic=FailureEvidence("acknowledge_notices", "storage_closing"))
            if self._phase == "resetting":
                raise StorageError("STORAGE_BUSY",
                                   diagnostic=FailureEvidence("acknowledge_notices", "state_conflict"))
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

    def _add_recovery_hints(self, failure: StorageError) -> None:
        """Classify an open failure of an already initialized Data Root."""
        from .reset import recovery_hints

        try:
            root = self._active_root()
        except (StorageError, OSError):
            return
        details = dict(failure.details or {})
        for key, value in recovery_hints(root).items():
            details.setdefault(key, value)
        failure.details = details

    def _settle_pending_reset(self, root: Path) -> None:
        """Record the reset receipt and drop the journal only for a committed rebuild."""
        from .reset import committed_reset, complete_pending_reset, load_reset, reset_backup_status

        journal = load_reset(root)
        if journal is None:
            return
        committed = committed_reset(root, journal)
        if committed is not None:
            complete_pending_reset(root)
        with self._lock:
            self._reset = {"step": "completed" if committed is not None else "failed",
                           "backup_path": journal["backup"], "moved": list(journal["moved"]),
                           "workspace_path": journal["workspace"]["path"],
                           "workspace_created": journal["workspace"].get("new", False), "error": None}
            if committed is None:
                self._reset.update(reset_backup_status(journal))

    def _interrupted_reset_failure(self, failure: StorageError) -> StorageError:
        """Keep the reset receipt and explain an open failure caused by an interrupted reset."""
        from .reset import committed_reset, load_reset, recovery_hints, reset_backup_status

        try:
            root = self._active_root()
            journal = load_reset(root)
        except (StorageError, OSError):
            return failure
        if journal is None:
            return failure
        committed = committed_reset(root, journal)
        with self._lock:
            self._reset = {"step": "completed" if committed is not None else "failed",
                           "backup_path": journal["backup"], "moved": list(journal["moved"]),
                           "error": None if committed is not None else _failure_envelope(failure)}
            if committed is None:
                self._reset.update(reset_backup_status(journal))
        if committed is not None:
            return failure
        details = dict(failure.details or {})
        details.setdefault("reason", "reset_interrupted")
        details.setdefault("backup_path", journal["backup"])
        details.setdefault("moved", list(journal["moved"]))
        for key, value in recovery_hints(root).items():
            details.setdefault(key, value)
        return StorageError(
            "RECOVERY_REQUIRED",
            "The AstroPhoto data reset was interrupted. Retry the reset to finish it.",
            details=details, diagnostic=failure.diagnostic,
        )

    def _schedule_locked(self) -> None:
        self._next_retry_at = (datetime.now(timezone.utc) + timedelta(seconds=self.RETRY_SECONDS)).isoformat().replace("+00:00", "Z")
        self._timer = Timer(self.RETRY_SECONDS, copy_context().run, args=(self._retry,))
        self._timer.daemon = True
        self._timer.start()

    def _retry(self) -> None:
        with self._lock:
            self._timer = None
            if self._phase in {"waiting_retry", "waiting_user"} and self._attempt is None:
                self._start_locked(self._retry_source, automatic=True)

    def _finish_open(self, attempt: Future, source: str | None, automatic: bool) -> None:
        started = monotonic()
        storage = None
        failure = None
        unclosed = self._cleanup
        lease = None
        resuming = False
        try:
            if unclosed is not None:
                unclosed.close()
                unclosed = None
            if self._config_error is not None:
                raise self._config_error
            lease = acquire_root_lock(self._root)
            resuming = rebuild_record_path(self._root).exists()
            if resuming:
                with self._lock:
                    if self._phase != "closing":
                        self._phase, self._step = "resetting", None
                    self._reset = {"step": "backing_up", "backup_path": None, "moved": [], "error": None,
                                   "pending": True}
                backup = prepare_rebuild(self._root, park_log=self._on_reset)
                self._report_reset("rebuilding", backup_path=str(backup))
                source = None
            if source is not None:
                from .recovery import recover_database
                from .reset import load_reset
                self.set_step("preparing_database")
                with self._lock_active_root() as root:
                    if load_reset(root) is not None:
                        raise StorageError("RECOVERY_REQUIRED",
                                           "Finish the interrupted reset before restoring a database")
                    recover_database(root, source)
                source = None
            storage = self._open_resources()
            self._settle_pending_reset(storage.root)
            if self._on_ready is not None:
                self._on_ready(storage)
            with self._lock:
                if self._phase != "closing":
                    from .notices import publish_notices
                    publish_notices(storage.root)
                    if resuming:
                        complete_rebuild(self._root)
                        self._reset.update(step="completed", pending=False)
                        record("storage.reset", "finished", outcome="succeeded", source="host.lifecycle",
                               attrs={"step": "completed"}, duration_ms=(monotonic() - started) * 1000)
                    self._storage = storage
                    self._phase, self._step, self._error = "ready", None, None
                    self._retry_source = None
                storage.coordination_lock, lease = lease, None
        except BaseException as exc:
            if storage is not None:
                _cleanup_failed_open(storage, exc)
            unclosed = getattr(exc, "_astrophoto_unclosed_runtime", unclosed)
            if unclosed is not None and lease is not None:
                unclosed.coordination_lock, lease = lease, None
            stage = f"reset_{self._reset['step']}" if resuming else self._step or "open_storage"
            failure = self._interrupted_reset_failure(_public_failure(exc, stage=stage))
            if resuming:
                self._reset.update(step="failed", error=_failure_envelope(failure))
            self._add_recovery_hints(failure)
            if automatic:
                # Retries repeat the cause the reader already has; the background record keeps
                # one row per cause and the next ready open closes it with the retry count.
                record_background("storage.open", "data_root", "host.lifecycle", failure)
            else:
                evidence = failure.diagnostic or FailureEvidence(self._step or "open_storage", "state_conflict")
                cause = exc.__cause__ or exc
                error_number = getattr(cause, "winerror", None) or getattr(cause, "errno", None)
                if not record("storage.failed", "finished", source="host.lifecycle", outcome="failed",
                       stage=evidence.stage, error_code=failure.code, reason_code=evidence.reason_code,
                       failure_role="primary", duration_ms=(monotonic() - started) * 1000, attrs={
                           "exception_type": type(cause).__name__[:64],
                           "os_error_number": error_number if type(error_number) is int and error_number >= 0 else None,
                           "missing_evidence": "specific_storage_cause"
                           if evidence.reason_code in {"handler_exception", "state_conflict"} else None,
                       }):
                    logger.exception("AstroPhoto storage open failed")
        finally:
            if lease is not None:
                lease.release()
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
                        record("storage.ready", "finished", source="host.lifecycle", outcome="succeeded",
                               duration_ms=(monotonic() - started) * 1000)
                        record_background("storage.open", "data_root", "host.lifecycle", None)
                self._attempt = None
                self._recovery_source = None
                attempt.set_result(None)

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
                self._lock.wait_for(lambda: self._notice_writes == 0 and self._requests == 0)
            if attempt is not None:
                attempt.result()
            storage = self._storage or self._cleanup
            if storage is not None:
                storage.close()
            with self._lock:
                self._storage = self._cleanup = None
                self._error = None
                self._phase = "closed"
