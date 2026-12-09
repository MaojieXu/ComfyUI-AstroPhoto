"""Compact terminal task metadata without deleting summaries or managed files."""

from __future__ import annotations

import logging
from time import time_ns

from sqlalchemy import delete, func, select

from ..core.errors import FailureEvidence, StorageError
from ..database.library_models import LibraryRecord
from ..database.models import StorageOperation
from ..system import runlog
from .locations import TERMINAL

logger = logging.getLogger(__name__)
DAY_NS = 24 * 60 * 60 * 1_000_000_000
SUCCESS_DETAILS_NS = 30 * DAY_NS
FAILED_DETAILS_NS = 90 * DAY_NS
UNCERTAIN = {"EXPORT_COMMIT_UNCERTAIN", "RECOVERY_REQUIRED", "SIRIL_RESULT_UNCONFIRMED"}
_OPERATION_REQUEST = ("workspace_id", "idempotency_key", "origin")
_OPERATION_PLAN = ("workspace_id", "group_id", "_trace_id")
_RECEIPT = ("processed", "total", "copied", "skipped", "failed", "verification",
            "completed_bytes", "started_ns", "finished_ns", "error")


def _row_needs_details(operation):
    receipt = operation.receipt if isinstance(operation.receipt, dict) else {}
    if operation.phase not in TERMINAL or operation.phase == "committed" or operation.phase == "paused":
        return True
    if operation.error in UNCERTAIN:
        return True
    for key in ("retryable", "cleanup_pending", "binding_error", "project_error"):
        if receipt.get(key):
            return True
    return False


def _operation_threshold(operation, receipt):
    if operation.phase in {"failed", "cancelled"} or receipt.get("failed") or receipt.get("skipped"):
        return FAILED_DETAILS_NS
    return SUCCESS_DETAILS_NS


def _compact_operation(operation, now, *, dry_run=False):
    receipt = operation.receipt if isinstance(operation.receipt, dict) else {}
    if _row_needs_details(operation):
        return "protected"
    finished = receipt.get("finished_ns")
    # Completion time is required: created time cannot prove the retention window.
    if not isinstance(finished, int):
        return "protected"
    if now - finished < _operation_threshold(operation, receipt):
        return "young"
    request = operation.request if isinstance(operation.request, dict) else {}
    plan = operation.plan if isinstance(operation.plan, dict) else {}
    if not dry_run:
        operation.request = {key: request[key] for key in _OPERATION_REQUEST if key in request}
        operation.plan = {key: plan[key] for key in _OPERATION_PLAN if key in plan}
        operation.receipt = {key: receipt[key] for key in _RECEIPT if key in receipt}
    return "compacted"


def _direct_rows(session):
    return session.scalars(select(LibraryRecord).where(LibraryRecord.kind == "direct_import")).all()


def _compact_direct(session, job, now, *, dry_run=False):
    data = job.data if isinstance(job.data, dict) else {}
    if data.get("phase") not in {"completed", "cancelled"}:
        return "protected"
    if data.get("binding_error") or data.get("project_error"):
        return "protected"
    failed = session.scalar(select(func.count()).select_from(LibraryRecord).where(
        LibraryRecord.kind == "direct_import_entry",
        LibraryRecord.data["job_id"].as_string() == job.id,
        LibraryRecord.data["status"].as_string() == "failed",
    )) or 0
    if failed:
        return "protected"
    finished = data.get("finished_ns")
    if not isinstance(finished, int):
        return "protected"
    if now - finished < SUCCESS_DETAILS_NS:
        return "young"
    keep = {key: data[key] for key in ("key", "group_id", "phase", "created_ns", "finished_ns",
                                       "total", "copied", "binding_error", "project_error") if key in data}
    if not dry_run:
        session.execute(delete(LibraryRecord).where(
            LibraryRecord.kind == "direct_import_entry",
            LibraryRecord.data["job_id"].as_string() == job.id,
        ))
        job.data = keep
    return "compacted"


def _import_retryable(runtime, operation):
    plan = operation.plan if isinstance(operation.plan, dict) else {}
    if not plan.get("files"):
        return 0
    try:
        retryable = runtime.imports.retryable(operation) > 0
    except Exception as exc:
        # A task whose retryability cannot be determined must remain intact.
        error = StorageError(exc.code if isinstance(exc, StorageError) else "INTERNAL_STORAGE_ERROR",
                             diagnostic=(exc.diagnostic if isinstance(exc, StorageError) else None)
                             or FailureEvidence("check_receipt_retryability", "read_failed"))
        runlog.record_background("history.compact", operation.id, "host.storage", error)
        return True
    runlog.record_background("history.compact", operation.id, "host.storage", None)
    return retryable


def compact_tasks(runtime, *, now=None, dry_run=False):
    """Compact eligible terminal metadata and return counts.

    The operation/job rows remain queryable; only per-file details are removed.
    Active, paused, committed, retryable and uncertain tasks are never touched.
    """
    now = time_ns() if now is None else now
    counts = {"compacted": 0, "protected": 0, "young": 0, "dry_run": bool(dry_run)}
    try:
        with runtime.db.session(transaction="read" if dry_run else "write") as session:
            for operation in session.scalars(select(StorageOperation).where(StorageOperation.kind == "import")).all():
                receipt = operation.receipt if isinstance(operation.receipt, dict) else {}
                needs_retry_check = operation.phase in {"failed", "cancelled"} or bool(receipt.get("failed") or receipt.get("skipped"))
                if (operation.kind == "import" and needs_retry_check
                        and operation.phase not in {"committed", "paused"}
                        and _import_retryable(runtime, operation)):
                    counts["protected"] += 1
                    continue
                outcome = _compact_operation(operation, now, dry_run=dry_run)
                counts[outcome] += 1
            for job in _direct_rows(session):
                outcome = _compact_direct(session, job, now, dry_run=dry_run)
                counts[outcome] += 1
    except Exception as exc:
        if not dry_run:
            error = StorageError(exc.code if isinstance(exc, StorageError) else "INTERNAL_STORAGE_ERROR",
                                 diagnostic=(exc.diagnostic if isinstance(exc, StorageError) else None)
                                 or FailureEvidence("compact_task_history", "write_failed"))
            runlog.record_background("history.compact", "task_history", "host.storage", error)
        if not isinstance(exc, StorageError):
            logger.exception("Could not compact AstroPhoto task history")
        raise
    if not dry_run:
        runlog.record_background("history.compact", "task_history", "host.storage", None)
    if not dry_run and counts["compacted"]:
        runlog.record("history.compact", "finished", outcome="succeeded", source="host.storage",
                      stage="history", attrs={"compacted_count": int(counts["compacted"])})
    return counts
