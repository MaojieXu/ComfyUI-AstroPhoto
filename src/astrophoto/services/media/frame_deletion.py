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
from ...schemas.assets import AssetDeletionInput, FrameDeletionImpactRecord, FrameDeletionReceiptRecord
from ...storage.media import MediaFileIdentity, StagedFileDeletionRecord
from ...storage.media import deletions as media_deletion_storage
from .manifest import _AssetDeletionState, _AssetFileState, _build_asset_deletion_scope, _read_asset_deletion_state
from .operations import (
    _compute_request_digest,
    _finish_management_operation,
    _is_queue_unavailable,
    _mark_cleanup_pending,
    _mark_management_operation_blocked,
    _update_operation_item,
    _update_operation_state,
)
from .runner import MediaOperationControlState, MediaQueueFullError, MediaRunnerStoppedError
from .runtime import MediaLibraryService


def _build_frame_deletion_confirmation_scope(
    operation_caller_scope: OperationCallerScope,
    asset_deletion_state: _AssetDeletionState,
    managed_file_id: int,
    operation_target_value: _AssetFileState,
    is_frame_missing: bool,
) -> tuple[object, ...]:
    """Build the exact frame facts bound to a deletion confirmation token.

    Args:
        operation_caller_scope: Caller scope authorized to delete the frame.
        asset_deletion_state: Current asset manifest and reference snapshot.
        managed_file_id: Frame targeted by the deletion.
        operation_target_value: File state for the targeted frame.
        is_frame_missing: Whether the targeted frame is already absent.

    Returns:
        Stable tuple included in the signed confirmation.
    """
    return (
        operation_caller_scope,
        *_build_asset_deletion_scope(asset_deletion_state),
        managed_file_id,
        operation_target_value.media_file_identity.encode_file_identity() if operation_target_value.media_file_identity else None,
        is_frame_missing,
    )


def read_frame_deletion_impact(
    media_runtime_service: MediaLibraryService,
    media_asset_id: int,
    managed_file_id: int,
    *,
    operation_caller_scope: OperationCallerScope = "workbench",
) -> FrameDeletionImpactRecord:
    """Preview frame deletion blockers and issue confirmation for the current snapshot.

    Args:
        media_runtime_service: Runtime owning the managed media database and storage.
        media_asset_id: Sequence asset containing the frame.
        managed_file_id: Frame whose deletion facts are evaluated.
        operation_caller_scope: Caller scope bound to the confirmation.

    Returns:
        Frame deletion impact, blockers, and confirmation token.

    Raises:
        AstroPhotoError: If the asset or frame is missing or the asset is not a sequence.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        media_asset_record = get_asset_record(database_access_session, media_asset_id)
        if media_asset_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if media_asset_record.asset_media_type != "sequence":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "sequence_required"})
        asset_deletion_state = _read_asset_deletion_state(media_runtime_service, database_access_session, media_asset_record)
        operation_target_value = next(
            (
                asset_file_state
                for asset_file_state in asset_deletion_state.asset_file_states
                if asset_file_state.managed_file_id == managed_file_id
            ),
            None,
        )
        if operation_target_value is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    is_frame_missing = managed_file_id in asset_deletion_state.missing_file_ids
    should_require_asset_delete = asset_deletion_state.asset_file_count <= 1
    is_deletion_allowed = not asset_deletion_state.asset_manifest_blockers and not should_require_asset_delete
    operation_confirmation_token = (
        media_runtime_service.asset_record_service.asset_token_manager.create_confirmation_token(
            "asset_frame_delete",
            _build_frame_deletion_confirmation_scope(
                operation_caller_scope, asset_deletion_state, managed_file_id, operation_target_value, is_frame_missing
            ),
        )
        if is_deletion_allowed
        else MISSING
    )
    return FrameDeletionImpactRecord(
        asset_record_identifier=asset_deletion_state.media_asset_id,
        managed_file_identifier=managed_file_id,
        asset_row_version=asset_deletion_state.asset_row_version,
        remaining_file_count=max(0, asset_deletion_state.asset_file_count - 1),
        is_asset_deletion_required=should_require_asset_delete,
        is_file_missing=is_frame_missing,
        is_deletion_allowed=is_deletion_allowed,
        deletion_blocker_reasons=list(asset_deletion_state.asset_manifest_blockers),
        deletion_confirmation_token=operation_confirmation_token,
    )


def delete_managed_frame(
    media_runtime_service: MediaLibraryService,
    media_asset_id: int,
    managed_file_id: int,
    operation_request_payload: AssetDeletionInput,
    *,
    operation_caller_scope: OperationCallerScope = "workbench",
) -> FrameDeletionReceiptRecord:
    """Queue or replay one confirmed deletion of a sequence frame.

    Args:
        media_runtime_service: Runtime owning the operation database, runner, and storage.
        media_asset_id: Sequence asset containing the frame.
        managed_file_id: Frame to remove after rechecking the confirmed snapshot.
        operation_request_payload: Expected version, confirmation, and idempotency key.
        operation_caller_scope: Caller scope bound to the operation and confirmation.

    Returns:
        Accepted or replayed frame deletion receipt.

    Raises:
        AstroPhotoError: If the snapshot, confirmation, or last-frame requirement fails.
    """
    operation_request_digest = _compute_request_digest(
        {
            "asset_id": media_asset_id,
            "file_id": managed_file_id,
            "expected_version": operation_request_payload.expected_asset_version,
            "confirmation": hashlib.sha256(
                operation_request_payload.deletion_confirmation_token.encode("utf-8")
            ).hexdigest(),
        }
    )
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        existing_operation_record = find_media_operation(
            database_access_session,
            "delete_frame",
            operation_caller_scope,
            operation_request_payload.operation_idempotency_key,
        )
        if existing_operation_record is not None:
            if existing_operation_record.media_operation_request_digest != operation_request_digest:
                raise AstroPhotoError(
                    ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "idempotency_key_conflict"}
                )
            if not _is_queue_unavailable(existing_operation_record):
                return _build_frame_delete_receipt(existing_operation_record)

    should_schedule_operation = False
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        existing_operation_record = find_media_operation(
            database_write_transaction.database_write_session,
            "delete_frame",
            operation_caller_scope,
            operation_request_payload.operation_idempotency_key,
        )
        if existing_operation_record is not None:
            if existing_operation_record.media_operation_request_digest != operation_request_digest:
                raise AstroPhotoError(
                    ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "idempotency_key_conflict"}
                )
            media_operation_id = existing_operation_record.media_operation_id
            if _is_queue_unavailable(existing_operation_record):
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {"status": "queued", "phase": "queued", "error": None},
                )
                should_schedule_operation = True
        else:
            media_asset_record = get_asset_record(database_write_transaction.database_write_session, media_asset_id)
            if media_asset_record is None or media_asset_record.asset_media_type != "sequence":
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if media_asset_record.asset_row_version != operation_request_payload.expected_asset_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            asset_deletion_state = _read_asset_deletion_state(
                media_runtime_service, database_write_transaction.database_write_session, media_asset_record
            )
            operation_target_value = next(
                (
                    asset_file_state
                    for asset_file_state in asset_deletion_state.asset_file_states
                    if asset_file_state.managed_file_id == managed_file_id
                ),
                None,
            )
            if operation_target_value is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if len(asset_deletion_state.asset_file_states) <= 1:
                raise AstroPhotoError(
                    ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "last_frame_requires_asset_delete"}
                )
            if asset_deletion_state.asset_manifest_blockers:
                raise AstroPhotoError(
                    ApplicationErrorCode.REVISION_CONFLICT,
                    public_error_details={
                        "reason": "frame_delete_blocked",
                        "blockers": list(asset_deletion_state.asset_manifest_blockers),
                    },
                )
            is_frame_missing = managed_file_id in asset_deletion_state.missing_file_ids
            frame_deletion_confirmation_scope = _build_frame_deletion_confirmation_scope(
                operation_caller_scope, asset_deletion_state, managed_file_id, operation_target_value, is_frame_missing
            )
            media_runtime_service.asset_record_service.asset_token_manager.verify_confirmation_token(
                "asset_frame_delete",
                frame_deletion_confirmation_scope,
                operation_request_payload.deletion_confirmation_token,
            )
            media_operation_record = create_media_operation(
                database_write_transaction.database_write_session,
                MediaOperationInput(
                    media_operation_kind="delete_frame",
                    media_operation_caller_scope=operation_caller_scope,
                    media_operation_idempotency_key=operation_request_payload.operation_idempotency_key,
                    media_operation_request_digest=operation_request_digest,
                    target_asset_id=media_asset_id,
                    total_item_count=1,
                    media_operation_receipt={
                        "asset_id": media_asset_id,
                        "file_id": managed_file_id,
                        "row_version": asset_deletion_state.asset_row_version,
                        "file_count": asset_deletion_state.asset_file_count,
                        "excluded_count": sum(
                            1 for asset_file_state in asset_deletion_state.asset_file_states if asset_file_state.is_managed_file_excluded
                        ),
                        "confirmed_scope": _compute_request_digest({"scope": frame_deletion_confirmation_scope}),
                        "cleanup_pending": False,
                        "deleted": False,
                    },
                ),
                [
                    MediaOperationItemInput(
                        operation_item_index=0,
                        operation_unit_index=0,
                        asset_record_id=media_asset_id,
                        file_record_id=managed_file_id,
                        operation_stage_name="missing" if is_frame_missing else "queued",
                        operation_intent_record={
                            "asset_name": asset_deletion_state.media_asset_name,
                            "media_type": asset_deletion_state.asset_media_type,
                            "relative_key": media_runtime_service.managed_media_paths.build_asset_relative_key(
                                asset_deletion_state.asset_media_type,
                                asset_deletion_state.media_asset_name,
                                operation_target_value.managed_stored_filename,
                            ),
                            "stored_filename": operation_target_value.managed_stored_filename,
                            "file_identity": operation_target_value.media_file_identity.encode_file_identity()
                            if operation_target_value.media_file_identity
                            else None,
                            "missing": is_frame_missing,
                            "position": operation_target_value.managed_file_position,
                            "excluded": operation_target_value.is_managed_file_excluded,
                            "expected_version": asset_deletion_state.asset_row_version,
                        },
                    )
                ],
            )
            media_operation_id = media_operation_record.media_operation_id
            database_write_transaction.write_receipt_reference = {
                "operation_id": media_operation_id,
                "resource_id": media_asset_id,
                "file_id": managed_file_id,
            }
            should_schedule_operation = True
    if should_schedule_operation:
        try:
            media_runtime_service.media_operation_runner.submit_media_operation(
                media_operation_id,
                lambda operation_control_handle: _run_frame_delete(
                    media_runtime_service,
                    media_operation_id,
                    media_asset_id,
                    managed_file_id,
                    operation_request_payload.expected_asset_version,
                    operation_caller_scope,
                    operation_control_handle,
                ),
            )
        except (MediaQueueFullError, MediaRunnerStoppedError):
            _mark_management_operation_blocked(media_runtime_service, media_operation_id, "operation_queue_unavailable")
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        media_operation_record = get_media_operation(database_access_session, media_operation_id)
        if media_operation_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _build_frame_delete_receipt(media_operation_record)


def _build_frame_delete_receipt(media_operation_record: MediaOperationRecord) -> FrameDeletionReceiptRecord:
    """Project a frame deletion receipt from persisted operation progress.

    Args:
        media_operation_record: Operation whose receipt and cleanup state are projected.

    Returns:
        Public frame deletion receipt with missing release counts represented as unset.
    """
    operation_result_payload = media_operation_record.media_operation_receipt or {}
    released_byte_count = operation_result_payload.get("released_bytes")
    return FrameDeletionReceiptRecord(
        media_operation_identifier=media_operation_record.media_operation_id,
        asset_record_identifier=int(operation_result_payload.get("asset_id", media_operation_record.target_asset_id or 0)),
        managed_file_identifier=int(operation_result_payload.get("file_id", 0)),
        asset_row_version=int(operation_result_payload.get("row_version", 1)),
        asset_file_count=int(operation_result_payload.get("file_count", 0)),
        excluded_file_count=int(operation_result_payload.get("excluded_count", 0)),
        is_cleanup_pending=media_operation_record.is_cleanup_pending
        or bool(operation_result_payload.get("cleanup_pending", False)),
        released_storage_bytes=int(released_byte_count)
        if isinstance(released_byte_count, int) and not isinstance(released_byte_count, bool)
        else MISSING,
    )


def _run_frame_delete(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    media_asset_id: int,
    managed_file_id: int,
    expected_asset_version: int,
    operation_caller_scope: OperationCallerScope,
    _media_operation_control: MediaOperationControlState,
) -> None:
    """Stage, commit, and clean up a confirmed sequence frame deletion.

    Args:
        media_runtime_service: Runtime owning the operation database, runner, and storage.
        media_operation_id: Durable operation executing this frame deletion.
        media_asset_id: Sequence asset targeted by the operation.
        managed_file_id: Frame targeted by the operation.
        expected_asset_version: Version bound to the accepted confirmation.
        operation_caller_scope: Caller scope that owns the operation.
        _media_operation_control: Cancellation and shutdown signals for the worker.

    Raises:
        AstroPhotoError: When the confirmed frame scope or storage state changed.
    """
    staged_media_record: StagedFileDeletionRecord | None = None
    operation_stage_key: str | None = None
    expected_file_identity: MediaFileIdentity | None = None
    storage_relative_key: str | None = None
    is_frame_originally_missing = False
    originally_missing_ids: tuple[int, ...] = ()
    is_database_transaction_committed = False
    try:
        with media_runtime_service.media_operation_runner.acquire_library_binding() as storage_service_binding:
            if (
                storage_service_binding.library_instance_identifier
                != media_runtime_service.database_transaction_manager.library_instance_id
            ):
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_NOT_OPEN)
            with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
                media_operation_record = get_media_operation(database_access_session, media_operation_id)
                media_asset_record = get_asset_record(database_access_session, media_asset_id)
                if (
                    media_operation_record is None
                    or media_operation_record.media_operation_caller_scope != operation_caller_scope
                    or media_asset_record is None
                ):
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                confirmed_scope_digest = (media_operation_record.media_operation_receipt or {}).get("confirmed_scope")
                if media_asset_record.asset_media_type != "sequence" or media_asset_record.asset_row_version != expected_asset_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                asset_deletion_state = _read_asset_deletion_state(
                    media_runtime_service, database_access_session, media_asset_record, exclude_operation_id=media_operation_id
                )
                operation_target_value = next(
                    (
                        asset_file_state
                        for asset_file_state in asset_deletion_state.asset_file_states
                        if asset_file_state.managed_file_id == managed_file_id
                    ),
                    None,
                )
                if operation_target_value is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                if len(asset_deletion_state.asset_file_states) <= 1 or asset_deletion_state.asset_manifest_blockers:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT,
                        public_error_details={"reason": "frame_delete_snapshot_changed"},
                    )
                is_frame_originally_missing = managed_file_id in asset_deletion_state.missing_file_ids
                current_confirmation_scope = _build_frame_deletion_confirmation_scope(
                    operation_caller_scope, asset_deletion_state, managed_file_id, operation_target_value, is_frame_originally_missing
                )
                if confirmed_scope_digest != _compute_request_digest({"scope": current_confirmation_scope}):
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "frame_delete_plan_changed"}
                    )
                expected_file_identity = operation_target_value.media_file_identity
                storage_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key(
                    media_asset_record.asset_media_type, media_asset_record.media_asset_name, operation_target_value.managed_stored_filename
                )
                operation_item_page = list_media_operation_items(database_access_session, media_operation_id, maximum_item_count=2)
                media_operation_item = operation_item_page.page_item_records[0] if operation_item_page.page_item_records else None
                if media_operation_item is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                if bool((media_operation_item.media_operation_item_intent or {}).get("missing")) != is_frame_originally_missing:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "frame_presence_changed"}
                    )
                originally_missing_ids = asset_deletion_state.missing_file_ids
                operation_stage_key = (
                    str(media_operation_item.media_operation_item_intent["stage_key"])
                    if media_operation_item.media_operation_item_intent
                    and media_operation_item.media_operation_item_intent.get("stage_key")
                    else None
                )
            if not is_frame_originally_missing:
                if expected_file_identity is None or storage_relative_key is None:
                    raise AstroPhotoError(
                        ApplicationErrorCode.INVALID_REQUEST,
                        public_error_details={"reason": "registered_file_identity_invalid"},
                    )
                operation_stage_key = operation_stage_key or media_runtime_service.managed_media_paths.allocate_operation_stage_key(
                    media_operation_id, 0
                )
                _update_operation_item(
                    media_runtime_service,
                    media_operation_id,
                    0,
                    operation_item_stage="staging",
                    operation_item_intent={"stage_key": operation_stage_key},
                )
                try:
                    staged_media_record = media_deletion_storage.stage_file_deletion(
                        media_runtime_service.managed_media_paths,
                        storage_relative_key,
                        media_operation_id,
                        expected_file_identity,
                        requested_stage_key=operation_stage_key,
                    )
                except Exception:
                    try:
                        is_staged_file_moved = media_deletion_storage.has_staged_file(
                            media_runtime_service.managed_media_paths, operation_stage_key
                        )
                    except (ValueError, OSError, AstroPhotoError):
                        is_staged_file_moved = True
                    if is_staged_file_moved:
                        _mark_cleanup_pending(media_runtime_service, media_operation_id)
                    raise
                _update_operation_item(media_runtime_service, media_operation_id, 0, operation_item_stage="staged")
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
                media_asset_record = get_asset_record(database_write_transaction.database_write_session, media_asset_id)
                managed_file_record = get_asset_file(database_write_transaction.database_write_session, media_asset_id, managed_file_id)
                if (
                    media_operation_record is None
                    or media_asset_record is None
                    or managed_file_record is None
                    or media_asset_record.asset_row_version != expected_asset_version
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                if media_asset_record.asset_media_type != "sequence" or managed_file_record.managed_file_registered_fingerprint != (
                    expected_file_identity.encode_file_identity()
                    if expected_file_identity
                    else managed_file_record.managed_file_registered_fingerprint
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                current_deletion_state = _read_asset_deletion_state(
                    media_runtime_service,
                    database_write_transaction.database_write_session,
                    media_asset_record,
                    exclude_operation_id=media_operation_id,
                )
                expected_missing_file_ids = set(originally_missing_ids)
                if not is_frame_originally_missing:
                    expected_missing_file_ids.add(managed_file_id)
                if (
                    current_deletion_state.asset_file_states != asset_deletion_state.asset_file_states
                    or current_deletion_state.affected_result_ids != asset_deletion_state.affected_result_ids
                    or current_deletion_state.referenced_result_records != asset_deletion_state.referenced_result_records
                ):
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "frame_delete_plan_changed"}
                    )
                if (
                    current_deletion_state.asset_manifest_blockers
                    or set(current_deletion_state.missing_file_ids) != expected_missing_file_ids
                    or current_deletion_state.asset_file_count != len(asset_deletion_state.asset_file_states)
                ):
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "frame_directory_changed"}
                    )
                mark_source_deleted(database_write_transaction.database_write_session, media_asset_id, managed_file_id)
                database_write_transaction.database_write_session.delete(managed_file_record)
                database_write_transaction.database_write_session.flush()

                media_asset_record.asset_row_version += 1
                asset_file_count, excluded_file_count = database_write_transaction.database_write_session.execute(
                    select(
                        func.count(ManagedFileRecord.managed_file_id),
                        func.count(ManagedFileRecord.managed_file_id).filter(ManagedFileRecord.is_file_excluded.is_(True)),
                    ).where(ManagedFileRecord.media_asset_id == media_asset_id)
                ).one()
                asset_file_count = int(asset_file_count or 0)
                excluded_file_count = int(excluded_file_count or 0)
                media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
                if media_operation_record is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                operation_receipt_record = {
                    "asset_id": media_asset_id,
                    "file_id": managed_file_id,
                    "row_version": media_asset_record.asset_row_version,
                    "file_count": asset_file_count,
                    "excluded_count": excluded_file_count,
                    "cleanup_pending": False,
                    "deleted": True,
                    "released_bytes": 0,
                }
                update_media_operation_item(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    0,
                    {"stage": "committed", "result": operation_receipt_record},
                )
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {"status": "running", "phase": "cleaning", "processed": 1, "receipt": operation_receipt_record},
                )
                database_write_transaction.write_receipt_reference = {
                    "operation_id": media_operation_id,
                    "resource_id": media_asset_id,
                    "file_id": managed_file_id,
                }
                database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
            is_database_transaction_committed = True
            released_byte_count = 0
            has_pending_cleanup = False
            if staged_media_record is not None:
                try:
                    released_byte_count = media_deletion_storage.remove_staged_file(
                        media_runtime_service.managed_media_paths,
                        staged_media_record.deletion_stage_key,
                        staged_media_record.original_relative_key,
                        staged_media_record.expected_file_identity,
                    )
                except Exception:
                    has_pending_cleanup = True
            _finish_management_operation(
                media_runtime_service,
                media_operation_id,
                media_operation_status="completed",
                operation_result_payload={
                    **operation_receipt_record,
                    "cleanup_pending": has_pending_cleanup,
                    "released_bytes": released_byte_count,
                },
                is_cleanup_pending=has_pending_cleanup,
            )
    except AstroPhotoError as caught_operation_failure:
        if (
            staged_media_record is not None
            and not is_database_transaction_committed
            and caught_operation_failure.application_error_code != ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            try:
                media_deletion_storage.restore_staged_file(
                    media_runtime_service.managed_media_paths,
                    staged_media_record.deletion_stage_key,
                    staged_media_record.original_relative_key,
                    staged_media_record.expected_file_identity,
                )
            except Exception:
                _mark_cleanup_pending(media_runtime_service, media_operation_id)
        if caught_operation_failure.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            _update_operation_state(
                media_runtime_service, media_operation_id, media_operation_status="unconfirmed", media_operation_phase="committing"
            )
        elif is_database_transaction_committed:
            _mark_cleanup_pending(media_runtime_service, media_operation_id)
        else:
            _finish_management_operation(
                media_runtime_service,
                media_operation_id,
                media_operation_status="failed",
                operation_result_payload=None,
                operation_error_payload={
                    "code": caught_operation_failure.application_error_code.value,
                    "stage": "delete_frame",
                    "reason_code": str((caught_operation_failure.public_error_details or {}).get("reason", "delete_frame_failed")),
                    "request_id": None,
                },
            )
    except Exception as caught_operation_failure:
        if staged_media_record is not None and not is_database_transaction_committed:
            try:
                media_deletion_storage.restore_staged_file(
                    media_runtime_service.managed_media_paths,
                    staged_media_record.deletion_stage_key,
                    staged_media_record.original_relative_key,
                    staged_media_record.expected_file_identity,
                )
            except Exception:
                _mark_cleanup_pending(media_runtime_service, media_operation_id)
        if is_database_transaction_committed:
            _mark_cleanup_pending(media_runtime_service, media_operation_id)
        else:
            _finish_management_operation(
                media_runtime_service,
                media_operation_id,
                media_operation_status="failed",
                operation_result_payload=None,
                operation_error_payload={
                    "code": "delete_frame_failed",
                    "stage": "delete_frame",
                    "reason_code": type(caught_operation_failure).__name__,
                    "request_id": None,
                },
            )
