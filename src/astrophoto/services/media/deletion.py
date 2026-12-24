"""Deletion for managed media."""

from __future__ import annotations

import hashlib

from pydantic import MISSING
from sqlalchemy import select

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.connection.transactions import DatabaseChangeScope
from ...database.models.assets import ManagedFileRecord
from ...database.models.media_operations import MediaOperationRecord
from ...database.repositories.assets import get_asset_record, mark_source_deleted
from ...database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    create_media_operation,
    find_media_operation,
    get_media_operation,
    update_media_operation,
    update_media_operation_item,
)
from ...domain.assets import AssetMediaType
from ...domain.operations import OperationCallerScope
from ...schemas.assets import AssetDeletionImpact, DeleteInput, DeleteReceipt
from ...storage.media import MediaFileIdentity, StagedAssetRemovalRecord
from ...storage.media import deletions as media_deletions
from .manifest import _asset_deletion_scope, _asset_deletion_state
from .operations import (
    _all_items,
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


def deletion_impact(runtime: MediaRuntime, asset_id: int, *, caller_scope: OperationCallerScope = "workbench") -> AssetDeletionImpact:
    with runtime.database.open_read_session() as session:
        asset = get_asset_record(session, asset_id)
        if asset is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        state = _asset_deletion_state(runtime, session, asset)
    allowed = not state.blockers
    confirmation = runtime.assets.tokens.confirmation("asset_delete", (caller_scope, *_asset_deletion_scope(state))) if allowed else MISSING
    return AssetDeletionImpact(
        asset_id=state.asset_id,
        row_version=state.row_version,
        allowed=allowed,
        managed_file_count=state.file_count,
        estimated_bytes=state.estimated_bytes,
        blockers=list(state.blockers),
        affected_results=list(state.affected_results),
        references=list(state.references),
        missing_file_ids=list(state.missing_file_ids),
        confirmation=confirmation,
    )


def delete(
    runtime: MediaRuntime,
    asset_id: int,
    data: DeleteInput,
    *,
    caller_scope: OperationCallerScope = "workbench",
) -> DeleteReceipt:
    digest = _request_digest(
        {
            "asset_id": asset_id,
            "expected_version": data.expected_version,
            "confirmation": hashlib.sha256(data.confirmation.encode("utf-8")).hexdigest(),
        }
    )
    with runtime.database.open_read_session() as session:
        existing = find_media_operation(session, "delete", caller_scope, data.idempotency_key)
        if existing is not None:
            if existing.media_operation_request_digest != digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            if not _queue_blocked(existing):
                return _delete_receipt(existing)

    should_schedule = False
    with runtime.database.open_write_transaction() as tx:
        existing = find_media_operation(tx.database_write_session, "delete", caller_scope, data.idempotency_key)
        if existing is not None:
            if existing.media_operation_request_digest != digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            operation_id = existing.media_operation_id
            if _queue_blocked(existing):
                update_media_operation(tx.database_write_session, operation_id, {"status": "queued", "phase": "queued", "error": None})
                should_schedule = True
        else:
            asset = get_asset_record(tx.database_write_session, asset_id)
            if asset is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if asset.asset_row_version != data.expected_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            state = _asset_deletion_state(runtime, tx.database_write_session, asset)
            if state.blockers:
                raise AstroPhotoError(
                    ApplicationErrorCode.REVISION_CONFLICT,
                    details={"reason": "asset_delete_blocked", "blockers": list(state.blockers)},
                )
            scope = (caller_scope, *_asset_deletion_scope(state))
            runtime.assets.tokens.verify_confirmation("asset_delete", scope, data.confirmation)
            directory_key = (
                runtime.files.resolve_asset_directory(asset.asset_media_type, asset.media_asset_name)
                .relative_to(runtime.files.library_storage_root)
                .as_posix()
            )
            actual = dict(state.actual_entries)
            items = [
                MediaOperationItemInput(
                    operation_item_index=index,
                    operation_unit_index=0,
                    asset_record_id=asset.media_asset_id,
                    file_record_id=item.file_id,
                    operation_stage_name="queued" if item.stored_filename in actual else "missing",
                    operation_intent_record={
                        "asset_name": asset.media_asset_name,
                        "media_type": asset.asset_media_type,
                        "directory_key": directory_key,
                        "stored_filename": item.stored_filename,
                        "file_identity": item.expected.encode_file_identity() if item.expected else None,
                        "missing": item.file_id in state.missing_file_ids,
                    },
                )
                for index, item in enumerate(state.files)
            ]
            if not items:
                items = [
                    MediaOperationItemInput(
                        operation_item_index=0,
                        operation_unit_index=0,
                        operation_stage_name="queued",
                        operation_intent_record={
                            "asset_name": asset.media_asset_name,
                            "media_type": asset.asset_media_type,
                            "directory_key": directory_key,
                            "asset_only": True,
                        },
                    )
                ]
            operation = create_media_operation(
                tx.database_write_session,
                MediaOperationInput(
                    media_operation_kind="delete",
                    media_operation_caller_scope=caller_scope,
                    media_operation_idempotency_key=data.idempotency_key,
                    media_operation_request_digest=digest,
                    target_asset_id=asset.media_asset_id,
                    total_item_count=state.file_count,
                    media_operation_receipt={
                        "id": asset.media_asset_id,
                        "deleted": False,
                        "managed_file_count": state.file_count,
                        "cleanup_pending": False,
                        "affected_result_ids": list(state.affected_results),
                        "confirmed_scope": _request_digest({"scope": scope}),
                    },
                ),
                items,
            )
            operation_id = operation.media_operation_id
            should_schedule = True
            tx.write_receipt_reference = {"resource_id": asset.media_asset_id, "operation_id": operation.media_operation_id}
    if should_schedule:
        try:
            runtime.runner.submit(
                operation_id,
                lambda control: _run_asset_delete(runtime, operation_id, asset_id, data.expected_version, caller_scope, control),
            )
        except (OperationQueueFull, OperationRunnerStopped):
            _queue_management_blocked(runtime, operation_id, "operation_queue_unavailable")
    with runtime.database.open_read_session() as session:
        operation = get_media_operation(session, operation_id)
        if operation is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _delete_receipt(operation)


def _delete_receipt(operation: MediaOperationRecord) -> DeleteReceipt:
    result = operation.media_operation_receipt or {}
    released = result.get("released_bytes")
    return DeleteReceipt(
        operation_id=operation.media_operation_id,
        id=operation.target_asset_id or int(result.get("id", 0)),
        deleted=bool(result.get("deleted", False)),
        managed_file_count=int(result.get("managed_file_count", 0)),
        cleanup_pending=operation.is_cleanup_pending or bool(result.get("cleanup_pending", False)),
        released_bytes=int(released) if isinstance(released, int) and not isinstance(released, bool) else MISSING,
    )


def _run_asset_delete(
    runtime: MediaRuntime,
    operation_id: int,
    asset_id: int,
    expected_version: int,
    caller_scope: OperationCallerScope,
    _control: OperationControl,
) -> None:
    staged: StagedAssetRemovalRecord | None = None
    stage_key: str | None = None
    asset_name: str | None = None
    media_type: AssetMediaType | None = None
    expected_entries: dict[str, MediaFileIdentity] = {}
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
                if asset.asset_row_version != expected_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                state = _asset_deletion_state(runtime, session, asset, exclude_operation_id=operation_id)
                if state.blockers:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT,
                        details={"reason": "asset_delete_blocked", "blockers": list(state.blockers)},
                    )
                asset_name, media_type = asset.media_asset_name, asset.asset_media_type
                confirmed = (operation.media_operation_receipt or {}).get("confirmed_scope")
                if confirmed != _request_digest({"scope": (caller_scope, *_asset_deletion_scope(state))}):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "delete_plan_changed"})
                expected_entries = dict(state.actual_entries)
                operation_items = list(_all_items(runtime, session, operation_id))
                item_indices = {
                    item.managed_file_id: item.operation_item_index for item in operation_items if item.managed_file_id is not None
                }
                first_item_index = operation_items[0].operation_item_index if operation_items else 0
                stage_key = next(
                    (
                        str(item.media_operation_item_intent["stage_key"])
                        for item in operation_items
                        if item.media_operation_item_intent and item.media_operation_item_intent.get("stage_key")
                    ),
                    None,
                )
            if media_type is None or asset_name is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if state.directory_present:
                stage_key = stage_key or runtime.files.allocate_removal_stage_key(operation_id)
                _update_item(
                    runtime,
                    operation_id,
                    first_item_index,
                    stage="staging",
                    intent={"stage_key": stage_key},
                )
                staged = media_deletions.stage_asset_removal(
                    runtime.files,
                    media_type,
                    asset_name,
                    operation_id,
                    expected_entries,
                    requested_stage_key=stage_key,
                )
                _update_item(runtime, operation_id, first_item_index, stage="staged")

            with runtime.database.open_write_transaction() as tx:
                operation = get_media_operation(tx.database_write_session, operation_id)
                asset = get_asset_record(tx.database_write_session, asset_id)
                if operation is None or asset is None or operation.media_operation_caller_scope != caller_scope:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                if (
                    asset.asset_row_version != expected_version
                    or asset.media_asset_name != asset_name
                    or asset.asset_media_type != media_type
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                state_after_move = _asset_deletion_state(runtime, tx.database_write_session, asset, exclude_operation_id=operation_id)
                if state_after_move.blockers:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT,
                        details={"reason": "asset_delete_blocked", "blockers": list(state_after_move.blockers)},
                    )
                planned_results = tuple(int(value) for value in (operation.media_operation_receipt or {}).get("affected_result_ids", []))
                if state_after_move.affected_results != planned_results or state_after_move.references != state.references:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "asset_references_changed"})
                current_rows = list(
                    tx.database_write_session.scalars(
                        select(ManagedFileRecord)
                        .where(ManagedFileRecord.media_asset_id == asset_id)
                        .order_by(ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id)
                    )
                )
                current_recorded = {
                    row.managed_file_stored_filename: MediaFileIdentity.decode_file_identity(row.managed_file_registered_fingerprint)
                    for row in current_rows
                }
                if current_recorded != {item.stored_filename: item.expected for item in state.files if item.expected is not None}:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_file_records_changed"})
                mark_source_deleted(tx.database_write_session, asset_id)
                for row in current_rows:
                    item_index = item_indices.get(row.managed_file_id)
                    if item_index is None:
                        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "delete_plan_changed"})
                    update_media_operation_item(tx.database_write_session, operation_id, item_index, {"stage": "committed"})
                tx.database_write_session.delete(asset)
                receipt = dict(operation.media_operation_receipt or {})
                receipt.update({"id": asset_id, "deleted": True, "managed_file_count": len(current_rows), "cleanup_pending": False})
                update_media_operation(
                    tx.database_write_session,
                    operation_id,
                    {"status": "running", "phase": "cleaning", "processed": len(current_rows), "receipt": receipt},
                )
                tx.write_receipt_reference = {"resource_id": asset_id, "operation_id": operation_id}
                tx.register_change_scope(DatabaseChangeScope.LIBRARY)
            database_committed = True

            released_bytes = 0
            cleanup_pending = False
            if staged is not None:
                try:
                    released_bytes = media_deletions.remove_staged_asset(runtime.files, staged)
                except Exception:
                    cleanup_pending = True
            _finish_management_operation(
                runtime,
                operation_id,
                status="completed",
                result={
                    "id": asset_id,
                    "deleted": True,
                    "managed_file_count": len(current_rows),
                    "cleanup_pending": cleanup_pending,
                    "released_bytes": released_bytes,
                },
                cleanup_pending=cleanup_pending,
            )
    except AstroPhotoError as exc:
        if staged is not None and not database_committed and exc.code != ApplicationErrorCode.WRITE_UNCONFIRMED:
            try:
                media_deletions.restore_asset_removal(runtime.files, staged)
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
                    "stage": "delete",
                    "reason_code": str((exc.details or {}).get("reason", "delete_failed")),
                    "request_id": None,
                },
            )
    except Exception as exc:
        if staged is not None and not database_committed:
            try:
                media_deletions.restore_asset_removal(runtime.files, staged)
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
                error={"code": "delete_failed", "stage": "delete", "reason_code": type(exc).__name__, "request_id": None},
            )
