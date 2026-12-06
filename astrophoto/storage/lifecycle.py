"""Coordinate opening and closing the one library attached to a host."""

from __future__ import annotations

import errno
import logging
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from contextlib import contextmanager, nullcontext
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
    from ..app import AstroPhotoRuntime

logger = logging.getLogger(__name__)

StoragePhase = Literal["not_open", "opening", "waiting_retry", "waiting_user", "ready", "relocating", "resetting",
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
}


def open_storage_resources(
    root: Path, environ: Mapping[str, str], *, processing_bundle=None, host_temp=None, coordinate: bool = True, progress=None,
) -> AstroPhotoRuntime:
    from ..app import AstroPhotoRuntime
    from .data_root import DataRoots
    from .reset import committed_reset, load_reset

    def initialize(path):
        journal = load_reset(path)
        if journal is not None and journal["format_version"] == 2 and committed_reset(path, journal) is None:
            raise StorageError("RECOVERY_REQUIRED", "Resume the interrupted rebuild before opening the database")
        return AstroPhotoRuntime.initialize(path, environ, processing_bundle=processing_bundle,
                                            recover_cache=coordinate, host_temp=host_temp,
                                            validate_default=coordinate, progress=progress)

    if progress is not None:
        progress("checking_directory")
    storage = (DataRoots(root).open(root, initialize) if coordinate else initialize(root))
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
            for key in ("path", "missing_config", "workspace_id", "schema", "expected_schema", "reason",
                        "config_invalid", "database_recovery_available"):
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


def _failure_envelope(error: StorageError) -> dict:
    details = (error.details or {}).copy()
    diagnostic_id = details.pop("diagnostic_id", None)
    return {"code": error.code, "message": str(error), "details": details or None,
            "diagnostic_id": diagnostic_id}


class StorageLifecycle:
    RETRY_SECONDS = 30
    USER_ERRORS = {"DATABASE_INVALID", "DEV_SCHEMA_RESET_REQUIRED", "RECOVERY_REQUIRED", "TARGET_NOT_EMPTY",
                   "INVALID_STORAGE_PATH"}

    def __init__(self, root: Path, open_resources: Callable[[], AstroPhotoRuntime], *,
                 on_ready: Callable[[AstroPhotoRuntime], None] | None = None, source: str = "default",
                 config_error: StorageError | None = None, coordinate: bool = False):
        self._root, self._source = root, source
        self._open_resources, self._on_ready = open_resources, on_ready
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
        self._relocation: dict | None = None
        self._reset: dict | None = None

    @property
    def phase(self) -> StoragePhase:
        with self._lock:
            return self._phase

    @property
    def storage(self) -> AstroPhotoRuntime | None:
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
        error = None if self._error is None else _failure_envelope(self._error)
        active_path = self._root
        if self._relocation is not None:
            active_path = Path(self._relocation["source"])
        elif storage is not None:
            active_path = storage.root
        return {"status": self._phase, "lifecycle_status": self._phase, "step": self._step,
                "data_root": {"path": str(active_path), "source": self._source},
                "storage_instance_id": storage.workspaces.instance_id if ready else None,
                "capabilities": {"write": ready, "import": ready}, "error": error,
                "next_retry_at": self._next_retry_at, "relocation": self._relocation, "reset": self._reset}

    def _with_notices(self, result: dict) -> dict:
        from .notices import list_notices
        from .reset import load_reset, reset_backup_status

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

        return DataRoots(self._root).active_root()

    def _lock_active_root(self):
        if not self._coordinate:
            return nullcontext(self._root)
        from .data_root import DataRoots

        return DataRoots(self._root).lock_active_root()

    def status(self) -> dict:
        return self.view()[0]

    def view(self) -> tuple[dict, AstroPhotoRuntime | None]:
        with self._lock:
            result, storage = self._status_locked(), self._storage if self._phase == "ready" else None
        return self._with_notices(result), storage

    def _start_locked(self, source: str | None = None) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        self._next_retry_at = None
        self._relocation = None
        self._phase, self._step = "opening", "checking_directory"
        self._recovery_source = source
        attempt = self._attempt = Future()
        Thread(target=self._finish_open, args=(attempt, source), daemon=True, name="astrophoto-storage-open").start()

    def open(self) -> dict:
        with self._lock:
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE")
            if self._phase == "resetting":
                raise StorageError("STORAGE_BUSY")
            if self._phase != "ready" and self._attempt is None:
                self._start_locked(self._retry_source)
            result = self._status_locked()
        return self._with_notices(result)

    def relocate(self, target: str) -> dict:
        """Move the active Data Root in the background and reopen it at the target."""
        from .data_root import DataRoots
        from .paths import checked_path

        target = str(checked_path(target))
        with self._lock:
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE")
            if self._phase != "ready" or self._storage is None or self._attempt is not None:
                raise StorageError("STORAGE_BUSY")
            storage = self._storage
            source = str(storage.root)
        plan = DataRoots(source).plan(source, target)
        with self._lock:
            if self._phase != "ready" or self._storage is not storage or self._attempt is not None:
                raise StorageError("STORAGE_BUSY")
            self._relocation = {"source": source, "target": target, "step": "preparing",
                                "processed": 0, "total": plan["files"], "copy_bytes": plan["copy_bytes"],
                                "files": plan["files"], "free_bytes": plan["free_bytes"],
                                "external_workspaces": plan["external_workspaces"]}
            self._phase, self._step, self._error = "relocating", None, None
            self._next_retry_at = None
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            attempt = self._attempt = Future()
        Thread(target=self._finish_relocate, args=(attempt, source, target), daemon=True,
               name="astrophoto-storage-relocate").start()
        result = self._status_locked()
        return self._with_notices(result)

    def _finish_relocate(self, attempt: Future, source: str, target: str) -> None:
        from .data_root import DataRoots

        storage = self._storage
        replacement = None
        failure = None
        started = monotonic()
        record("storage.relocate", "started")
        try:
            if storage is None:
                raise StorageError("STORAGE_BUSY")
            with self._lock:
                self._storage = None
                self._cleanup = storage
                # New requests are already fenced by the relocating phase; let the
                # accepted ones finish before the database snapshot is taken.
                self._lock.wait_for(lambda: self._requests == 0)
            storage.close()
            with self._lock:
                self._cleanup = None
                if self._relocation is not None:
                    self._relocation["step"] = "copying"

            def progress(processed: int, _relative) -> None:
                with self._lock:
                    if self._relocation is not None:
                        self._relocation["step"] = "verifying" if processed > self._relocation["total"] else "copying"
                        self._relocation["processed"] = min(processed, self._relocation["total"])

            DataRoots(source).move(source, target, progress=progress)
            with self._lock:
                if self._relocation is not None:
                    self._relocation.update({"step": "switching", "source": target, "processed": self._relocation["total"]})
                if self._phase != "closing":
                    self._phase, self._step = "opening", "finalizing"
            replacement = self._open_resources()
            if self._on_ready is not None:
                self._on_ready(replacement)
            with self._lock:
                if self._phase == "closing":
                    replacement.close()
                    replacement = None
                else:
                    self._storage = replacement
                    self._phase, self._step, self._error = "ready", None, None
                    self._relocation = None
                    replacement = None
        except BaseException as exc:
            if replacement is not None:
                try:
                    replacement.close(startup_failure=True)
                except Exception:
                    logger.exception("Could not close storage after a failed Data Root move")
            diagnostic_id = str(uuid4())
            logger.exception("AstroPhoto Data Root move failed (%s)", diagnostic_id)
            failure = _public_failure(exc, diagnostic_id)
        finally:
            if failure is not None:
                try:
                    active = str(DataRoots(self._root).active_root())
                except Exception:
                    active = None
                failure.details = {**(failure.details or {}), **({"active": active} if active else {})}
            with self._lock:
                if failure is not None and self._phase != "closing":
                    self._storage = None
                    self._phase = "waiting_user" if failure.code in self.USER_ERRORS else "waiting_retry"
                    self._error = failure
                    if self._relocation is not None:
                        self._relocation["step"] = "failed"
                        if failure.details.get("active"):
                            self._relocation["source"] = failure.details["active"]
                    self._schedule_locked()
                self._attempt = None
                attempt.set_result(None)
            record("storage.relocate", "finished", outcome="failed" if failure else "ready",
                   error_code=failure.code if failure else None, duration_ms=(monotonic() - started) * 1000)

    def reset(self, backup_directory: str | None = None, backup_id: str | None = None) -> dict:
        """Back up the settings and database in the background, then rebuild and reopen them."""
        from .reset import require_idle

        if self._config_error is not None:
            raise self._config_error
        with self._lock:
            if self._phase in {"closing", "closed"}:
                raise StorageError("STORAGE_UNAVAILABLE")
            if self._phase == "resetting" or self._attempt is not None:
                raise StorageError("STORAGE_BUSY")
            previous = self._phase, self._step, self._error, self._reset
            storage = self._storage if self._phase == "ready" else None
            # Fence new requests first so none of them can reach the old database
            # while it is being moved, then let in-flight requests finish.
            self._phase, self._step, self._error = "resetting", None, None
            self._reset = {"step": "preparing", "backup_path": None, "moved": [], "error": None}
            self._lock.wait_for(lambda: self._requests == 0)
        try:
            if storage is not None:
                require_idle(storage)
            with self._lock:
                if self._phase != "resetting":
                    raise StorageError("STORAGE_UNAVAILABLE")
                if self._storage is not storage:
                    raise StorageError("STORAGE_BUSY")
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
        Thread(target=self._finish_reset, args=(attempt, backup_directory, backup_id), daemon=True,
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

    def _report_reset(self, step, moved=None, **metrics) -> None:
        with self._lock:
            if self._reset is None:
                return
            self._reset["step"] = step
            self._reset.update(metrics)
            if moved is not None and moved not in self._reset["moved"]:
                self._reset["moved"].append(moved)
            missing_backup = self._reset["backup_path"] is None
        if missing_backup:
            self._sync_reset_journal()

    def _sync_reset_journal(self) -> None:
        """Keep the backup path and moved files visible even when the reset stops."""
        from .reset import load_reset, reset_backup_status

        try:
            journal = load_reset(self._active_root())
        except (StorageError, OSError):
            return
        if journal is None:
            return
        with self._lock:
            if self._reset is not None:
                self._reset["backup_path"] = journal["backup"]
                self._reset["moved"] = list(journal["moved"])
                self._reset.update(reset_backup_status(journal))

    def _finish_reset(self, attempt: Future, backup_directory: str | None, backup_id: str | None) -> None:
        from .reset import reset_storage

        storage = self._storage
        failure = None
        open_failure = None
        reopened = None
        closed = storage is None
        started = monotonic()
        record("storage.reset", "started")
        try:
            try:
                if storage is not None:
                    with self._lock:
                        self._storage = None
                        self._cleanup = storage
                    storage.close()
                    closed = True
                    with self._lock:
                        self._cleanup = None
                with self._lock:
                    if self._phase == "closing":
                        raise StorageError("STORAGE_UNAVAILABLE")
                with self._lock_active_root() as root:
                    result = reset_storage(root, backup_directory=backup_directory, backup_id=backup_id,
                                           progress=self._report_reset)
                with self._lock:
                    if self._reset is not None:
                        self._reset.update({"step": "reopening", "backup_path": result["backup_path"],
                                            "moved": result["moved"],
                                            "workspace_path": result["workspace"]["path"],
                                            "workspace_created": result["workspace"].get("new", False)})
                reopened = self._open_reset_result(completed=True)
                with self._lock:
                    if self._reset is not None:
                        self._reset.update(pending=False, backup_available=True, backup_reselect=False)
            except BaseException as exc:
                diagnostic_id = str(uuid4())
                logger.exception("AstroPhoto storage reset failed (%s)", diagnostic_id)
                failure = _public_failure(exc, diagnostic_id)
                self._sync_reset_journal()
                # The reset rolled back or stopped after moving files. Reopen the
                # untouched data when that is still possible.
                if closed:
                    try:
                        reopened = self._open_reset_result(completed=False)
                    except BaseException as reopen_exc:
                        logger.exception("AstroPhoto storage could not reopen after a failed reset")
                        open_failure = _public_failure(reopen_exc, str(uuid4()))
                        self._add_recovery_hints(open_failure)
                        reopened = None
        finally:
            try:
                self._apply_reset_outcome(reopened, failure, open_failure)
            except BaseException:
                logger.exception("Could not record the outcome of an AstroPhoto reset")
            finally:
                with self._lock:
                    self._attempt = None
                    attempt.set_result(None)
                record("storage.reset", "finished", outcome="failed" if failure else "ready",
                       error_code=failure.code if failure else None, duration_ms=(monotonic() - started) * 1000)

    def _open_reset_result(self, *, completed: bool):
        """Reopen the reset Data Root and publish its notices.

        A failed reset only drops the journal when the rebuild itself proves
        complete, so an unfinished reset can always be retried from its journal.
        """
        from .notices import publish_notices
        from .reset import committed_reset, complete_pending_reset

        storage = self._open_resources()
        try:
            if self._on_ready is not None:
                self._on_ready(storage)
            publish_notices(storage.root)
            if completed or committed_reset(storage.root) is not None:
                complete_pending_reset(storage.root)
        except BaseException:
            try:
                storage.close()
            except Exception:
                logger.exception("Could not close storage after a failed reset reopen")
                storage.retain_for_cleanup()
            raise
        return storage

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
                raise StorageError("STORAGE_UNAVAILABLE")
            if self._phase == "relocating":
                raise StorageError("STORAGE_BUSY")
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
            if self._phase in {"relocating", "resetting"}:
                raise StorageError("STORAGE_BUSY")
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
            details=details,
        )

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
                    self._storage = storage
                    self._phase, self._step, self._error = "ready", None, None
                    self._relocation = None
                    self._retry_source = None
        except BaseException as exc:
            if storage is not None:
                _cleanup_failed_open(storage, exc)
            unclosed = getattr(exc, "_astrophoto_unclosed_runtime", unclosed)
            diagnostic_id = str(uuid4())
            logger.exception("AstroPhoto storage open failed (%s)", diagnostic_id)
            failure = self._interrupted_reset_failure(_public_failure(exc, diagnostic_id))
            self._add_recovery_hints(failure)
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
                self._lock.wait_for(lambda: self._notice_writes == 0 and self._requests == 0)
            if attempt is not None:
                attempt.result()
            storage = self._storage or self._cleanup
            if storage is not None:
                storage.close()
            with self._lock:
                self._storage = self._cleanup = None
                self._error = None
                self._relocation = None
                self._phase = "closed"
