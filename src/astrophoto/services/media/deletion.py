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
from ...schemas.assets import AssetDeletionImpactRecord, AssetDeletionInput, AssetDeletionReceiptRecord
from ...storage.media import MediaFileIdentity, StagedAssetRemovalRecord
from ...storage.media import deletions as media_deletion_storage
from .manifest import _build_asset_deletion_scope, _read_asset_deletion_state
from .operations import (
    _compute_request_digest,
    _finish_management_operation,
    _is_queue_unavailable,
    _list_all_operation_items,
    _mark_cleanup_pending,
    _mark_management_operation_blocked,
    _update_operation_item,
    _update_operation_state,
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
        media_asset_record = get_asset_record(database_access_session, media_asset_id)
        if media_asset_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        asset_deletion_state = _read_asset_deletion_state(media_runtime_service, database_access_session, media_asset_record)
    is_deletion_allowed = not asset_deletion_state.asset_manifest_blockers
    operation_confirmation_token = (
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
        deletion_confirmation_token=operation_confirmation_token,
    )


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
    operation_request_digest = _compute_request_digest(
        {
            "asset_id": media_asset_id,
            "expected_version": operation_request_payload.expected_asset_version,
            "confirmation": hashlib.sha256(
                operation_request_payload.deletion_confirmation_token.encode("utf-8")
            ).hexdigest(),
        }
    )
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        existing_operation_record = find_media_operation(
            database_access_session, "delete", operation_caller_scope, operation_request_payload.operation_idempotency_key
        )
        if existing_operation_record is not None:
            if existing_operation_record.media_operation_request_digest != operation_request_digest:
                raise AstroPhotoError(
                    ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "idempotency_key_conflict"}
                )
            if not _is_queue_unavailable(existing_operation_record):
                return _build_asset_delete_receipt(existing_operation_record)

    should_schedule_operation = False
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        existing_operation_record = find_media_operation(
            database_write_transaction.database_write_session,
            "delete",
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
            if media_asset_record is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if media_asset_record.asset_row_version != operation_request_payload.expected_asset_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            asset_deletion_state = _read_asset_deletion_state(
                media_runtime_service, database_write_transaction.database_write_session, media_asset_record
            )
            if asset_deletion_state.asset_manifest_blockers:
                raise AstroPhotoError(
                    ApplicationErrorCode.REVISION_CONFLICT,
                    public_error_details={
                        "reason": "asset_delete_blocked",
                        "blockers": list(asset_deletion_state.asset_manifest_blockers),
                    },
                )
            deletion_confirmation_scope = (operation_caller_scope, *_build_asset_deletion_scope(asset_deletion_state))
            media_runtime_service.asset_record_service.asset_token_manager.verify_confirmation_token(
                "asset_delete",
                deletion_confirmation_scope,
                operation_request_payload.deletion_confirmation_token,
            )
            asset_directory_key = (
                media_runtime_service.managed_media_paths.resolve_asset_directory(
                    media_asset_record.asset_media_type, media_asset_record.media_asset_name
                )
                .relative_to(media_runtime_service.managed_media_paths.library_storage_root)
                .as_posix()
            )
            actual_file_entries_by_name = dict(asset_deletion_state.actual_file_entry_pairs)
            operation_item_records = [
                MediaOperationItemInput(
                    operation_item_index=operation_item_index,
                    operation_unit_index=0,
                    asset_record_id=media_asset_record.media_asset_id,
                    file_record_id=asset_file_state.managed_file_id,
                    operation_stage_name="queued" if asset_file_state.managed_stored_filename in actual_file_entries_by_name else "missing",
                    operation_intent_record={
                        "asset_name": media_asset_record.media_asset_name,
                        "media_type": media_asset_record.asset_media_type,
                        "directory_key": asset_directory_key,
                        "stored_filename": asset_file_state.managed_stored_filename,
                        "file_identity": asset_file_state.media_file_identity.encode_file_identity()
                        if asset_file_state.media_file_identity
                        else None,
                        "missing": asset_file_state.managed_file_id in asset_deletion_state.missing_file_ids,
                    },
                )
                for operation_item_index, asset_file_state in enumerate(asset_deletion_state.asset_file_states)
            ]
            if not operation_item_records:
                operation_item_records = [
                    MediaOperationItemInput(
                        operation_item_index=0,
                        operation_unit_index=0,
                        operation_stage_name="queued",
                        operation_intent_record={
                            "asset_name": media_asset_record.media_asset_name,
                            "media_type": media_asset_record.asset_media_type,
                            "directory_key": asset_directory_key,
                            "asset_only": True,
                        },
                    )
                ]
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
                operation_item_records,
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
                lambda operation_control_handle: _run_asset_delete(
                    media_runtime_service,
                    media_operation_id,
                    media_asset_id,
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
        return _build_asset_delete_receipt(media_operation_record)


def _build_asset_delete_receipt(media_operation_record: MediaOperationRecord) -> AssetDeletionReceiptRecord:
    """Project a deletion receipt from persisted operation progress.

    Args:
        media_operation_record: Operation whose receipt and cleanup state are projected.

    Returns:
        Public deletion receipt with missing release counts represented as unset.
    """
    operation_result_payload = media_operation_record.media_operation_receipt or {}
    released_byte_count = operation_result_payload.get("released_bytes")
    return AssetDeletionReceiptRecord(
        media_operation_identifier=media_operation_record.media_operation_id,
        asset_record_identifier=media_operation_record.target_asset_id or int(operation_result_payload.get("id", 0)),
        is_asset_deleted=bool(operation_result_payload.get("deleted", False)),
        managed_file_count=int(operation_result_payload.get("managed_file_count", 0)),
        is_cleanup_pending=media_operation_record.is_cleanup_pending
        or bool(operation_result_payload.get("cleanup_pending", False)),
        released_storage_bytes=int(released_byte_count)
        if isinstance(released_byte_count, int) and not isinstance(released_byte_count, bool)
        else MISSING,
    )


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
        _media_operation_control: Cancellation and shutdown signals for the worker.

    Raises:
        AstroPhotoError: When the confirmed snapshot or storage state changed.
    """
    staged_media_record: StagedAssetRemovalRecord | None = None
    operation_stage_key: str | None = None
    media_asset_name: str | None = None
    asset_media_type: AssetMediaType | None = None
    expected_file_identity_mapping: dict[str, MediaFileIdentity] = {}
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
                if media_asset_record.asset_row_version != expected_asset_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                asset_deletion_state = _read_asset_deletion_state(
                    media_runtime_service, database_access_session, media_asset_record, exclude_operation_id=media_operation_id
                )
                if asset_deletion_state.asset_manifest_blockers:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT,
                        public_error_details={
                            "reason": "asset_delete_blocked",
                            "blockers": list(asset_deletion_state.asset_manifest_blockers),
                        },
                    )
                media_asset_name, asset_media_type = media_asset_record.media_asset_name, media_asset_record.asset_media_type
                confirmed_scope_digest = (media_operation_record.media_operation_receipt or {}).get("confirmed_scope")
                if confirmed_scope_digest != _compute_request_digest(
                    {"scope": (operation_caller_scope, *_build_asset_deletion_scope(asset_deletion_state))}
                ):
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "delete_plan_changed"}
                    )
                expected_file_identity_mapping = dict(asset_deletion_state.actual_file_entry_pairs)
                media_operation_items = list(_list_all_operation_items(media_runtime_service, database_access_session, media_operation_id))
                operation_item_index_lookup = {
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
            if asset_media_type is None or media_asset_name is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if asset_deletion_state.has_asset_directory:
                operation_stage_key = operation_stage_key or media_runtime_service.managed_media_paths.allocate_removal_stage_key(
                    media_operation_id
                )
                _update_operation_item(
                    media_runtime_service,
                    media_operation_id,
                    first_item_index,
                    operation_item_stage="staging",
                    operation_item_intent={"stage_key": operation_stage_key},
                )
                staged_media_record = media_deletion_storage.stage_asset_removal(
                    media_runtime_service.managed_media_paths,
                    asset_media_type,
                    media_asset_name,
                    media_operation_id,
                    expected_file_identity_mapping,
                    requested_stage_key=operation_stage_key,
                )
                _update_operation_item(media_runtime_service, media_operation_id, first_item_index, operation_item_stage="staged")

            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
                media_asset_record = get_asset_record(database_write_transaction.database_write_session, media_asset_id)
                if (
                    media_operation_record is None
                    or media_asset_record is None
                    or media_operation_record.media_operation_caller_scope != operation_caller_scope
                ):
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                if (
                    media_asset_record.asset_row_version != expected_asset_version
                    or media_asset_record.media_asset_name != media_asset_name
                    or media_asset_record.asset_media_type != asset_media_type
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                state_after_move = _read_asset_deletion_state(
                    media_runtime_service,
                    database_write_transaction.database_write_session,
                    media_asset_record,
                    exclude_operation_id=media_operation_id,
                )
                if state_after_move.asset_manifest_blockers:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT,
                        public_error_details={
                            "reason": "asset_delete_blocked",
                            "blockers": list(state_after_move.asset_manifest_blockers),
                        },
                    )
                planned_result_ids = tuple(
                    int(stored_field_value)
                    for stored_field_value in (media_operation_record.media_operation_receipt or {}).get("affected_result_ids", [])
                )
                if (
                    state_after_move.affected_result_ids != planned_result_ids
                    or state_after_move.referenced_result_records != asset_deletion_state.referenced_result_records
                ):
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "asset_references_changed"}
                    )
                current_file_rows = list(
                    database_write_transaction.database_write_session.scalars(
                        select(ManagedFileRecord)
                        .where(ManagedFileRecord.media_asset_id == media_asset_id)
                        .order_by(ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id)
                    )
                )
                current_file_identities_by_name = {
                    managed_file_record.managed_file_stored_filename: MediaFileIdentity.decode_file_identity(
                        managed_file_record.managed_file_registered_fingerprint
                    )
                    for managed_file_record in current_file_rows
                }
                if current_file_identities_by_name != {
                    asset_file_state.managed_stored_filename: asset_file_state.media_file_identity
                    for asset_file_state in asset_deletion_state.asset_file_states
                    if asset_file_state.media_file_identity is not None
                }:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT,
                        public_error_details={"reason": "managed_file_records_changed"},
                    )
                mark_source_deleted(database_write_transaction.database_write_session, media_asset_id)
                for managed_file_record in current_file_rows:
                    operation_item_index = operation_item_index_lookup.get(managed_file_record.managed_file_id)
                    if operation_item_index is None:
                        raise AstroPhotoError(
                            ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "delete_plan_changed"}
                        )
                    update_media_operation_item(
                        database_write_transaction.database_write_session, media_operation_id, operation_item_index, {"stage": "committed"}
                    )
                database_write_transaction.database_write_session.delete(media_asset_record)
                operation_receipt_record = dict(media_operation_record.media_operation_receipt or {})
                operation_receipt_record.update(
                    {"id": media_asset_id, "deleted": True, "managed_file_count": len(current_file_rows), "cleanup_pending": False}
                )
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {"status": "running", "phase": "cleaning", "processed": len(current_file_rows), "receipt": operation_receipt_record},
                )
                database_write_transaction.write_receipt_reference = {"resource_id": media_asset_id, "operation_id": media_operation_id}
                database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
            is_database_transaction_committed = True

            released_byte_count = 0
            has_pending_cleanup = False
            if staged_media_record is not None:
                try:
                    released_byte_count = media_deletion_storage.remove_staged_asset(
                        media_runtime_service.managed_media_paths, staged_media_record
                    )
                except Exception:
                    has_pending_cleanup = True
            _finish_management_operation(
                media_runtime_service,
                media_operation_id,
                media_operation_status="completed",
                operation_result_payload={
                    "id": media_asset_id,
                    "deleted": True,
                    "managed_file_count": len(current_file_rows),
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
                media_deletion_storage.restore_asset_removal(media_runtime_service.managed_media_paths, staged_media_record)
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
                    "stage": "delete",
                    "reason_code": str((caught_operation_failure.public_error_details or {}).get("reason", "delete_failed")),
                    "request_id": None,
                },
            )
    except Exception as caught_operation_failure:
        if staged_media_record is not None and not is_database_transaction_committed:
            try:
                media_deletion_storage.restore_asset_removal(media_runtime_service.managed_media_paths, staged_media_record)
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
                    "code": "delete_failed",
                    "stage": "delete",
                    "reason_code": type(caught_operation_failure).__name__,
                    "request_id": None,
                },
            )
