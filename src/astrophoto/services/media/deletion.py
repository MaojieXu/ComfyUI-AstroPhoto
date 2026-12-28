"""Manage whole-asset removal and shared frame and asset deletion safeguards."""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import MISSING
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.connection.transactions import DatabaseChangeScope
from ...database.models.assets import MediaAssetRecord
from ...database.models.media_operations import MediaOperationRecord
from ...database.repositories.assets import mark_source_deleted
from ...database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    create_media_operation,
    get_media_operation,
    update_media_operation,
    update_media_operation_item,
)
from ...domain.operations import OperationCallerScope
from ...schemas.assets import AssetDeletionImpactRecord, AssetDeletionInput, AssetDeletionReceiptRecord
from ...storage.media import StagedAssetRemovalRecord, StagedFileDeletionRecord
from ...storage.media import deletions as media_deletion_storage
from ...storage.media.identity import read_media_directory_identity
from ..assets.service import load_required_asset, load_versioned_asset
from .manifest import _AssetDeletionState, _build_asset_deletion_scope, _read_asset_deletion_state
from .operations import (
    _compute_request_digest,
    _encode_fingerprint_json,
    _find_matching_operation,
    _finish_management_operation,
    _is_blocked_by_queue,
    _list_all_operation_items,
    _mark_cleanup_pending,
    _mark_commit_unconfirmed,
    _mark_management_queue_rejection,
    _update_operation_item,
)
from .runner import MediaOperationControlState, MediaQueueFullError, MediaRunnerStoppedError
from .runtime import MediaLibraryService


def read_asset_deletion_impact(
    media_runtime_service: MediaLibraryService, media_asset_id: int, *, operation_caller_scope: OperationCallerScope = "workbench"
) -> AssetDeletionImpactRecord:
    """Preview deletion blockers and issue confirmation for the current asset snapshot.

    Args:
        media_runtime_service: Runtime owning the managed media database and storage.
        media_asset_id: Asset whose deletion facts are evaluated.
        operation_caller_scope: Caller scope bound to the confirmation.

    Returns:
        Deletion impact, blockers, references, and confirmation token.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        media_asset_record = load_required_asset(database_access_session, media_asset_id)
        asset_deletion_state = _read_asset_deletion_state(media_runtime_service, database_access_session, media_asset_record)
    is_deletion_allowed = not asset_deletion_state.asset_manifest_blockers
    deletion_confirmation_token = (
        media_runtime_service.asset_record_service.asset_token_manager.create_confirmation_token(
            "asset_delete", (operation_caller_scope, *_build_asset_deletion_scope(asset_deletion_state))
        )
        if is_deletion_allowed
        else MISSING
    )
    return AssetDeletionImpactRecord(
        asset_record_identifier=asset_deletion_state.media_asset_id,
        asset_row_version=asset_deletion_state.asset_row_version,
        is_deletion_allowed=is_deletion_allowed,
        managed_file_count=asset_deletion_state.asset_file_count,
        estimated_release_bytes=asset_deletion_state.estimated_asset_bytes,
        deletion_blocker_reasons=list(asset_deletion_state.asset_manifest_blockers),
        affected_result_identifiers=list(asset_deletion_state.affected_result_ids),
        asset_reference_records=list(asset_deletion_state.referenced_result_records),
        missing_file_ids=list(asset_deletion_state.missing_file_ids),
        deletion_confirmation_token=deletion_confirmation_token,
    )


def _load_unblocked_deletion_state(
    media_runtime_service: MediaLibraryService,
    database_access_session: Session,
    media_asset_record: MediaAssetRecord,
    *,
    exclude_operation_id: int | None = None,
) -> _AssetDeletionState:
    """Refresh the file and reference snapshot and reject blockers before removal.

    Args:
        media_runtime_service: Library owning the managed directory.
        database_access_session: Current admission or worker transaction.
        media_asset_record: Version-checked asset in this session.
        exclude_operation_id: The worker's own operation, excluded from occupancy.
    """
    asset_deletion_state = _read_asset_deletion_state(
        media_runtime_service, database_access_session, media_asset_record, exclude_operation_id=exclude_operation_id
    )
    if asset_deletion_state.asset_manifest_blockers:
        raise AstroPhotoError(
            ApplicationErrorCode.REVISION_CONFLICT,
            public_error_details={"reason": "asset_delete_blocked", "blockers": list(asset_deletion_state.asset_manifest_blockers)},
        )
    return asset_deletion_state


def _compute_deletion_digest(
    media_asset_id: int, operation_request_payload: AssetDeletionInput, *, managed_file_id: int | None = None
) -> str:
    """Bind an idempotency key to the exact confirmed deletion without storing the token.

    Args:
        media_asset_id: Asset selected for removal or containing the frame.
        operation_request_payload: Confirmed version and signed token.
        managed_file_id: Target frame, omitted from whole-asset requests.
    """
    deletion_request_fields: dict[str, object] = {
        "asset_id": media_asset_id,
        "expected_version": operation_request_payload.expected_asset_version,
        "confirmation": hashlib.sha256(operation_request_payload.deletion_confirmation_token.encode("utf-8")).hexdigest(),
    }
    if managed_file_id is not None:
        deletion_request_fields["file_id"] = managed_file_id
    return _compute_request_digest(deletion_request_fields)


def delete_managed_asset(
    media_runtime_service: MediaLibraryService,
    media_asset_id: int,
    operation_request_payload: AssetDeletionInput,
    *,
    operation_caller_scope: OperationCallerScope = "workbench",
) -> AssetDeletionReceiptRecord:
    """Queue or replay one confirmed deletion of a managed asset.

    Args:
        media_runtime_service: Runtime owning the operation database, runner, and storage.
        media_asset_id: Asset to delete after the confirmed snapshot is rechecked.
        operation_request_payload: Expected version, confirmation, and idempotency key.
        operation_caller_scope: Caller scope bound to the operation and confirmation.

    Returns:
        Accepted or replayed deletion receipt.

    Raises:
        AstroPhotoError: If the asset is missing, stale, blocked, or the confirmation is invalid.
    """
    operation_request_digest = _compute_deletion_digest(media_asset_id, operation_request_payload)
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        existing_operation_record = _find_matching_operation(
            database_access_session,
            "delete",
            operation_caller_scope,
            operation_request_payload.operation_idempotency_key,
            operation_request_digest,
        )
        if existing_operation_record is not None and not _is_blocked_by_queue(existing_operation_record):
            return _build_asset_delete_receipt(existing_operation_record)

    should_schedule_operation = False
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        existing_operation_record = _find_matching_operation(
            database_write_transaction.database_write_session,
            "delete",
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
            media_asset_record = load_versioned_asset(
                database_write_transaction.database_write_session, media_asset_id, operation_request_payload.expected_asset_version
            )
            asset_deletion_state = _load_unblocked_deletion_state(
                media_runtime_service, database_write_transaction.database_write_session, media_asset_record
            )
            deletion_confirmation_scope = (operation_caller_scope, *_build_asset_deletion_scope(asset_deletion_state))
            media_runtime_service.asset_record_service.asset_token_manager.verify_confirmation_token(
                "asset_delete",
                deletion_confirmation_scope,
                operation_request_payload.deletion_confirmation_token,
            )
            managed_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(media_asset_record.storage_location_id)
            asset_directory_path = managed_media_paths.resolve_asset_directory(
                media_asset_record.asset_media_type, media_asset_record.media_asset_name
            )
            deletion_intent_fields = {
                "storage_location_id": media_asset_record.storage_location_id,
                "asset_name": media_asset_record.media_asset_name,
                "media_type": media_asset_record.asset_media_type,
                "directory_key": managed_media_paths.build_storage_relative_key(asset_directory_path),
            }
            missing_file_ids = set(asset_deletion_state.missing_file_ids)
            deletion_item_inputs: list[MediaOperationItemInput] = []
            for operation_item_index, asset_file_state in enumerate(asset_deletion_state.asset_file_states):
                is_file_missing = asset_file_state.managed_file_id in missing_file_ids
                deletion_item_inputs.append(
                    MediaOperationItemInput(
                        operation_item_index=operation_item_index,
                        operation_unit_index=0,
                        asset_record_id=media_asset_record.media_asset_id,
                        file_record_id=asset_file_state.managed_file_id,
                        operation_stage_name="missing" if is_file_missing else "queued",
                        operation_intent_record={
                            **deletion_intent_fields,
                            "stored_filename": asset_file_state.managed_stored_filename,
                            "file_identity": _encode_fingerprint_json(asset_file_state.registered_file_identity),
                            "missing": is_file_missing,
                        },
                    )
                )
            if not deletion_item_inputs:
                deletion_item_inputs.append(
                    MediaOperationItemInput(
                        operation_item_index=0,
                        operation_unit_index=0,
                        operation_stage_name="queued",
                        operation_intent_record={**deletion_intent_fields, "asset_only": True},
                    )
                )
            media_operation_record = create_media_operation(
                database_write_transaction.database_write_session,
                MediaOperationInput(
                    media_operation_kind="delete",
                    media_operation_caller_scope=operation_caller_scope,
                    media_operation_idempotency_key=operation_request_payload.operation_idempotency_key,
                    media_operation_request_digest=operation_request_digest,
                    target_asset_id=media_asset_record.media_asset_id,
                    total_item_count=asset_deletion_state.asset_file_count,
                    media_operation_receipt={
                        "id": media_asset_record.media_asset_id,
                        "deleted": False,
                        "managed_file_count": asset_deletion_state.asset_file_count,
                        "cleanup_pending": False,
                        "affected_result_ids": list(asset_deletion_state.affected_result_ids),
                        "confirmed_scope": _compute_request_digest({"scope": deletion_confirmation_scope}),
                    },
                ),
                deletion_item_inputs,
            )
            media_operation_id = media_operation_record.media_operation_id
            should_schedule_operation = True
            database_write_transaction.write_receipt_reference = {
                "resource_id": media_asset_record.media_asset_id,
                "operation_id": media_operation_record.media_operation_id,
            }
    if should_schedule_operation:
        try:
            media_runtime_service.media_operation_runner.submit_media_operation(
                media_operation_id,
                lambda operation_control_state: _run_asset_delete(
                    media_runtime_service,
                    media_operation_id,
                    media_asset_id,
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
        return _build_asset_delete_receipt(media_operation_record)


def _build_asset_delete_receipt(media_operation_record: MediaOperationRecord) -> AssetDeletionReceiptRecord:
    """Project a deletion receipt from persisted operation progress.

    Args:
        media_operation_record: Operation whose receipt and cleanup state are projected.

    Returns:
        Public deletion receipt with missing release counts represented as unset.
    """
    deletion_receipt_fields = media_operation_record.media_operation_receipt or {}
    released_byte_count = deletion_receipt_fields.get("released_bytes")
    return AssetDeletionReceiptRecord(
        media_operation_identifier=media_operation_record.media_operation_id,
        asset_record_identifier=media_operation_record.target_asset_id or int(deletion_receipt_fields.get("id", 0)),
        is_asset_deleted=bool(deletion_receipt_fields.get("deleted", False)),
        managed_file_count=int(deletion_receipt_fields.get("managed_file_count", 0)),
        is_cleanup_pending=media_operation_record.is_cleanup_pending or bool(deletion_receipt_fields.get("cleanup_pending", False)),
        released_storage_bytes=int(released_byte_count)
        if isinstance(released_byte_count, int) and not isinstance(released_byte_count, bool)
        else MISSING,
    )


def _load_deletion_targets(
    database_access_session: Session,
    media_operation_id: int,
    operation_caller_scope: OperationCallerScope,
    media_asset_id: int,
    expected_asset_version: int,
) -> tuple[MediaOperationRecord, MediaAssetRecord]:
    """Check the worker's operation ownership and asset version in the current transaction.

    Args:
        database_access_session: Worker session before staging or inside the final write lock.
        media_operation_id: Accepted deletion operation.
        operation_caller_scope: Caller namespace that requested deletion.
        media_asset_id: Asset covered by the confirmation.
        expected_asset_version: Confirmed asset row version.
    """
    media_operation_record = get_media_operation(database_access_session, media_operation_id)
    if media_operation_record is None or media_operation_record.media_operation_caller_scope != operation_caller_scope:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    return media_operation_record, load_versioned_asset(database_access_session, media_asset_id, expected_asset_version)


def _run_asset_delete(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    media_asset_id: int,
    expected_asset_version: int,
    operation_caller_scope: OperationCallerScope,
    _media_operation_control: MediaOperationControlState,
) -> None:
    """Stage, commit, and clean up a confirmed managed asset deletion.

    Args:
        media_runtime_service: Runtime owning the operation database, runner, and storage.
        media_operation_id: Durable operation executing this deletion.
        media_asset_id: Asset targeted by the operation.
        expected_asset_version: Version bound to the accepted confirmation.
        operation_caller_scope: Caller scope that owns the operation.
        _media_operation_control: Runner signals unused by non-cancellable deletions.

    A rejected snapshot fails the operation. An unknown commit leaves the
    stage in place for recovery to reconcile against the deletion receipt.
    """
    staged_asset_removal: StagedAssetRemovalRecord | None = None
    operation_stage_key = None
    is_asset_deletion_committed = False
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
                asset_deletion_state = _load_unblocked_deletion_state(
                    media_runtime_service, database_access_session, media_asset_record, exclude_operation_id=media_operation_id
                )
                media_runtime_service = media_runtime_service.bind_media_location(media_asset_record.storage_location_id)
                confirmed_scope_digest = (media_operation_record.media_operation_receipt or {}).get("confirmed_scope")
                if confirmed_scope_digest != _compute_request_digest(
                    {"scope": (operation_caller_scope, *_build_asset_deletion_scope(asset_deletion_state))}
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "delete_plan_changed"})
                media_operation_items = list(_list_all_operation_items(media_runtime_service, database_access_session, media_operation_id))
                item_index_by_file_id = {
                    operation_item_record.managed_file_id: operation_item_record.operation_item_index
                    for operation_item_record in media_operation_items
                    if operation_item_record.managed_file_id is not None
                }
                first_item_index = media_operation_items[0].operation_item_index if media_operation_items else 0
                operation_stage_key = next(
                    (
                        str(operation_item_record.media_operation_item_intent["stage_key"])
                        for operation_item_record in media_operation_items
                        if operation_item_record.media_operation_item_intent
                        and operation_item_record.media_operation_item_intent.get("stage_key")
                    ),
                    None,
                )
            if asset_deletion_state.has_asset_directory:
                operation_stage_key = operation_stage_key or media_runtime_service.managed_media_paths.allocate_removal_stage_key(
                    media_operation_id
                )
                original_directory_identity = read_media_directory_identity(
                    media_runtime_service.managed_media_paths.resolve_asset_directory(
                        asset_deletion_state.asset_media_type, asset_deletion_state.media_asset_name
                    )
                )
                _update_operation_item(
                    media_runtime_service,
                    media_operation_id,
                    first_item_index,
                    operation_item_stage="staging",
                    operation_item_intent={
                        "stage_key": operation_stage_key,
                        "removal_directory_identity": original_directory_identity.encode_directory_identity(),
                    },
                )
                staged_asset_removal = media_deletion_storage.stage_asset_removal(
                    media_runtime_service.managed_media_paths,
                    asset_deletion_state.asset_media_type,
                    asset_deletion_state.media_asset_name,
                    media_operation_id,
                    dict(asset_deletion_state.observed_file_entries),
                    requested_stage_key=operation_stage_key,
                    expected_directory_identity=original_directory_identity,
                )
                _update_operation_item(media_runtime_service, media_operation_id, first_item_index, operation_item_stage="staged")

            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                media_operation_record, media_asset_record = _load_deletion_targets(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    operation_caller_scope,
                    media_asset_id,
                    expected_asset_version,
                )
                if (
                    media_asset_record.media_asset_name != asset_deletion_state.media_asset_name
                    or media_asset_record.asset_media_type != asset_deletion_state.asset_media_type
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                post_staging_state = _load_unblocked_deletion_state(
                    media_runtime_service,
                    database_write_transaction.database_write_session,
                    media_asset_record,
                    exclude_operation_id=media_operation_id,
                )
                planned_result_ids = tuple(
                    int(stored_result_id)
                    for stored_result_id in (media_operation_record.media_operation_receipt or {}).get("affected_result_ids", [])
                )
                if (
                    post_staging_state.affected_result_ids != planned_result_ids
                    or post_staging_state.referenced_result_records != asset_deletion_state.referenced_result_records
                ):
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "asset_references_changed"}
                    )
                # The post-staging manifest already read the ordered file rows under the writer lock.
                current_file_identities_by_name = {
                    asset_file_state.managed_stored_filename: asset_file_state.registered_file_identity
                    for asset_file_state in post_staging_state.asset_file_states
                }
                if current_file_identities_by_name != {
                    asset_file_state.managed_stored_filename: asset_file_state.registered_file_identity
                    for asset_file_state in asset_deletion_state.asset_file_states
                    if asset_file_state.registered_file_identity is not None
                }:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT,
                        public_error_details={"reason": "managed_file_records_changed"},
                    )
                mark_source_deleted(database_write_transaction.database_write_session, media_asset_id)
                for asset_file_state in post_staging_state.asset_file_states:
                    operation_item_index = item_index_by_file_id.get(asset_file_state.managed_file_id)
                    if operation_item_index is None:
                        raise AstroPhotoError(
                            ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "delete_plan_changed"}
                        )
                    update_media_operation_item(
                        database_write_transaction.database_write_session, media_operation_id, operation_item_index, {"stage": "committed"}
                    )
                database_write_transaction.database_write_session.delete(media_asset_record)
                deletion_receipt_fields = {
                    "id": media_asset_id,
                    "deleted": True,
                    "managed_file_count": post_staging_state.asset_file_count,
                    "cleanup_pending": False,
                }
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {
                        "status": "running",
                        "phase": "cleaning",
                        "processed": post_staging_state.asset_file_count,
                        "receipt": {**(media_operation_record.media_operation_receipt or {}), **deletion_receipt_fields},
                    },
                )
                database_write_transaction.write_receipt_reference = {"resource_id": media_asset_id, "operation_id": media_operation_id}
                database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
            is_asset_deletion_committed = True

            released_byte_count = 0
            has_pending_cleanup = False
            if staged_asset_removal is not None:
                try:
                    released_byte_count = media_deletion_storage.remove_staged_asset(
                        media_runtime_service.managed_media_paths, staged_asset_removal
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
            deletion_operation_kind="delete",
            staged_deletion_record=staged_asset_removal,
            operation_stage_key=operation_stage_key,
            is_deletion_committed=is_asset_deletion_committed,
        )


def _recover_failed_deletion(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    caught_operation_failure: Exception,
    *,
    deletion_operation_kind: Literal["delete", "delete_frame"],
    staged_deletion_record: StagedAssetRemovalRecord | StagedFileDeletionRecord | None,
    operation_stage_key: str | None,
    is_deletion_committed: bool,
) -> None:
    """Restore a known uncommitted stage or leave it for reconciliation.

    Args:
        media_runtime_service: Library owning the deletion and staging area.
        media_operation_id: Operation whose recovery state must be persisted.
        caught_operation_failure: Worker failure to translate into the receipt.
        deletion_operation_kind: Action used for the error stage and fallback code.
        staged_deletion_record: Original identity returned by a successful move.
        operation_stage_key: Preallocated path to check if a move failed before returning its record.
        is_deletion_committed: Whether the database confirmed the row deletion.
    """
    if isinstance(caught_operation_failure, AstroPhotoError) and (
        caught_operation_failure.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
    ):
        _mark_commit_unconfirmed(media_runtime_service, media_operation_id)
        return
    if is_deletion_committed:
        _mark_cleanup_pending(media_runtime_service, media_operation_id)
        return
    is_cleanup_pending = None
    try:
        if isinstance(staged_deletion_record, StagedAssetRemovalRecord):
            media_deletion_storage.restore_asset_removal(media_runtime_service.managed_media_paths, staged_deletion_record)
        elif staged_deletion_record is not None:
            media_deletion_storage.restore_staged_file(
                media_runtime_service.managed_media_paths,
                staged_deletion_record.deletion_stage_key,
                staged_deletion_record.original_relative_key,
                staged_deletion_record.expected_file_identity,
            )
        elif operation_stage_key is not None:
            # A failed post-move check may also have failed to roll back.
            has_deletion_stage = (
                media_deletion_storage.has_asset_directory_stage
                if deletion_operation_kind == "delete"
                else media_deletion_storage.has_staged_file
            )
            if has_deletion_stage(media_runtime_service.managed_media_paths, operation_stage_key):
                is_cleanup_pending = True
    except (OSError, ValueError, AstroPhotoError):
        is_cleanup_pending = True
    fallback_error_code = f"{deletion_operation_kind}_failed"
    if isinstance(caught_operation_failure, AstroPhotoError):
        deletion_error_code = caught_operation_failure.application_error_code.value
        failure_reason_code = str((caught_operation_failure.public_error_details or {}).get("reason", fallback_error_code))
    else:
        deletion_error_code = fallback_error_code
        failure_reason_code = type(caught_operation_failure).__name__
    _finish_management_operation(
        media_runtime_service,
        media_operation_id,
        media_operation_status="failed",
        is_cleanup_pending=is_cleanup_pending,
        operation_result_payload=None,
        operation_error_payload={
            "code": deletion_error_code,
            "stage": deletion_operation_kind,
            "reason_code": failure_reason_code,
            "request_id": None,
        },
    )
