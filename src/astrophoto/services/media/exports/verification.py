"""Reconcile a published export against its persisted copy receipts."""

from __future__ import annotations

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.repositories.media_operations import get_media_operation, update_media_operation, update_media_operation_item
from ....domain.operations import OperationCallerScope
from ....schemas.media import AcceptedMediaOperation, ExportVerificationRequestInput
from ....storage.media import MediaFileIdentity
from ....storage.media import reading as media_file_reading
from ..operations import _finish_management_operation
from ..recovery.snapshots import _load_operation_item_snapshots
from ..runner import MediaOperationControlState, MediaQueueFullError, MediaRunnerStoppedError
from ..runtime import MediaLibraryService
from .export import _assert_export_target, _get_export_target, _load_owned_export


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
    authorized_export_directory = _get_export_target(
        media_runtime_service, operation_request_payload.export_authorization_token, operation_caller_scope
    )
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = _load_owned_export(
            database_write_transaction.database_write_session, media_operation_id, operation_caller_scope
        )
        export_operation_status = media_operation_record.media_operation_status
        if export_operation_status in ("queued", "running", "completed"):
            if export_operation_status != "completed" and media_operation_record.media_operation_phase != "verifying":
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "export_still_running"})
            return AcceptedMediaOperation(
                media_operation_identifier=media_operation_record.media_operation_id,
                media_operation_kind="export",
                operation_status_kind=export_operation_status,
            )
        if export_operation_status != "unconfirmed":
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "export_not_verifiable"})
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {"status": "queued", "phase": "verifying", "cancel_requested": False, "error": None},
        )
    with media_runtime_service._media_state_lock:
        media_runtime_service._export_targets_by_operation[media_operation_id] = authorized_export_directory
    try:
        media_runtime_service.media_operation_runner.submit_media_operation(
            media_operation_id,
            lambda operation_control_state: _run_export_verification(
                media_runtime_service, media_operation_id, operation_caller_scope, operation_control_state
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
            media_runtime_service._export_targets_by_token.pop(operation_request_payload.export_authorization_token, None)
    return AcceptedMediaOperation(
        media_operation_identifier=media_operation_id,
        media_operation_kind="export",
        operation_status_kind="queued",
    )


def _run_export_verification(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    operation_caller_scope: OperationCallerScope,
    operation_control_state: MediaOperationControlState,
) -> None:
    """Verify every published export file against the operation's recorded identities.

    Args:
        media_runtime_service: Runtime owning the operation database and export storage.
        media_operation_id: Durable export operation being verified.
        operation_caller_scope: Caller scope that owns the operation.
        operation_control_state: Cancellation and shutdown signals for the worker.
    """

    def record_unconfirmed_verification(verification_error_code: str, failure_reason_code: str) -> None:
        """Record the failed verification without replacing the published export receipt.

        Args:
            verification_error_code: Error exposed by the verification worker.
            failure_reason_code: Specific reason that prevented confirmation.
        """
        _finish_management_operation(
            media_runtime_service,
            media_operation_id,
            media_operation_status="unconfirmed",
            operation_result_payload=None,
            operation_error_payload={
                "code": verification_error_code,
                "stage": "verification",
                "reason_code": failure_reason_code,
                "request_id": None,
            },
        )

    try:
        with media_runtime_service.media_operation_runner.acquire_library_binding() as storage_service_binding:
            if (
                storage_service_binding.library_instance_identifier
                != media_runtime_service.database_transaction_manager.library_instance_id
            ):
                record_unconfirmed_verification("export_verification_unavailable", "storage_instance_changed")
                return
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                update_media_operation(
                    database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "verifying"}
                )
            with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
                media_operation_record = _load_owned_export(database_access_session, media_operation_id, operation_caller_scope)
                export_item_snapshots = _load_operation_item_snapshots(media_runtime_service, database_access_session, media_operation_id)
                export_receipt_fields = dict(media_operation_record.media_operation_receipt or {})
                output_directory_name = export_receipt_fields.get("output_name")
                target_asset_id = media_operation_record.target_asset_id
                expected_file_count = media_operation_record.total_item_count
                with media_runtime_service._media_state_lock:
                    authorized_export_directory = media_runtime_service._export_targets_by_operation.get(media_operation_id)
            if authorized_export_directory is None or authorized_export_directory.operation_caller_scope != operation_caller_scope:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            copied_identities_by_name: dict[str, MediaFileIdentity] = {}
            for export_item_snapshot in export_item_snapshots:
                # Publication renames the staged directory. Only the copied files' identities survive that move.
                file_copy_receipt = export_item_snapshot.operation_result_payload or {}
                exported_file_name = file_copy_receipt.get("output_name")
                encoded_output_identity = file_copy_receipt.get("output_identity")
                expected_output_name = (export_item_snapshot.operation_item_intent or {}).get("stored_filename")
                if (
                    export_item_snapshot.operation_item_stage != "committed"
                    or not isinstance(exported_file_name, str)
                    or exported_file_name != expected_output_name
                    or not isinstance(encoded_output_identity, dict)
                    or file_copy_receipt.get("size_bytes") != encoded_output_identity.get("size_bytes")
                ):
                    break
                copied_identities_by_name[exported_file_name] = MediaFileIdentity.decode_file_identity(encoded_output_identity)
            if (
                not isinstance(output_directory_name, str)
                or not expected_file_count
                or len(export_item_snapshots) != expected_file_count
                or len(copied_identities_by_name) != expected_file_count
            ):
                record_unconfirmed_verification("export_manifest_unavailable", "operation_manifest_incomplete")
                return
            if operation_control_state.is_stop_requested:
                record_unconfirmed_verification("export_verification_cancelled", "verification_cancelled")
                return
            _assert_export_target(authorized_export_directory)
            verified_byte_count = media_file_reading.verify_export_directory(
                media_runtime_service.managed_media_paths,
                authorized_export_directory.export_target_dir,
                output_directory_name,
                copied_identities_by_name,
            )
            _assert_export_target(authorized_export_directory)
            if operation_control_state.is_stop_requested:
                record_unconfirmed_verification("export_verification_cancelled", "verification_cancelled")
                return
            if verified_byte_count is None:
                record_unconfirmed_verification("export_output_not_verified", "export_manifest_mismatch")
                return
            verified_export_receipt = {
                "asset_id": target_asset_id or int(export_receipt_fields.get("asset_id", 0)),
                "file_count": expected_file_count,
                "copied_count": expected_file_count,
                "verified_bytes": verified_byte_count,
                "output_name": output_directory_name,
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
                for export_item_snapshot in export_item_snapshots:
                    verified_file_receipt = {**(export_item_snapshot.operation_result_payload or {}), "verified_after_restart": True}
                    update_media_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        export_item_snapshot.operation_item_index,
                        {"stage": "committed", "result": verified_file_receipt},
                    )
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {
                        "status": "completed",
                        "phase": "finished",
                        "processed": expected_file_count,
                        "receipt": {**(current_operation_record.media_operation_receipt or {}), **verified_export_receipt},
                        "cleanup_pending": False,
                        "error": None,
                    },
                )
    except AstroPhotoError as caught_operation_failure:
        record_unconfirmed_verification(
            caught_operation_failure.application_error_code.value,
            str((caught_operation_failure.public_error_details or {}).get("reason", "export_verification_failed")),
        )
    except Exception as caught_operation_failure:
        record_unconfirmed_verification("export_verification_failed", type(caught_operation_failure).__name__)
    finally:
        with media_runtime_service._media_state_lock:
            media_runtime_service._export_targets_by_operation.pop(media_operation_id, None)
