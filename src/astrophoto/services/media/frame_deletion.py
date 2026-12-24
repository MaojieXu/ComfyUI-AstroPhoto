"""Frame_deletion for managed media."""

from __future__ import annotations

import hashlib

from pydantic import MISSING
from sqlalchemy import func, select

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.connection.transactions import DatabaseChangeScope
from ...database.models.assets import ManagedFileRecord
from ...database.models.media_operations import MediaOperationRecord
from ...database.repositories.assets import get_asset_file, get_asset_record, mark_source_deleted
from ...database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    create_media_operation,
    find_media_operation,
    get_media_operation,
    list_media_operation_items,
    update_media_operation,
    update_media_operation_item,
)
from ...domain.operations import OperationCallerScope
from ...schemas.assets import DeleteInput, FrameDeleteReceipt, FrameDeletionImpact
from ...storage.media import MediaFileIdentity, StagedFileDeletionRecord
from ...storage.media import deletions as media_deletions
from .manifest import _asset_deletion_scope, _asset_deletion_state
from .operations import (
    _finish_management_operation,
    _mark_cleanup_pending,
    _queue_blocked,
    _queue_management_blocked,
    _request_digest,
    _update_item,
    _update_state,
)
from .runner import OperationControl, OperationQueueFull, OperationRunnerStopped
from .runtime import MediaRuntime


def frame_deletion_impact(
    runtime: MediaRuntime, asset_id: int, file_id: int, *, caller_scope: OperationCallerScope = "workbench"
) -> FrameDeletionImpact:
    with runtime.database.open_read_session() as session:
        asset = get_asset_record(session, asset_id)
        if asset is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if asset.asset_media_type != "sequence":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "sequence_required"})
        state = _asset_deletion_state(runtime, session, asset)
        target = next((item for item in state.files if item.file_id == file_id), None)
        if target is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    missing = file_id in state.missing_file_ids
    requires_asset_delete = state.file_count <= 1
    allowed = not state.blockers and not requires_asset_delete
    confirmation = (
        runtime.assets.tokens.confirmation(
            "asset_frame_delete",
            (
                caller_scope,
                *_asset_deletion_scope(state),
                file_id,
                target.expected.encode_file_identity() if target.expected else None,
                missing,
            ),
        )
        if allowed
        else MISSING
    )
    return FrameDeletionImpact(
        asset_id=state.asset_id,
        file_id=file_id,
        row_version=state.row_version,
        remaining_count=max(0, state.file_count - 1),
        requires_asset_delete=requires_asset_delete,
        missing=missing,
        allowed=allowed,
        blockers=list(state.blockers),
        confirmation=confirmation,
    )


def delete_frame(
    runtime: MediaRuntime,
    asset_id: int,
    file_id: int,
    data: DeleteInput,
    *,
    caller_scope: OperationCallerScope = "workbench",
) -> FrameDeleteReceipt:
    digest = _request_digest(
        {
            "asset_id": asset_id,
            "file_id": file_id,
            "expected_version": data.expected_version,
            "confirmation": hashlib.sha256(data.confirmation.encode("utf-8")).hexdigest(),
        }
    )
    with runtime.database.open_read_session() as session:
        existing = find_media_operation(session, "delete_frame", caller_scope, data.idempotency_key)
        if existing is not None:
            if existing.media_operation_request_digest != digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            if not _queue_blocked(existing):
                return _frame_delete_receipt(existing)

    should_schedule = False
    with runtime.database.open_write_transaction() as tx:
        existing = find_media_operation(tx.database_write_session, "delete_frame", caller_scope, data.idempotency_key)
        if existing is not None:
            if existing.media_operation_request_digest != digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            operation_id = existing.media_operation_id
            if _queue_blocked(existing):
                update_media_operation(tx.database_write_session, operation_id, {"status": "queued", "phase": "queued", "error": None})
                should_schedule = True
        else:
            asset = get_asset_record(tx.database_write_session, asset_id)
            if asset is None or asset.asset_media_type != "sequence":
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if asset.asset_row_version != data.expected_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            state = _asset_deletion_state(runtime, tx.database_write_session, asset)
            target = next((item for item in state.files if item.file_id == file_id), None)
            if target is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if len(state.files) <= 1:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "last_frame_requires_asset_delete"})
            if state.blockers:
                raise AstroPhotoError(
                    ApplicationErrorCode.REVISION_CONFLICT,
                    details={"reason": "frame_delete_blocked", "blockers": list(state.blockers)},
                )
            missing = file_id in state.missing_file_ids
            confirmation_scope = (
                caller_scope,
                *_asset_deletion_scope(state),
                file_id,
                target.expected.encode_file_identity() if target.expected else None,
                missing,
            )
            runtime.assets.tokens.verify_confirmation("asset_frame_delete", confirmation_scope, data.confirmation)
            operation = create_media_operation(
                tx.database_write_session,
                MediaOperationInput(
                    media_operation_kind="delete_frame",
                    media_operation_caller_scope=caller_scope,
                    media_operation_idempotency_key=data.idempotency_key,
                    media_operation_request_digest=digest,
                    target_asset_id=asset_id,
                    total_item_count=1,
                    media_operation_receipt={
                        "asset_id": asset_id,
                        "file_id": file_id,
                        "row_version": state.row_version,
                        "file_count": state.file_count,
                        "excluded_count": sum(1 for item in state.files if item.excluded),
                        "cleanup_pending": False,
                        "deleted": False,
                    },
                ),
                [
                    MediaOperationItemInput(
                        operation_item_index=0,
                        operation_unit_index=0,
                        asset_record_id=asset_id,
                        file_record_id=file_id,
                        operation_stage_name="missing" if missing else "queued",
                        operation_intent_record={
                            "asset_name": state.name,
                            "media_type": state.media_type,
                            "relative_key": runtime.files.build_asset_relative_key(state.media_type, state.name, target.stored_filename),
                            "stored_filename": target.stored_filename,
                            "file_identity": target.expected.encode_file_identity() if target.expected else None,
                            "missing": missing,
                            "position": target.position,
                            "excluded": target.excluded,
                            "expected_version": state.row_version,
                        },
                    )
                ],
            )
            operation_id = operation.media_operation_id
            tx.write_receipt_reference = {"operation_id": operation_id, "resource_id": asset_id, "file_id": file_id}
            should_schedule = True
    if should_schedule:
        try:
            runtime.runner.submit(
                operation_id,
                lambda control: _run_frame_delete(runtime, operation_id, asset_id, file_id, data.expected_version, caller_scope, control),
            )
        except (OperationQueueFull, OperationRunnerStopped):
            _queue_management_blocked(runtime, operation_id, "operation_queue_unavailable")
    with runtime.database.open_read_session() as session:
        operation = get_media_operation(session, operation_id)
        if operation is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _frame_delete_receipt(operation)


def _frame_delete_receipt(operation: MediaOperationRecord) -> FrameDeleteReceipt:
    result = operation.media_operation_receipt or {}
    released = result.get("released_bytes")
    return FrameDeleteReceipt(
        operation_id=operation.media_operation_id,
        asset_id=int(result.get("asset_id", operation.target_asset_id or 0)),
        file_id=int(result.get("file_id", 0)),
        row_version=int(result.get("row_version", 1)),
        file_count=int(result.get("file_count", 0)),
        excluded_count=int(result.get("excluded_count", 0)),
        cleanup_pending=operation.is_cleanup_pending or bool(result.get("cleanup_pending", False)),
        released_bytes=int(released) if isinstance(released, int) and not isinstance(released, bool) else MISSING,
    )


def _run_frame_delete(
    runtime: MediaRuntime,
    operation_id: int,
    asset_id: int,
    file_id: int,
    expected_version: int,
    caller_scope: OperationCallerScope,
    _control: OperationControl,
) -> None:
    staged: StagedFileDeletionRecord | None = None
    stage_key: str | None = None
    expected_identity: MediaFileIdentity | None = None
    relative_key: str | None = None
    originally_missing = False
    originally_missing_ids: tuple[int, ...] = ()
    database_committed = False
    try:
        with runtime.runner.acquire_storage() as binding:
            if binding.library_instance_identifier != runtime.database.library_instance_id:
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_NOT_OPEN)
            with runtime.database.open_read_session() as session:
                operation = get_media_operation(session, operation_id)
                asset = get_asset_record(session, asset_id)
                if operation is None or operation.media_operation_caller_scope != caller_scope or asset is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                if asset.asset_media_type != "sequence" or asset.asset_row_version != expected_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                state = _asset_deletion_state(runtime, session, asset, exclude_operation_id=operation_id)
                target = next((item for item in state.files if item.file_id == file_id), None)
                if target is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                if len(state.files) <= 1 or state.blockers:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "frame_delete_snapshot_changed"})
                originally_missing = file_id in state.missing_file_ids
                expected_identity = target.expected
                relative_key = runtime.files.build_asset_relative_key(
                    asset.asset_media_type, asset.media_asset_name, target.stored_filename
                )
                item_page = list_media_operation_items(session, operation_id, maximum_item_count=2)
                operation_item = item_page.page_item_records[0] if item_page.page_item_records else None
                if operation_item is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                if bool((operation_item.media_operation_item_intent or {}).get("missing")) != originally_missing:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "frame_presence_changed"})
                originally_missing_ids = state.missing_file_ids
                stage_key = (
                    str(operation_item.media_operation_item_intent["stage_key"])
                    if operation_item.media_operation_item_intent and operation_item.media_operation_item_intent.get("stage_key")
                    else None
                )
            if not originally_missing:
                if expected_identity is None or relative_key is None:
                    raise AstroPhotoError(
                        ApplicationErrorCode.INVALID_REQUEST,
                        details={"reason": "registered_file_identity_invalid"},
                    )
                stage_key = stage_key or runtime.files.allocate_operation_stage_key(operation_id, 0)
                _update_item(runtime, operation_id, 0, stage="staging", intent={"stage_key": stage_key})
                try:
                    staged = media_deletions.stage_file_deletion(
                        runtime.files, relative_key, operation_id, expected_identity, requested_stage_key=stage_key
                    )
                except Exception:
                    try:
                        moved = media_deletions.has_staged_file(runtime.files, stage_key)
                    except (ValueError, OSError, AstroPhotoError):
                        moved = True
                    if moved:
                        _mark_cleanup_pending(runtime, operation_id)
                    raise
                _update_item(runtime, operation_id, 0, stage="staged")
            with runtime.database.open_write_transaction() as tx:
                operation = get_media_operation(tx.database_write_session, operation_id)
                asset = get_asset_record(tx.database_write_session, asset_id)
                row = get_asset_file(tx.database_write_session, asset_id, file_id)
                if operation is None or asset is None or row is None or asset.asset_row_version != expected_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                if asset.asset_media_type != "sequence" or row.managed_file_registered_fingerprint != (
                    expected_identity.encode_file_identity() if expected_identity else row.managed_file_registered_fingerprint
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                current_state = _asset_deletion_state(runtime, tx.database_write_session, asset, exclude_operation_id=operation_id)
                expected_missing_after = set(originally_missing_ids)
                if not originally_missing:
                    expected_missing_after.add(file_id)
                if (
                    current_state.blockers
                    or set(current_state.missing_file_ids) != expected_missing_after
                    or current_state.file_count != len(state.files)
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "frame_directory_changed"})
                mark_source_deleted(tx.database_write_session, asset_id, file_id)
                tx.database_write_session.delete(row)
                tx.database_write_session.flush()

                asset.asset_row_version += 1
                file_count = (
                    tx.database_write_session.scalar(
                        select(func.count()).select_from(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == asset_id)
                    )
                    or 0
                )
                excluded_count = (
                    tx.database_write_session.scalar(
                        select(func.count())
                        .select_from(ManagedFileRecord)
                        .where(ManagedFileRecord.media_asset_id == asset_id, ManagedFileRecord.is_file_excluded.is_(True))
                    )
                    or 0
                )
                operation = get_media_operation(tx.database_write_session, operation_id)
                if operation is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                receipt = {
                    "asset_id": asset_id,
                    "file_id": file_id,
                    "row_version": asset.asset_row_version,
                    "file_count": file_count,
                    "excluded_count": excluded_count,
                    "cleanup_pending": False,
                    "deleted": True,
                    "released_bytes": 0,
                }
                update_media_operation_item(
                    tx.database_write_session,
                    operation_id,
                    0,
                    {"stage": "committed", "result": receipt},
                )
                update_media_operation(
                    tx.database_write_session,
                    operation_id,
                    {"status": "running", "phase": "cleaning", "processed": 1, "receipt": receipt},
                )
                tx.write_receipt_reference = {"operation_id": operation_id, "resource_id": asset_id, "file_id": file_id}
                tx.register_change_scope(DatabaseChangeScope.LIBRARY)
            database_committed = True
            released_bytes = 0
            cleanup_pending = False
            if staged is not None:
                try:
                    released_bytes = media_deletions.remove_staged_file(
                        runtime.files, staged.deletion_stage_key, staged.original_relative_key, staged.expected_file_identity
                    )
                except Exception:
                    cleanup_pending = True
            _finish_management_operation(
                runtime,
                operation_id,
                status="completed",
                result={**receipt, "cleanup_pending": cleanup_pending, "released_bytes": released_bytes},
                cleanup_pending=cleanup_pending,
            )
    except AstroPhotoError as exc:
        if staged is not None and not database_committed and exc.code != ApplicationErrorCode.WRITE_UNCONFIRMED:
            try:
                media_deletions.restore_staged_file(
                    runtime.files, staged.deletion_stage_key, staged.original_relative_key, staged.expected_file_identity
                )
            except Exception:
                _mark_cleanup_pending(runtime, operation_id)
        if exc.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
        elif database_committed:
            _mark_cleanup_pending(runtime, operation_id)
        else:
            _finish_management_operation(
                runtime,
                operation_id,
                status="failed",
                result=None,
                error={
                    "code": exc.code.value,
                    "stage": "delete_frame",
                    "reason_code": str((exc.details or {}).get("reason", "delete_frame_failed")),
                    "request_id": None,
                },
            )
    except Exception as exc:
        if staged is not None and not database_committed:
            try:
                media_deletions.restore_staged_file(
                    runtime.files, staged.deletion_stage_key, staged.original_relative_key, staged.expected_file_identity
                )
            except Exception:
                _mark_cleanup_pending(runtime, operation_id)
        if database_committed:
            _mark_cleanup_pending(runtime, operation_id)
        else:
            _finish_management_operation(
                runtime,
                operation_id,
                status="failed",
                result=None,
                error={
                    "code": "delete_frame_failed",
                    "stage": "delete_frame",
                    "reason_code": type(exc).__name__,
                    "request_id": None,
                },
            )
