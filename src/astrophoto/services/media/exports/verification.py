"""Exports verification for managed media."""

from __future__ import annotations

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.repositories.media_operations import get_media_operation, update_media_operation, update_media_operation_item
from ....domain.operations import OperationCallerScope
from ....schemas.media import AcceptedMediaOperation, ExportVerificationRequestInput
from ....storage.media import MediaFileIdentity
from ....storage.media import reading as media_file_reading
from ..exports.export import _assert_export_target, _get_export_target
from ..operations import _finish_management_operation, _list_all_operation_items
from ..recovery.snapshots import _read_operation_item_snapshot
from ..runner import MediaOperationControlState, MediaQueueFullError, MediaRunnerStoppedError
from ..runtime import MediaLibraryService


def verify_export_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    operation_request_payload: ExportVerificationRequestInput,
    *,
    operation_caller_scope: OperationCallerScope = "workbench",
) -> AcceptedMediaOperation:
    """Queue verification for an unconfirmed published export.

    Args:
        media_runtime_service: Runtime owning the export operation and destination state.
        media_operation_id: Export operation whose published output must be verified.
        operation_request_payload: Freshly authorized destination token.
        operation_caller_scope: Caller scope authorized to verify the operation.

    Returns:
        Accepted verification or idempotent operation status.

    Raises:
        AstroPhotoError: If the operation is not an unconfirmed export or cannot be verified.
    """
    operation_target_value = _get_export_target(
        media_runtime_service, operation_request_payload.export_destination_path, operation_caller_scope
    )
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if (
            media_operation_record is None
            or media_operation_record.media_operation_kind != "export"
            or media_operation_record.media_operation_caller_scope != operation_caller_scope
        ):
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if media_operation_record.media_operation_status == "completed":
            return AcceptedMediaOperation(
                media_operation_identifier=media_operation_record.media_operation_id,
                media_operation_kind="export",
                operation_status_kind="completed",
            )
        if media_operation_record.media_operation_status in ("queued", "running"):
            if media_operation_record.media_operation_phase == "verifying":
                return AcceptedMediaOperation(
                    media_operation_identifier=media_operation_record.media_operation_id,
                    media_operation_kind="export",
                    operation_status_kind=media_operation_record.media_operation_status,
                )
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "export_still_running"})
        if media_operation_record.media_operation_status != "unconfirmed":
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "export_not_verifiable"})
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {"status": "queued", "phase": "verifying", "cancel_requested": False, "error": None},
        )
    with media_runtime_service._media_state_lock:
        media_runtime_service._export_targets_by_operation[media_operation_id] = operation_target_value
    try:
        media_runtime_service.media_operation_runner.submit_media_operation(
            media_operation_id,
            lambda operation_control_handle: _run_export_verification(
                media_runtime_service, media_operation_id, operation_caller_scope, operation_control_handle
            ),
        )
    except (MediaQueueFullError, MediaRunnerStoppedError, ValueError):
        with media_runtime_service._media_state_lock:
            media_runtime_service._export_targets_by_operation.pop(media_operation_id, None)
        _finish_management_operation(
            media_runtime_service,
            media_operation_id,
            media_operation_status="unconfirmed",
            operation_result_payload=None,
            operation_error_payload={
                "code": "export_verification_unavailable",
                "stage": "verification_queue",
                "reason_code": "verification_queue_unavailable",
                "request_id": None,
            },
        )
        return AcceptedMediaOperation(
            media_operation_identifier=media_operation_id,
            media_operation_kind="export",
            operation_status_kind="unconfirmed",
        )
    else:
        with media_runtime_service._media_state_lock:
            media_runtime_service._export_targets_by_token.pop(operation_request_payload.export_destination_path, None)
    return AcceptedMediaOperation(
        media_operation_identifier=media_operation_id,
        media_operation_kind="export",
        operation_status_kind="queued",
    )


def _run_export_verification(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    operation_caller_scope: OperationCallerScope,
    operation_control_handle: MediaOperationControlState,
) -> None:
    """Verify every published export file against the operation's recorded identities.

    Args:
        media_runtime_service: Runtime owning the operation database and export storage.
        media_operation_id: Durable export operation being verified.
        operation_caller_scope: Caller scope that owns the operation.
        operation_control_handle: Cancellation and shutdown signals for the worker.
    """
    try:
        with media_runtime_service.media_operation_runner.acquire_library_binding() as storage_service_binding:
            if (
                storage_service_binding.library_instance_identifier
                != media_runtime_service.database_transaction_manager.library_instance_id
            ):
                _finish_management_operation(
                    media_runtime_service,
                    media_operation_id,
                    media_operation_status="unconfirmed",
                    operation_result_payload=None,
                    operation_error_payload={
                        "code": "export_verification_unavailable",
                        "stage": "verification",
                        "reason_code": "storage_instance_changed",
                        "request_id": None,
                    },
                )
                return
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                update_media_operation(
                    database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "verifying"}
                )
            with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
                media_operation_record = get_media_operation(database_access_session, media_operation_id)
                if (
                    media_operation_record is None
                    or media_operation_record.media_operation_kind != "export"
                    or media_operation_record.media_operation_caller_scope != operation_caller_scope
                ):
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                operation_item_records = [
                    _read_operation_item_snapshot(operation_item_record)
                    for operation_item_record in _list_all_operation_items(
                        media_runtime_service, database_access_session, media_operation_id
                    )
                ]
                operation_receipt_record = dict(media_operation_record.media_operation_receipt or {})
                export_output_name = operation_receipt_record.get("output_name")
                target_asset_id = media_operation_record.target_asset_id
                expected_operation_count = media_operation_record.total_item_count
                with media_runtime_service._media_state_lock:
                    operation_target_value = media_runtime_service._export_targets_by_operation.get(media_operation_id)
            if operation_target_value is None or operation_target_value.operation_caller_scope != operation_caller_scope:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            expected_file_identity_mapping: dict[str, MediaFileIdentity] = {}
            for operation_item_record in operation_item_records:
                # Publication renames the staged directory. Only the copied files' identities survive that move.
                export_output_target = operation_item_record.operation_result_payload or {}
                exported_file_name = export_output_target.get("output_name")
                media_file_identity = export_output_target.get("output_identity")
                if (
                    operation_item_record.operation_item_stage != "committed"
                    or not isinstance(exported_file_name, str)
                    or exported_file_name != (operation_item_record.operation_item_intent or {}).get("stored_filename")
                    or not isinstance(media_file_identity, dict)
                    or export_output_target.get("size_bytes") != media_file_identity.get("size_bytes")
                ):
                    break
                expected_file_identity_mapping[exported_file_name] = MediaFileIdentity.decode_file_identity(media_file_identity)
            if (
                not isinstance(export_output_name, str)
                or not expected_operation_count
                or len(operation_item_records) != expected_operation_count
                or len(expected_file_identity_mapping) != expected_operation_count
            ):
                _finish_management_operation(
                    media_runtime_service,
                    media_operation_id,
                    media_operation_status="unconfirmed",
                    operation_result_payload=None,
                    operation_error_payload={
                        "code": "export_manifest_unavailable",
                        "stage": "verification",
                        "reason_code": "operation_manifest_incomplete",
                        "request_id": None,
                    },
                )
                return
            if operation_control_handle.is_stop_requested:
                _finish_management_operation(
                    media_runtime_service,
                    media_operation_id,
                    media_operation_status="unconfirmed",
                    operation_result_payload=None,
                    operation_error_payload={
                        "code": "export_verification_cancelled",
                        "stage": "verification",
                        "reason_code": "verification_cancelled",
                        "request_id": None,
                    },
                )
                return
            _assert_export_target(media_runtime_service, operation_target_value)
            verified_byte_count = media_file_reading.verify_export_directory(
                media_runtime_service.managed_media_paths,
                operation_target_value.export_target_dir,
                export_output_name,
                expected_file_identity_mapping,
            )
            _assert_export_target(media_runtime_service, operation_target_value)
            if operation_control_handle.is_stop_requested:
                _finish_management_operation(
                    media_runtime_service,
                    media_operation_id,
                    media_operation_status="unconfirmed",
                    operation_result_payload=None,
                    operation_error_payload={
                        "code": "export_verification_cancelled",
                        "stage": "verification",
                        "reason_code": "verification_cancelled",
                        "request_id": None,
                    },
                )
                return
            if verified_byte_count is None:
                _finish_management_operation(
                    media_runtime_service,
                    media_operation_id,
                    media_operation_status="unconfirmed",
                    operation_result_payload=None,
                    operation_error_payload={
                        "code": "export_output_not_verified",
                        "stage": "verification",
                        "reason_code": "export_manifest_mismatch",
                        "request_id": None,
                    },
                )
                return
            operation_result_payload = {
                "asset_id": target_asset_id or int(operation_receipt_record.get("asset_id", 0)),
                "file_count": len(expected_file_identity_mapping),
                "copied_count": len(expected_file_identity_mapping),
                "verified_bytes": verified_byte_count,
                "output_name": export_output_name,
            }
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                current_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
                if (
                    current_operation_record is None
                    or current_operation_record.media_operation_status != "running"
                    or current_operation_record.media_operation_phase != "verifying"
                ):
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT,
                        public_error_details={"reason": "export_verification_state_changed"},
                    )
                for operation_item_record in operation_item_records:
                    operation_item_receipt = {**(operation_item_record.operation_result_payload or {}), "verified_after_restart": True}
                    update_media_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        operation_item_record.operation_item_index,
                        {"stage": "committed", "result": operation_item_receipt},
                    )
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {
                        "status": "completed",
                        "phase": "finished",
                        "processed": len(operation_item_records),
                        "receipt": {**(current_operation_record.media_operation_receipt or {}), **operation_result_payload},
                        "cleanup_pending": False,
                        "error": None,
                    },
                )
    except AstroPhotoError as caught_operation_failure:
        _finish_management_operation(
            media_runtime_service,
            media_operation_id,
            media_operation_status="unconfirmed",
            operation_result_payload=None,
            operation_error_payload={
                        "code": caught_operation_failure.application_error_code.value,
                "stage": "verification",
                        "reason_code": str(
                            (caught_operation_failure.public_error_details or {}).get("reason", "export_verification_failed")
                        ),
                "request_id": None,
            },
        )
    except Exception as caught_operation_failure:
        _finish_management_operation(
            media_runtime_service,
            media_operation_id,
            media_operation_status="unconfirmed",
            operation_result_payload=None,
            operation_error_payload={
                "code": "export_verification_failed",
                "stage": "verification",
                "reason_code": type(caught_operation_failure).__name__,
                "request_id": None,
            },
        )
    finally:
        with media_runtime_service._media_state_lock:
            media_runtime_service._export_targets_by_operation.pop(media_operation_id, None)
