"""Persist direct import transitions inside the caller's transaction."""

from sqlalchemy import delete
from time import time_ns

from ...core.errors import StorageError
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
    row.data = {**{key: value for key, value in row.data.items() if key not in INTENT_FIELDS},
                "status": "copied", "error": None}


def fail_entry(session, job_id, entry_id, code):
    row = queries.entry(session, job_id, entry_id)
    if row.data["status"] != "copied":
        row.data = {**row.data, "status": "failed", "error": code}


def request_cancel(session, job_id):
    job = queries.record(session, job_id, queries.JOB)
    if job.data["phase"] == "importing":
        job.data = {**job.data, "cancel_requested": True}


def finish_cancel(session, job_id):
    job = queries.record(session, job_id, queries.JOB)
    if job.data["phase"] == "importing":
        job.data = {**job.data, "phase": "cancelled", "finished_ns": time_ns()}
