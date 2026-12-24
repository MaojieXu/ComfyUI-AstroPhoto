"""Imports uploads for managed media."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.models.media_operations import MediaOperationItemRecord, MediaOperationRecord
from ....domain.operations import OperationCallerScope
from ....schemas.media import UploadReceipt, UploadSource
from ....storage.media import uploads as media_uploads
from ..operations import _file_identity, _utc
from ..runtime import MediaRuntime
from .models import _Source


def begin_upload(runtime: MediaRuntime, upload_id: str, *, caller_scope: OperationCallerScope = "workbench"):
    return media_uploads.create_upload_writer(runtime.files, upload_id, maximum_upload_bytes=runtime.settings.max_upload_bytes)


def finish_upload(runtime: MediaRuntime, writer, *, caller_scope: OperationCallerScope = "workbench") -> UploadReceipt:
    # Demo uploads are process-local. Only the published matrix must survive a restart.
    uploaded = writer.finish_upload_file(is_durable_write=not runtime.image_demo)
    now = datetime.now(UTC)
    expires = now + timedelta(seconds=runtime.settings.preview_ttl_seconds)
    with runtime._plans_lock:
        runtime._uploads[uploaded.browser_upload_id] = (expires, caller_scope, _file_identity(uploaded.uploaded_file_fingerprint))
    return UploadReceipt(upload_id=uploaded.browser_upload_id, size_bytes=uploaded.uploaded_size_bytes, expires_at_utc=_utc(expires))


def _upload_sources(runtime: MediaRuntime, source: UploadSource, caller_scope: OperationCallerScope) -> list[_Source]:
    now = datetime.now(UTC)
    _cleanup_expired_uploads(runtime, now)
    sources = []
    with runtime._plans_lock:
        for item in source.items:
            record = runtime._uploads.get(item.upload_id)
            if record is None or record[1] != caller_scope or record[0] <= now:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND, details={"reason": "upload_expired_or_unavailable"})
            path = media_uploads.resolve_upload_path(runtime.files, item.upload_id)
            sources.append(_Source(path, item.name, item.upload_id, fingerprint=record[2], path_admitted=True))
    return sources


def _protected_uploads(runtime: MediaRuntime) -> set[str]:
    protected = {
        entry.upload_id
        for plan in runtime._plans.values()
        if plan.consumed_operation_id is None
        for entry in plan.entries
        if entry.upload_id
    }
    with runtime.database.open_read_session() as session:
        rows = session.execute(
            select(
                MediaOperationItemRecord.media_operation_item_intent,
                MediaOperationItemRecord.media_operation_item_error,
                MediaOperationRecord.media_operation_status,
                MediaOperationRecord.media_operation_error,
            )
            .join(MediaOperationRecord, MediaOperationRecord.media_operation_id == MediaOperationItemRecord.media_operation_id)
            .where(MediaOperationRecord.media_operation_kind == "import", MediaOperationRecord.media_operation_status != "completed")
        )
        for intent, failure, status, error in rows:
            key = (intent or {}).get("upload_key")
            if key and (
                status in ("queued", "running", "unconfirmed")
                or (failure or {}).get("retryable")
                or (error or {}).get("reason_code") == "operation_queue_unavailable"
            ):
                protected.add(Path(key).stem)
    return protected


def release_uploads(runtime: MediaRuntime, upload_ids: set[str], *, caller_scope: OperationCallerScope | None = None) -> None:
    """Release only unclaimed handles. Internal expiry and post-commit cleanup are best effort."""
    if not upload_ids:
        return
    with runtime._plans_lock:
        owned = upload_ids.intersection(runtime._uploads)
        if caller_scope is not None and any(runtime._uploads[uid][1] != caller_scope for uid in owned):
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if not owned:
            return
        for uid in owned - _protected_uploads(runtime):
            try:
                media_uploads.release_uploaded_file(runtime.files, uid, runtime._uploads[uid][2])
            except (AstroPhotoError, OSError, ValueError):
                if caller_scope is not None:
                    raise
                continue
            runtime._uploads.pop(uid, None)


def _cleanup_expired_uploads(runtime: MediaRuntime, now: datetime) -> None:
    with runtime._plans_lock:
        _expire_plans(runtime, now)
        expired = {uid for uid, (expires, _, _) in runtime._uploads.items() if expires <= now}
        release_uploads(runtime, expired)


def _expire_plans(runtime: MediaRuntime, now: datetime) -> None:
    ttl = timedelta(seconds=runtime.settings.preview_ttl_seconds)
    expired = [key for key, plan in runtime._plans.items() if now - plan.created_at > ttl]
    for key in expired:
        runtime._plans.pop(key, None)


def _release_operation_uploads(runtime: MediaRuntime, operation_id: int, upload_ids: set[str]) -> None:
    with runtime._plans_lock:
        for key, plan in list(runtime._plans.items()):
            if plan.consumed_operation_id == operation_id:
                del runtime._plans[key]
    release_uploads(runtime, upload_ids)
