"""Persist direct import transitions inside the caller's transaction."""

from sqlalchemy import delete
from time import time_ns

from ...core.errors import FailureEvidence, StorageError
from ... import change_log
from ...database.library_models import LibraryRecord
from . import queries

INTENT_FIELDS = {"writing", "publish_stat", "directory_intent"}


def save_preview(session, preview_id, data, now):
    session.execute(delete(LibraryRecord).where(
        LibraryRecord.kind == queries.PREVIEW, LibraryRecord.data["expires"].as_float() < now,
    ))
    session.add(LibraryRecord(id=preview_id, kind=queries.PREVIEW, data=data))


def start_job(session, preview, key, created_ns):
    plan = preview.data
    entries = plan["entries"]
    preview.kind = queries.JOB
    preview.data = {
        "key": key, "phase": "importing", "group_id": plan["group_id"], "attributes": plan["attributes"],
        "parallel": plan["parallel"], "total": len(entries), "copied": 0, "created_ns": created_ns,
        "catalog": plan.get("catalog"),
        "project": plan.get("project"),
        "lanes": {target["workspace_id"]: target["lane"] for target in plan["workspaces"]},
    }
    change_log.queue(session, "operation.queued", "start_direct_import", outcome="accepted",
                     operation_id=preview.id, attrs={"operation_kind": "direct_import", "total_count": len(entries)})
    for index, item in enumerate(entries):
        session.add(LibraryRecord(id=item["id"], kind=queries.ENTRY, data={
            **item, "job_id": preview.id, "index": index, "status": "pending", "error": None,
        }))


def begin_entry_write(session, job_id, entry_id, expected, workspace_id, lane):
    row = queries.entry(session, job_id, entry_id)
    if row.data != expected:
        raise StorageError("STORAGE_BUSY")
    row.data = {**expected, "workspace_id": workspace_id, "lane": lane,
                "writing": True, "status": "pending", "error": None}


def set_entry_identity(session, job_id, entry_id, identity):
    row = queries.entry(session, job_id, entry_id)
    row.data = {**row.data, "publish_stat": identity}


def set_directory_intent(session, job_id, entry_id, intent):
    row = queries.entry(session, job_id, entry_id)
    row.data = {**row.data, "directory_intent": intent}


def clear_unstaged_entry(session, job_id, entry_id):
    row = queries.entry(session, job_id, entry_id)
    if not row.data.get("publish_stat"):
        row.data = {key: value for key, value in row.data.items() if key != "writing"}


def clear_intent(session, job_id, entry_id, *, unfinished_only=False):
    row = queries.entry(session, job_id, entry_id)
    if not unfinished_only or row.data["status"] != "copied":
        row.data = {key: value for key, value in row.data.items() if key not in INTENT_FIELDS}


def record_copy(session, job_id, entry_id, copied, completed, binding_error, project_result=None):
    job = queries.record(session, job_id, queries.JOB)
    row = queries.entry(session, job_id, entry_id)
    job.data = {**job.data, "copied": copied, "phase": "completed" if completed else "importing",
                "binding_error": binding_error, **(project_result or {})}
    if completed:
        job.data = {**job.data, "finished_ns": time_ns()}
        issue = binding_error or job.data.get("project_error")
        change_log.queue(session, "operation.transition", "finish_direct_import",
                         outcome="partial" if issue else "succeeded",
                         error_code=issue["code"] if issue else None,
                         reason_code="receipt_items_failed" if issue else None,
                         failure_role="propagated" if issue else None,
                         operation_id=job_id, attrs={"operation_kind": "direct_import", "operation_phase": "completed",
                         "total_count": job.data["total"], "copied_count": copied, "failed_count": 0,
                         "pending_count": 0})
    row.data = {**{key: value for key, value in row.data.items() if key not in INTENT_FIELDS},
                "status": "copied", "error": None}


def fail_entry(session, job_id, entry_id, code, evidence=None):
    row = queries.entry(session, job_id, entry_id)
    if row.data["status"] != "copied":
        row.data = {**row.data, "status": "failed", "error": code}
        evidence = evidence or FailureEvidence("receive_import_file", "file_copy_failed")
        change_log.queue(session, "operation.item", evidence.stage, outcome="failed", error_code=code,
                         reason_code=evidence.reason_code, failure_role="primary", operation_id=job_id,
                         attrs={"item_index": row.data["index"] + 1})


def request_cancel(session, job_id):
    job = queries.record(session, job_id, queries.JOB)
    if job.data["phase"] == "importing":
        job.data = {**job.data, "cancel_requested": True}


def finish_cancel(session, job_id):
    job = queries.record(session, job_id, queries.JOB)
    if job.data["phase"] == "importing":
        job.data = {**job.data, "phase": "cancelled", "finished_ns": time_ns()}
        failed = sum(item["status"] == "failed" for item in queries.receipt_entries(session, job_id))
        total, copied = job.data["total"], job.data["copied"]
        change_log.queue(session, "operation.transition", "cancel_direct_import", outcome="cancelled",
                         reason_code="operation_cancelled", operation_id=job_id, attrs={
                             "operation_kind": "direct_import", "operation_phase": "cancelled",
                             "total_count": total, "copied_count": copied, "failed_count": failed,
                             "pending_count": total - copied - failed,
                         })
