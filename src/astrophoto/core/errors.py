"""Errors owned by the Extension, independent of transport and ComfyUI."""

import errno
import sqlite3
from contextvars import ContextVar
from dataclasses import dataclass, field

from filelock import Timeout
from sqlalchemy.exc import OperationalError

from .error_catalog import spec_for


class ConfigurationError(ValueError):
    """Invalid application configuration."""


@dataclass(frozen=True, slots=True)
class FailureEvidence:
    """The failure stage and confirmed reason a responsible layer observed.

    ``observed`` carries only allow-listed, non-identifying facts for the
    diagnostic event; business parameters stay in ``StorageError.details``.
    """

    stage: str
    reason_code: str
    observed: dict = field(default_factory=dict)


class StorageError(Exception):
    def __init__(self, code: str, message: str | None = None, *, details: dict | None = None,
                 diagnostic: FailureEvidence | None = None):
        self.code = code
        self.details = details
        self.diagnostic = diagnostic
        super().__init__(message or code)


# Set by a direct call, advanced by the transaction owner before COMMIT.
commit_started: ContextVar[bool | None] = ContextVar("commit_started", default=None)


class WriteUnconfirmed(StorageError):
    """A write reached COMMIT but no reliable receipt could be delivered."""


def classify_failure(exc: BaseException) -> StorageError | None:
    """Map a shared runtime failure to the error both entry points report, or None when unrelated."""
    if isinstance(exc, Timeout):
        return StorageError("STORAGE_BUSY", diagnostic=FailureEvidence("lock_active_root", "store_lock_held"))
    if isinstance(exc, OperationalError):
        code = getattr(exc.orig, "sqlite_errorcode", None)
        if isinstance(code, int) and code & 0xff in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
            return StorageError("STORAGE_BUSY",
                                diagnostic=FailureEvidence("execute_database_query", "state_conflict"))
        return StorageError("DATABASE_INVALID",
                            diagnostic=FailureEvidence("execute_database_query", "read_failed"))
    if isinstance(exc, OSError):
        if exc.errno == errno.ENOSPC or getattr(exc, "winerror", 0) == 112:
            return StorageError("INSUFFICIENT_DISK_SPACE",
                                diagnostic=FailureEvidence("write_file", "insufficient_disk_space"))
        if exc.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
            return StorageError("STORAGE_PATH_UNWRITABLE",
                                diagnostic=FailureEvidence("write_file", "source_path_invalid"))
    return None


def evidence_for(exc: StorageError) -> FailureEvidence:
    """Return the stage and reason that explain one failure code."""
    if exc.diagnostic is not None:
        return exc.diagnostic
    if exc.code == "STORAGE_NOT_OPEN":
        return FailureEvidence("require_storage", "storage_not_open")
    if exc.code == "TARGET_INSTANCE_MISMATCH":
        return FailureEvidence("authorize_runtime_binding", "runtime_binding_rejected")
    category = spec_for(exc.code).category
    if category == "denied":
        return FailureEvidence("authorize", "authorize")
    if category in {"input", "not_found"}:
        return FailureEvidence("validate_input", "validate_input")
    if category == "conflict":
        return FailureEvidence("apply_change", "handler_exception")
    if category == "busy":
        return FailureEvidence("apply_change", "state_conflict")
    return FailureEvidence("dispatch_handler", "handler_exception")
