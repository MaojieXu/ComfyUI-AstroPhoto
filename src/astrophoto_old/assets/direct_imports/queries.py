"""Database reads for upload plans, jobs and published file identities."""

from sqlalchemy import or_, select

from ...core.errors import FailureEvidence, StorageError
from ...database.catalog_models import SubframeCollection
from ...database.library_models import LibraryRecord
from ...database.models import AssetLocation

PREVIEW = "direct_import_preview"
JOB = "direct_import"
ENTRY = "direct_import_entry"


def record(session, key, kind):
    row = session.get(LibraryRecord, key)
    if row is None or row.kind != kind:
        raise StorageError("PREVIEW_EXPIRED" if kind == PREVIEW else "OPERATION_NOT_FOUND",
                           diagnostic=FailureEvidence("resolve_import_job", "lookup_missing"))
    return row


def entry(session, job_id, entry_id):
    row = record(session, entry_id, ENTRY)
    if row.data["job_id"] != job_id:
        raise StorageError("OPERATION_NOT_FOUND",
                           diagnostic=FailureEvidence("resolve_import_job", "state_conflict"))
    return row


def plan_or_job(session, preview_id):
    return session.get(LibraryRecord, preview_id)


def job_for_key(session, key):
    return session.scalar(select(LibraryRecord.id).where(
        LibraryRecord.kind == JOB, LibraryRecord.data["key"].as_string() == key))


def collection_name(session, collection_id):
    return session.scalar(select(SubframeCollection.name).where(SubframeCollection.id == collection_id))


def location_occupied(session, data):
    return session.scalar(select(AssetLocation.id).where(
        AssetLocation.workspace_id == data["workspace_id"], AssetLocation.relative_key == data["relative_key"],
    ).limit(1)) is not None


def recovery_work(session):
    writing_entries = select(LibraryRecord.id, LibraryRecord.data).where(
        LibraryRecord.kind == ENTRY, LibraryRecord.data["writing"].as_boolean().is_(True),
    )
    writing_jobs = writing_entries.with_only_columns(LibraryRecord.data["job_id"].as_string())
    cancelled = set(session.scalars(select(LibraryRecord.id).where(
        LibraryRecord.kind == JOB,
        LibraryRecord.data["cancel_requested"].as_boolean().is_(True),
        or_(LibraryRecord.data["phase"].as_string() == "importing", LibraryRecord.id.in_(writing_jobs)),
    )))
    return cancelled, session.execute(writing_entries).all()


def _entries(job_id):
    return select(LibraryRecord.id, LibraryRecord.data).where(
        LibraryRecord.kind == ENTRY, LibraryRecord.data["job_id"].as_string() == job_id,
    )


def receipt_entries(session, job_id):
    keys = ("name", "size_bytes", "last_modified_ms", "workspace_id", "lane", "index", "status", "error")
    return [{"id": entry_id, **{key: data[key] for key in keys if key in data}}
            for entry_id, data in session.execute(_entries(job_id))]


def unfinished_writes(session, job_id):
    return [(entry_id, data) for entry_id, data in session.execute(_entries(job_id))
            if data.get("writing") and data["status"] != "copied"]
