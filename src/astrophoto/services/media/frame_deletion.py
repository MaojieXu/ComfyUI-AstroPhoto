"""Confirm and remove one sequence frame while preserving the other file positions."""

from __future__ import annotations

from pydantic import MISSING

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.connection.transactions import DatabaseChangeScope
from ...database.models.media_operations import MediaOperationRecord
from ...database.repositories.assets import get_asset_file, get_asset_record, mark_source_deleted
from ...database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    create_media_operation,
    get_first_media_operation_item,
    get_media_operation,
    update_media_operation,
    update_media_operation_item,
)
from ...domain.operations import OperationCallerScope
from ...schemas.assets import AssetDeletionInput, FrameDeletionImpactRecord, FrameDeletionReceiptRecord
from ...storage.media import StagedFileDeletionRecord
from ...storage.media import deletions as media_deletion_storage
from ..assets.service import load_required_asset
from .deletion import _compute_deletion_digest, _load_deletion_targets, _recover_failed_deletion
from .manifest import _AssetDeletionState, _AssetFileState, _build_asset_deletion_scope, _read_asset_deletion_state
from .operations import (
    _compute_request_digest,
    _encode_fingerprint_json,
    _find_matching_operation,
    _finish_management_operation,
    _is_blocked_by_queue,
    _mark_cleanup_pending,
    _mark_management_queue_rejection,
    _update_operation_item,
)
from .runner import MediaOperationControlState, MediaQueueFullError, MediaRunnerStoppedError
from .runtime import MediaLibraryService


def _get_target_frame(asset_deletion_state: _AssetDeletionState, managed_file_id: int) -> tuple[_AssetFileState, bool]:
    """Find the registered frame and its disk absence flag in the same snapshot.

    Args:
        asset_deletion_state: Current sequence manifest and deletion blockers.
        managed_file_id: Registered file ID requested by the caller.

    Raises:
        AstroPhotoError: If the sequence has no matching file record.
    """
    for asset_file_state in asset_deletion_state.asset_file_states:
        if asset_file_state.managed_file_id == managed_file_id:
            return asset_file_state, managed_file_id in asset_deletion_state.missing_file_ids
    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)


def _build_frame_deletion_confirmation_scope(
    operation_caller_scope: OperationCallerScope,
    asset_deletion_state: _AssetDeletionState,
    target_frame_state: _AssetFileState,
    is_frame_missing: bool,
) -> tuple[object, ...]:
    """Build the exact frame facts bound to a deletion confirmation token.

    Args:
        operation_caller_scope: Caller scope authorized to delete the frame.
        asset_deletion_state: Current asset manifest and reference snapshot.
        target_frame_state: Registered frame and file identity covered by the token.
        is_frame_missing: Whether the targeted frame is already absent.

    Returns:
        Stable tuple included in the signed confirmation.
    """
    return (
        operation_caller_scope,
        *_build_asset_deletion_scope(asset_deletion_state),
        target_frame_state.managed_file_id,
        _encode_fingerprint_json(target_frame_state.registered_file_identity),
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
        media_asset_record = load_required_asset(database_access_session, media_asset_id)
        if media_asset_record.asset_media_type != "sequence":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "sequence_required"})
        asset_deletion_state = _read_asset_deletion_state(media_runtime_service, database_access_session, media_asset_record)
        target_frame_state, is_frame_missing = _get_target_frame(asset_deletion_state, managed_file_id)
    is_asset_deletion_required = asset_deletion_state.asset_file_count <= 1
    is_deletion_allowed = not asset_deletion_state.asset_manifest_blockers and not is_asset_deletion_required
    frame_confirmation_token = (
        media_runtime_service.asset_record_service.asset_token_manager.create_confirmation_token(
            "asset_frame_delete",
            _build_frame_deletion_confirmation_scope(operation_caller_scope, asset_deletion_state, target_frame_state, is_frame_missing),
        )
        if is_deletion_allowed
        else MISSING
    )
    return FrameDeletionImpactRecord(
        asset_record_identifier=asset_deletion_state.media_asset_id,
        managed_file_identifier=managed_file_id,
        asset_row_version=asset_deletion_state.asset_row_version,
        remaining_file_count=asset_deletion_state.asset_file_count - 1,
        is_asset_deletion_required=is_asset_deletion_required,
        is_file_missing=is_frame_missing,
        is_deletion_allowed=is_deletion_allowed,
        deletion_blocker_reasons=list(asset_deletion_state.asset_manifest_blockers),
        deletion_confirmation_token=frame_confirmation_token,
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
    operation_request_digest = _compute_deletion_digest(media_asset_id, operation_request_payload, managed_file_id=managed_file_id)
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        existing_operation_record = _find_matching_operation(
            database_access_session,
            "delete_frame",
            operation_caller_scope,
            operation_request_payload.operation_idempotency_key,
            operation_request_digest,
        )
        if existing_operation_record is not None and not _is_blocked_by_queue(existing_operation_record):
            return _build_frame_delete_receipt(existing_operation_record)

    should_schedule_operation = False
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        existing_operation_record = _find_matching_operation(
            database_write_transaction.database_write_session,
            "delete_frame",
            operation_caller_scope,
            operation_request_payload.operation_idempotency_key,
            operation_request_digest,
        )
        if existing_operation_record is not None:
            media_operation_id = existing_operation_record.media_operation_id
            if _is_blocked_by_queue(existing_operation_record):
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
            target_frame_state, is_frame_missing = _get_target_frame(asset_deletion_state, managed_file_id)
            if asset_deletion_state.asset_file_count <= 1:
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
            frame_deletion_confirmation_scope = _build_frame_deletion_confirmation_scope(
                operation_caller_scope, asset_deletion_state, target_frame_state, is_frame_missing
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
                                target_frame_state.managed_stored_filename,
                            ),
                            "stored_filename": target_frame_state.managed_stored_filename,
                            "file_identity": _encode_fingerprint_json(target_frame_state.registered_file_identity),
                            "missing": is_frame_missing,
                            "position": target_frame_state.managed_file_position,
                            "excluded": target_frame_state.is_managed_file_excluded,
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
                lambda operation_control_state: _run_frame_delete(
                    media_runtime_service,
                    media_operation_id,
                    media_asset_id,
                    managed_file_id,
                    operation_request_payload.expected_asset_version,
                    operation_caller_scope,
                    operation_control_state,
                ),
            )
        except (MediaQueueFullError, MediaRunnerStoppedError):
            _mark_management_queue_rejection(media_runtime_service, media_operation_id)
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
    deletion_receipt_fields = media_operation_record.media_operation_receipt or {}
    released_byte_count = deletion_receipt_fields.get("released_bytes")
    return FrameDeletionReceiptRecord(
        media_operation_identifier=media_operation_record.media_operation_id,
        asset_record_identifier=int(deletion_receipt_fields.get("asset_id", media_operation_record.target_asset_id or 0)),
        managed_file_identifier=int(deletion_receipt_fields.get("file_id", 0)),
        asset_row_version=int(deletion_receipt_fields.get("row_version", 1)),
        asset_file_count=int(deletion_receipt_fields.get("file_count", 0)),
        excluded_file_count=int(deletion_receipt_fields.get("excluded_count", 0)),
        is_cleanup_pending=media_operation_record.is_cleanup_pending or bool(deletion_receipt_fields.get("cleanup_pending", False)),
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
        _media_operation_control: Runner signals unused by non-cancellable deletions.

    A rejected snapshot fails the operation. Leave staged files for recovery
    when the transaction outcome is unknown.
    """
    staged_frame_deletion: StagedFileDeletionRecord | None = None
    is_frame_deletion_committed = False
    try:
        with media_runtime_service.media_operation_runner.acquire_library_binding() as storage_service_binding:
            if (
                storage_service_binding.library_instance_identifier
                != media_runtime_service.database_transaction_manager.library_instance_id
            ):
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_NOT_OPEN)
            with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
                media_operation_record, media_asset_record = _load_deletion_targets(
                    database_access_session, media_operation_id, operation_caller_scope, media_asset_id, expected_asset_version
                )
                confirmed_scope_digest = (media_operation_record.media_operation_receipt or {}).get("confirmed_scope")
                if media_asset_record.asset_media_type != "sequence":
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                asset_deletion_state = _read_asset_deletion_state(
                    media_runtime_service, database_access_session, media_asset_record, exclude_operation_id=media_operation_id
                )
                target_frame_state, is_frame_originally_missing = _get_target_frame(asset_deletion_state, managed_file_id)
                if asset_deletion_state.asset_file_count <= 1 or asset_deletion_state.asset_manifest_blockers:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT,
                        public_error_details={"reason": "frame_delete_snapshot_changed"},
                    )
                current_confirmation_scope = _build_frame_deletion_confirmation_scope(
                    operation_caller_scope, asset_deletion_state, target_frame_state, is_frame_originally_missing
                )
                if confirmed_scope_digest != _compute_request_digest({"scope": current_confirmation_scope}):
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "frame_delete_plan_changed"}
                    )
                expected_file_identity = target_frame_state.registered_file_identity
                storage_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key(
                    media_asset_record.asset_media_type, media_asset_record.media_asset_name, target_frame_state.managed_stored_filename
                )
                frame_deletion_item = get_first_media_operation_item(database_access_session, media_operation_id)
                if frame_deletion_item is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                frame_deletion_intent = frame_deletion_item.media_operation_item_intent or {}
                if bool(frame_deletion_intent.get("missing")) != is_frame_originally_missing:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "frame_presence_changed"})
                saved_stage_key = frame_deletion_intent.get("stage_key")
                operation_stage_key = str(saved_stage_key) if saved_stage_key else None
            if not is_frame_originally_missing:
                if expected_file_identity is None:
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
                    staged_frame_deletion = media_deletion_storage.stage_file_deletion(
                        media_runtime_service.managed_media_paths,
                        storage_relative_key,
                        media_operation_id,
                        expected_file_identity,
                        requested_stage_key=operation_stage_key,
                    )
                except Exception:
                    try:
                        should_reconcile_stage = media_deletion_storage.has_staged_file(
                            media_runtime_service.managed_media_paths, operation_stage_key
                        )
                    except (ValueError, OSError, AstroPhotoError):
                        should_reconcile_stage = True
                    if should_reconcile_stage:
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
                if media_asset_record.asset_media_type != "sequence" or (
                    expected_file_identity is not None
                    and managed_file_record.managed_file_registered_fingerprint != expected_file_identity.encode_file_identity()
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                current_deletion_state = _read_asset_deletion_state(
                    media_runtime_service,
                    database_write_transaction.database_write_session,
                    media_asset_record,
                    exclude_operation_id=media_operation_id,
                )
                expected_missing_file_ids = {*asset_deletion_state.missing_file_ids, managed_file_id}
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
                ):
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "frame_directory_changed"}
                    )
                mark_source_deleted(database_write_transaction.database_write_session, media_asset_id, managed_file_id)
                database_write_transaction.database_write_session.delete(managed_file_record)
                database_write_transaction.database_write_session.flush()

                media_asset_record.asset_row_version += 1
                # The locked manifest still includes the single frame just deleted.
                remaining_excluded_count = sum(
                    1
                    for asset_file_state in current_deletion_state.asset_file_states
                    if asset_file_state.managed_file_id != managed_file_id and asset_file_state.is_managed_file_excluded
                )
                deletion_receipt_fields = {
                    "asset_id": media_asset_id,
                    "file_id": managed_file_id,
                    "row_version": media_asset_record.asset_row_version,
                    "file_count": current_deletion_state.asset_file_count - 1,
                    "excluded_count": remaining_excluded_count,
                    "cleanup_pending": False,
                    "deleted": True,
                    "released_bytes": 0,
                }
                update_media_operation_item(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    0,
                    {"stage": "committed", "result": deletion_receipt_fields},
                )
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {"status": "running", "phase": "cleaning", "processed": 1, "receipt": deletion_receipt_fields},
                )
                database_write_transaction.write_receipt_reference = {
                    "operation_id": media_operation_id,
                    "resource_id": media_asset_id,
                    "file_id": managed_file_id,
                }
                database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
            is_frame_deletion_committed = True
            released_byte_count = 0
            has_pending_cleanup = False
            if staged_frame_deletion is not None:
                try:
                    released_byte_count = media_deletion_storage.remove_staged_file(
                        media_runtime_service.managed_media_paths,
                        staged_frame_deletion.deletion_stage_key,
                        staged_frame_deletion.original_relative_key,
                        staged_frame_deletion.expected_file_identity,
                    )
                except Exception:
                    has_pending_cleanup = True
            _finish_management_operation(
                media_runtime_service,
                media_operation_id,
                media_operation_status="completed",
                operation_result_payload={
                    **deletion_receipt_fields,
                    "cleanup_pending": has_pending_cleanup,
                    "released_bytes": released_byte_count,
                },
                is_cleanup_pending=has_pending_cleanup,
            )
    except Exception as caught_operation_failure:
        _recover_failed_deletion(
            media_runtime_service,
            media_operation_id,
            caught_operation_failure,
            deletion_operation_kind="delete_frame",
            staged_deletion_record=staged_frame_deletion,
            is_deletion_committed=is_frame_deletion_committed,
        )
