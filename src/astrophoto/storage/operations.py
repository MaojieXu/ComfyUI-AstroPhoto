"""Persistent jobs and cross-process execution leases."""

import errno
import logging
from time import monotonic, time_ns
from concurrent.futures import Executor, ThreadPoolExecutor
from contextlib import ExitStack
from contextvars import copy_context
from threading import Lock
from typing import Literal
from uuid import UUID, uuid4

from filelock import FileLock, Timeout
from sqlalchemy import case, func, literal, or_, select, union_all

from ..core.errors import FailureEvidence, StorageError
from ..database.library_models import LibraryRecord
from ..database.models import StorageOperation
from ..system import runlog
from .locations import TERMINAL
from .paths import checked_path

logger = logging.getLogger(__name__)


ImportStatusValue = Literal["queued", "running", "completed", "partial", "failed", "cancelled"]


def classify_status(result):
    """Report the user-visible status of an import receipt."""
    phase = result["phase"]
    receipt = result["receipt"]
    if phase == "completed" and any(receipt.get(key) for key in ("failed", "skipped", "binding_error", "project_error")):
        status = "partial"
    else:
        status = "running" if phase in {"preparing", "importing", "publishing"} else phase
    return {**result, "status": status}


def write_operation(session, operation_id, **changes):
    """Persist a job transition in the transaction owned by its caller."""
    row = session.get(StorageOperation, operation_id)
    if "plan" in changes and isinstance(row.plan, dict):
        kept = {key: value for key, value in row.plan.items() if key.startswith("_")}
        changes["plan"] = {**changes["plan"], **kept}
    if changes.get("phase") in TERMINAL:
        receipt = changes.get("receipt")
        changes["receipt"] = {**(receipt if isinstance(receipt, dict) else row.receipt or {}),
                              "finished_ns": time_ns()}
    for key, value in changes.items():
        setattr(row, key, value)


class OperationScheduler:
    """Run operation attempts once at a time while preserving the submitting context."""

    def __init__(self, executor: Executor, run, closing):
        self._executor = executor
        self._run = run
        self._closing = closing
        self._scheduled: set[str] = set()
        self._retries = {}
        self._lock = Lock()

    def submit(self, operation_id: str, *, retry=False) -> None:
        context = copy_context()
        with self._lock:
            if operation_id in self._scheduled:
                if retry:
                    self._retries[operation_id] = context
                return
            self._scheduled.add(operation_id)
            try:
                future = self._executor.submit(context.run, self._run, operation_id)
            except RuntimeError:
                self._scheduled.discard(operation_id)
                raise
        future.add_done_callback(lambda _future: self._done(operation_id))

    def _done(self, operation_id: str) -> None:
        with self._lock:
            self._scheduled.discard(operation_id)
            retry = self._retries.pop(operation_id, None)
        if retry is not None and not self._closing.is_set():
            retry.run(self.submit, operation_id)


class Operations:
    def __init__(self, runtime):
        self.runtime = runtime
        self.db = runtime.db
        # Bound executing workers independently of the number of queued tasks.
        self.pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix="astrophoto-storage")
        self._node_readers: dict[str, ExitStack] = {}
        self._scheduler = OperationScheduler(self.pool, lambda operation_id: self.run(operation_id), runtime.closing)

    def find(self, kind, key, request):
        if not isinstance(key, str) or not 1 <= len(key) <= 128:
            raise StorageError("INVALID_IDEMPOTENCY_KEY",
                               diagnostic=FailureEvidence("accept_task", "validate_input"))
        with self.db.session() as session:
            operation = session.scalar(select(StorageOperation).where(
                StorageOperation.kind == kind, StorageOperation.key == key
            ))
            if operation and operation.request != request:
                raise StorageError("IDEMPOTENCY_CONFLICT",
                                   diagnostic=FailureEvidence("accept_task", "duplicate_resource"))
            return operation

    def create(self, kind, key, request, plan, *, short_task=False, operation_id=None):
        with self.db.session(transaction="write") as session:
            if operation_id is not None:
                task = "IMP-" + operation_id.replace("-", "")[:8].upper()
                if session.get(StorageOperation, operation_id) is not None or (short_task and session.get(LibraryRecord, task) is not None):
                    raise StorageError("IDEMPOTENCY_CONFLICT",
                                       diagnostic=FailureEvidence("accept_task", "duplicate_resource"))
            else:
                for _ in range(32):
                    operation_id = str(uuid4())
                    task = "IMP-" + operation_id.replace("-", "")[:8].upper()
                    if not short_task or session.get(LibraryRecord, task) is None:
                        break
                else:
                    raise StorageError("STORAGE_BUSY",
                                       diagnostic=FailureEvidence("accept_task", "state_conflict"))
            origin = runlog.origin_fields()
            if origin:
                plan = {**plan, "_origin": origin}
            operation = StorageOperation(id=operation_id, kind=kind, key=key, phase="queued",
                                         request=request, plan=plan, receipt={}, created_ns=time_ns())
            session.add(operation)
            if short_task:
                session.add(LibraryRecord(id=task, kind="catalog_task", data={"operation_id": operation_id}))
        runlog.record("operation.queued", "finished", outcome="accepted", operation_id=operation_id,
                      source="host.storage", stage="create",
                      attrs={"operation_kind": kind, "total_count": len(plan.get("files", ())) if kind == "import" else None,
                             "previous_operation_id": request.get("retry_remaining")})
        return operation

    def get(self, operation_id, kind=None):
        with self.db.session() as session:
            operation = session.get(StorageOperation, operation_id)
            if operation is None or operation.kind != "import" or kind not in (None, "import"):
                raise StorageError("OPERATION_NOT_FOUND",
                                   diagnostic=FailureEvidence("read_task_receipt", "lookup_missing"))
            return operation

    def resolve_catalog_task(self, task):
        with self.db.session() as session:
            alias = session.get(LibraryRecord, task)
            if alias is None or alias.kind != "catalog_task":
                raise StorageError("OPERATION_NOT_FOUND",
                                   diagnostic=FailureEvidence("resolve_task_reference", "lookup_missing"))
            operation_id = alias.data.get("operation_id") if isinstance(alias.data, dict) else None
            try:
                if not isinstance(operation_id, str) or str(UUID(operation_id)) != operation_id:
                    raise ValueError()
            except ValueError as exc:
                raise StorageError("RECOVERY_REQUIRED", "Invalid import task reference",
                                   diagnostic=FailureEvidence("resolve_task_reference", "read_failed")) from exc
            if task != "IMP-" + operation_id.replace("-", "")[:8].upper():
                raise StorageError("RECOVERY_REQUIRED", "Import task reference does not match operation",
                                   diagnostic=FailureEvidence("resolve_task_reference", "state_conflict"))
            operation = session.get(StorageOperation, operation_id)
            if operation is None or operation.kind != "import":
                raise StorageError("RECOVERY_REQUIRED", "Import task operation is missing or invalid",
                                   diagnostic=FailureEvidence("resolve_task_reference", "read_failed"))
            return operation_id

    def catalog_task_reference(self, operation_id):
        """Return the short task that names one catalog operation, or None when no intact alias does."""
        task = "IMP-" + operation_id.replace("-", "")[:8].upper()
        try:
            return task if self.resolve_catalog_task(task) == operation_id else None
        except StorageError as exc:
            if exc.code == "OPERATION_NOT_FOUND":
                return None
            raise

    def status(self, operation_id, kind):
        return self.status_from_row(self.get(operation_id, kind))

    def status_from_row(self, row):
        """Project the same task snapshot used to verify its catalog identity."""
        receipt = {key: value for key, value in row.receipt.items() if not key.startswith("_")}
        if row.kind == "import" and row.phase in TERMINAL:
            receipt["retryable"] = len(self.runtime.imports.retryable(row))
        cancellable = row.phase not in TERMINAL and row.phase != "committed"
        result = {"operation_id": row.id, "kind": row.kind, "phase": row.phase,
                  "uncertain": row.error in {"EXPORT_COMMIT_UNCERTAIN", "SIRIL_RESULT_UNCONFIRMED"},
                  "workspace_id": row.plan.get("workspace_id"), "receipt": receipt,
                  "created_ns": row.created_ns,
                  "origin": row.request.get("origin", "browser") if isinstance(row.request, dict) else "browser",
                  "cancel_requested": row.cancel_requested, "cancellable": cancellable,
                  "error": {"code": row.error} if row.error else None}
        return classify_status(result)

    def recent(self):
        with self.db.session() as session:
            active = session.scalars(select(StorageOperation).where(StorageOperation.kind == "import", StorageOperation.phase.not_in(TERMINAL))
                                     .order_by(StorageOperation.created_ns.desc())).all()
            finished = session.scalars(select(StorageOperation).where(StorageOperation.kind == "import", StorageOperation.phase.in_(TERMINAL))
                                       .order_by(StorageOperation.created_ns.desc()).limit(16)).all()
            rows = [*active, *finished]
            return [{"operation_id": row.id, "kind": row.kind, "phase": row.phase} for row in rows]

    def recent_receipts(self):
        """Return all active and all finished task receipts for the task panel."""
        direct_phase = LibraryRecord.data["phase"].as_string()
        active_direct = self.runtime.direct_imports.active_job_ids()
        displayed_phase = case(
            ((direct_phase == "importing") & LibraryRecord.id.not_in(active_direct), "paused"),
            else_=direct_phase,
        )
        inactive = (*TERMINAL, "paused")
        sources = union_all(
            select(StorageOperation.id.label("id"), StorageOperation.kind.label("kind"),
                   StorageOperation.phase.label("phase"), StorageOperation.created_ns.label("created")).where(StorageOperation.kind == "import"),
            select(LibraryRecord.id, literal("direct_import"), displayed_phase,
                   LibraryRecord.data["created_ns"].as_integer()).where(LibraryRecord.kind == "direct_import"),
        ).subquery()
        with self.db.session() as session:
            tasks = session.execute(select(sources).where(sources.c.phase.not_in(inactive)).order_by(
                sources.c.created.desc())).all()
            tasks.extend(session.execute(select(sources).where(sources.c.phase.in_(inactive)).order_by(
                sources.c.created.desc())).all())
            results = []
            for task in tasks:
                if task.kind != "direct_import":
                    results.append(self.status(task.id, task.kind))
                    continue
                job = session.get(LibraryRecord, task.id).data
                receipt = {"direct_import": True, "processed": job["copied"],
                           "copied": job["copied"], "total": job["total"]}
                if isinstance(job.get("finished_ns"), int):
                    receipt["finished_ns"] = job["finished_ns"]
                binding_error = job.get("binding_error")
                if binding_error is not None:
                    if not isinstance(binding_error, dict) or not isinstance(binding_error.get("code"), str):
                        raise StorageError("RECOVERY_REQUIRED", "Direct import has an invalid binding error",
                                           diagnostic=FailureEvidence("read_task_receipt", "read_failed"))
                    receipt["binding_error"] = {
                        key: binding_error[key] for key in ("code", "stage", "reason_code")
                        if isinstance(binding_error.get(key), str)
                    }
                index = LibraryRecord.data["index"].as_integer()
                errors = session.execute(select(index, LibraryRecord.data["error"].as_string(),
                                                func.json_type(LibraryRecord.data, "$.index"),
                                                func.json_type(LibraryRecord.data, "$.error")).where(
                    LibraryRecord.kind == "direct_import_entry",
                    LibraryRecord.data["job_id"].as_string() == task.id,
                    LibraryRecord.data["status"].as_string() == "failed",
                ).order_by(index).limit(100)).all()
                if (errors and job["copied"] >= job["total"] or
                        any(index_type != "integer" or type(offset) is not int or not 0 <= offset < job["total"]
                            or error_type != "text" or not isinstance(code, str) or not code
                            for offset, code, index_type, error_type in errors)):
                    raise StorageError("RECOVERY_REQUIRED", "Direct import has an invalid failed entry",
                                       diagnostic=FailureEvidence("read_task_receipt", "read_failed"))
                if job["copied"] < job["total"]:
                    receipt["errors"] = [{"entry": offset + 1, "code": code} for offset, code, _, _ in errors]
                results.append({"operation_id": task.id, "kind": "import", "phase": task.phase,
                                "created_ns": job.get("created_ns"), "origin": "browser",
                                "cancel_requested": bool(job.get("cancel_requested")),
                                "cancellable": task.phase in {"importing", "paused"} and not job.get("cancel_requested"),
                                "error": None, "receipt": receipt})
        return results

    def retain_node_result(self, operation_id: str, lease: ExitStack) -> None:
        """Keep the input across attempts, including pauses before a retry."""
        self._node_readers[operation_id] = lease.pop_all()

    def advance(self, operation_id, *, evidence: FailureEvidence | None = None, **changes):
        with self.db.session() as session:
            write_operation(session, operation_id, **changes)
            row = session.get(StorageOperation, operation_id)
        if (phase := changes.get("phase")) is not None and (row.kind != "import" or phase in TERMINAL):
            terminal = phase in TERMINAL
            if terminal and (reader := self._node_readers.pop(operation_id, None)) is not None:
                reader.close()
            receipt = row.receipt or {}
            partial = phase == "completed" and classify_status({"phase": phase, "receipt": receipt})["status"] == "partial"
            outcome = ("partial" if partial else {"completed": "succeeded", "failed": "failed",
                                                  "cancelled": "cancelled"}.get(phase)) if terminal else None
            if changes.get("error") in {"EXPORT_COMMIT_UNCERTAIN", "SIRIL_RESULT_UNCONFIRMED", "OPERATION_UNCONFIRMED"}:
                outcome = "unconfirmed"
            failed = outcome in {"failed", "partial", "unconfirmed"}
            total = receipt.get("total", len(row.plan.get("files", ())))
            issue = _item_failure(receipt) if failed else {}
            code = changes.get("error") or issue.get("code")
            evidence = evidence or (FailureEvidence(issue["stage"], issue["reason_code"])
                                    if "stage" in issue and "reason_code" in issue else None)
            runlog.record("operation.transition", "finished" if terminal else "progress",
                                 outcome=outcome, error_code=(code or "INTERNAL_STORAGE_ERROR") if failed
                                 else changes.get("error") if terminal else None,
                                 stage=evidence.stage if evidence is not None else phase if terminal else None,
                                 failure_role=("propagated" if issue else "primary") if failed else None,
                                 reason_code=(evidence.reason_code if evidence is not None else
                                              _receipt_reason(changes) if failed else
                                              "operation_cancelled" if outcome == "cancelled" else None),
                                 operation_id=operation_id, source="host.storage",
                                 attrs={"operation_phase": phase, "operation_kind": row.kind,
                                        "total_count": total,
                                        "copied_count": receipt.get("copied", 0),
                                        "failed_count": receipt.get("failed", 0),
                                        "pending_count": total - receipt.get("processed", 0)})

    def cancel(self, operation_id, kind):
        row = self.get(operation_id, kind)
        if row.phase not in TERMINAL and row.phase != "committed":
            self.advance(operation_id, cancel_requested=True)
            self.submit(operation_id)
        result = self.status(operation_id, kind)
        runlog.record("operation.attempt", "finished", outcome="succeeded", stage="request_import_cancel",
                      operation_id=operation_id, source="host.storage",
                      attrs={"operation_kind": kind, "action": "cancel", "operation_phase": result["phase"]})
        return result

    def retry(self, operation_id, kind):
        row = self.get(operation_id, kind)
        if row.kind == "import" and row.receipt.get("cleanup_pending"):
            self._recover_import(row)
        elif row.phase not in TERMINAL:
            self.advance(operation_id, error=None)
            self.submit(operation_id, retry=True)
        result = self.status(operation_id, kind)
        runlog.record("operation.attempt", "finished", outcome="succeeded", stage="request_import_retry",
                      operation_id=operation_id, source="host.storage",
                      attrs={"operation_kind": kind, "action": "retry", "operation_phase": result["phase"]})
        return result

    def checkpoint(self, operation_id):
        if self.get(operation_id).cancel_requested:
            raise StorageError("OPERATION_CANCELLED",
                               diagnostic=FailureEvidence("execute_task", "operation_cancelled"))

    def submit(self, operation_id, *, retry=False):
        self._scheduler.submit(operation_id, retry=retry)

    def recover(self):
        with self.db.session() as session:
            operations = list(session.scalars(select(StorageOperation).where(
                StorageOperation.kind == "import", or_(StorageOperation.phase.not_in(TERMINAL),
                    StorageOperation.receipt["cleanup_pending"].as_boolean().is_(True)))))
        for operation in operations:
            self._recover_import(operation)

    def _recover_import(self, operation):
        with runlog.origin_context(operation.plan.get("_origin")):
            try:
                self.runtime.imports.recover_interrupted(operation)
            except (StorageError, OSError) as exc:
                self.advance(operation.id, phase="cancelled", error="RECOVERY_REQUIRED",
                             receipt={**operation.receipt, "cleanup_pending": True})
                logger.warning("Interrupted import %s requires cleanup: %s", operation.id, exc)

    def close(self, *, startup_failure=False):
        try:
            self._close_workers(startup_failure=startup_failure)
        finally:
            while self._node_readers:
                self._node_readers.popitem()[1].close()

    def _close_workers(self, *, startup_failure):
        if startup_failure:
            # Startup has not accepted requests. Keep durable pending imports
            # intact; only drain work already running during recovery.
            self.pool.shutdown(cancel_futures=True)
            return
        try:
            with self.db.session() as session:
                rows = session.scalars(select(StorageOperation).where(
                    StorageOperation.kind == "import", StorageOperation.phase.not_in(TERMINAL)))
                for row in rows:
                    row.cancel_requested = True
        except BaseException:
            try:
                self.pool.shutdown()
            except BaseException:
                logger.exception("Could not stop storage workers after cancellation failed")
            raise
        else:
            self.pool.shutdown()
        with self.db.session() as session:
            unfinished = list(session.scalars(select(StorageOperation).where(
                StorageOperation.kind == "import", StorageOperation.phase.not_in(TERMINAL))))
        for row in unfinished:
            self._recover_import(row)

    def run(self, operation_id):
        try:
            lock = FileLock(checked_path(self.runtime.root / "runtime/locks" / f"operation-{operation_id}.lock"), timeout=0)
            with lock:
                row = self.get(operation_id)
                if row.phase in TERMINAL:
                    return
                with runlog.origin_context(row.plan.get("_origin")):
                    self._run_worker(row)
        except Timeout:
            return
        except Exception:
            logger.exception("Cannot reconcile AstroPhoto operation %s", operation_id)

    def _run_worker(self, row):
        operation_id = row.id
        started = monotonic()
        try:
            try:
                self.runtime.imports.run(row)
            except Exception as exc:
                self._record_worker_failure(operation_id, exc)
        except Exception:
            runlog.record(
                "operation.attempt", "finished", outcome="failed", error_code="INTERNAL_STORAGE_ERROR",
                stage="persist_worker_failure", reason_code="write_failed", failure_role="primary",
                operation_id=operation_id, duration_ms=(monotonic() - started) * 1000,
                source="host.storage", attrs={"operation_kind": row.kind, "operation_phase": row.phase})
            raise

    def _record_worker_failure(self, operation_id, exc) -> None:
        code = exc.code if isinstance(exc, StorageError) else "INTERNAL_STORAGE_ERROR"
        evidence = exc.diagnostic if isinstance(exc, StorageError) else None
        if isinstance(exc, OSError):
            if exc.errno == errno.ENOSPC or getattr(exc, "winerror", 0) == 112:
                code = "INSUFFICIENT_DISK_SPACE"
            elif exc.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
                code = "STORAGE_PATH_UNWRITABLE"
        current = self.get(operation_id)
        # Retain the last durable checkpoint if publication may already have started.
        if code == "OPERATION_CANCELLED" and current.phase != "committed":
            self.advance(operation_id, phase="cancelled", error=code, evidence=evidence)
        elif (current.phase in {"committed", "publishing"}
                or code in {"STORAGE_BUSY", "INTERNAL_STORAGE_ERROR", "WORKSPACE_OFFLINE", "WORKSPACE_READ_ONLY"}
                or current.phase == "copying" and code in {"FILE_COPY_FAILED", "INSUFFICIENT_DISK_SPACE", "STORAGE_PATH_UNWRITABLE"}):
            self.advance(operation_id, error=code)
            evidence = evidence or FailureEvidence(current.phase, "task_failed")
            runlog.record("operation.transition", "observed", outcome="failed", error_code=code,
                                     stage=evidence.stage, reason_code=evidence.reason_code, failure_role="primary",
                                     operation_id=operation_id, source="host.storage",
                                     attrs={"operation_kind": current.kind, "operation_phase": current.phase})
        else:
            self.advance(operation_id, phase="failed", error=code, evidence=evidence)


def _item_failure(receipt: dict) -> dict:
    """Select the first known cause of a terminal import receipt."""
    errors = receipt.get("errors") or []
    return errors[0] if errors else receipt.get("binding_error") or receipt.get("project_error") or {}


def _receipt_reason(changes: dict) -> str:
    """Describe a terminal task failure from its receipt evidence."""
    receipt = changes.get("receipt") if isinstance(changes.get("receipt"), dict) else {}
    if receipt.get("cleanup_pending"):
        return "temporary_cleanup_failed"
    if any(receipt.get(key) for key in ("failed", "skipped", "binding_error", "project_error")):
        return "receipt_items_failed"
    return "committed_receipt_not_verified"
