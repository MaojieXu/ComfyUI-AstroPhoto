"""Imports uploads for managed media."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from ....core.error_catalog import ErrorCode
from ....core.errors import AstroPhotoError
from ....database.models.media_operations import AssetOperation, AssetOperationItem
from ....database.repositories.assets import get_operation, list_operation_items
from ....domain.operations import OperationCallerScope
from ....schemas.media import UploadReceipt, UploadSource
from ....storage.media import reading as media_reading
from ....storage.media import uploads as media_uploads
from ..operations import _utc
from ..runtime import MediaRuntime


def begin_upload(runtime: MediaRuntime, upload_id: str, *, caller_scope: OperationCallerScope = "workbench"):
    return media_uploads.begin_upload(runtime.files, upload_id, max_bytes=runtime.settings.max_upload_bytes)


def finish_upload(runtime: MediaRuntime, writer, *, caller_scope: OperationCallerScope = "workbench") -> UploadReceipt:
    uploaded = writer.finish()
    now = datetime.now(UTC)
    expires = now + timedelta(seconds=runtime.settings.preview_ttl_seconds)
    with runtime._plans_lock:
        runtime._uploads[uploaded.upload_id] = (expires, caller_scope, uploaded.size_bytes)
    return UploadReceipt(upload_id=uploaded.upload_id, size_bytes=uploaded.size_bytes, expires_at_utc=_utc(expires))


def release_upload(runtime: MediaRuntime, upload_id: str, *, caller_scope: OperationCallerScope = "workbench") -> None:
    with runtime._plans_lock:
        upload = runtime._uploads.get(upload_id)
        if upload is not None and upload[1] != caller_scope:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if upload_id in _protected_uploads(runtime):
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "upload_in_use_by_plan"})
        media_uploads.release_upload(runtime.files, upload_id)
        runtime._uploads.pop(upload_id, None)


def _validate_upload_sources(runtime: MediaRuntime, source: UploadSource, caller_scope: OperationCallerScope) -> None:
    now = datetime.now(UTC)
    _cleanup_expired_uploads(runtime, now)
    with runtime._plans_lock:
        for item in source.items:
            record = runtime._uploads.get(item.upload_id)
            if record is None or record[1] != caller_scope or record[0] <= now:
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND, details={"reason": "upload_expired_or_unavailable"})
            try:
                media_reading.source_fingerprint(media_uploads.upload_path(runtime.files, item.upload_id))
            except (OSError, ValueError):
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND, details={"reason": "upload_expired_or_unavailable"}) from None


def _protected_uploads(runtime: MediaRuntime) -> set[str]:
    protected = {
        entry.upload_id
        for plan in runtime._plans.values()
        if plan.consumed_operation_id is None
        for entry in plan.entries
        if entry.upload_id
    }
    with runtime.database.read() as session:
        rows = session.execute(
            select(AssetOperationItem.intent, AssetOperationItem.error, AssetOperation.status, AssetOperation.error)
            .join(AssetOperation, AssetOperation.id == AssetOperationItem.operation_id)
            .where(AssetOperation.kind == "import", AssetOperation.status != "completed")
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


def _release_unused_uploads(runtime: MediaRuntime, upload_ids: set[str]) -> None:
    if not upload_ids:
        return
    with runtime._plans_lock:
        for uid in upload_ids - _protected_uploads(runtime):
            if uid in runtime._uploads:
                try:
                    media_uploads.release_upload(runtime.files, uid)
                except (AstroPhotoError, OSError, ValueError):
                    continue
                runtime._uploads.pop(uid, None)


def _cleanup_expired_uploads(runtime: MediaRuntime, now: datetime) -> None:
    with runtime._plans_lock:
        _expire_plans(runtime, now)
        expired = [upload_id for upload_id, (expires, _scope, _size) in runtime._uploads.items() if expires <= now]
        owners = {upload_id: runtime._uploads[upload_id][1] for upload_id in expired}
    for upload_id, caller_scope in owners.items():
        try:
            release_upload(runtime, upload_id, caller_scope=caller_scope)
        except AstroPhotoError:
            continue


def _expire_plans(runtime: MediaRuntime, now: datetime) -> None:
    ttl = timedelta(seconds=runtime.settings.preview_ttl_seconds)
    expired = [key for key, plan in runtime._plans.items() if now - plan.created_at > ttl]
    for key in expired:
        runtime._plans.pop(key, None)


def _release_operation_uploads(runtime: MediaRuntime, operation_id: int) -> None:
    with runtime.database.read() as session:
        operation = get_operation(session, operation_id)
        if operation is None or operation.status != "completed":
            return
        items = list_operation_items(session, operation_id, limit=runtime.settings.max_plan_items)
        upload_ids = {
            Path(str(item.intent["upload_key"])).stem
            for item in items.items
            if item.intent and isinstance(item.intent.get("upload_key"), str)
        }
    with runtime._plans_lock:
        for key, plan in list(runtime._plans.items()):
            if plan.consumed_operation_id == operation_id:
                del runtime._plans[key]
    _release_unused_uploads(runtime, upload_ids)
