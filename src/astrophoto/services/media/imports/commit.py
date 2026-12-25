"""Imports commit for managed media."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    add_operation_items,
    create_media_operation,
    find_media_operation,
    find_media_operation_by_preview,
    get_media_operation,
    update_media_operation,
    update_media_operation_item,
)
from ....domain.operations import OperationCallerScope, OperationPhaseKind, OperationStatusKind
from ....schemas.media import AcceptedMediaOperation
from ..imports.models import _ImportEntrySnapshot, _ImportPlanSnapshot, _mark_plan_consumed
from ..imports.prepare import open_conversion_window
from ..imports.preview import _load_import_plan, check_import_plan_settings
from ..imports.publish import _BatchRecoveryRequiredError, _publish_image_batch, _publish_import_unit
from ..imports.uploads import _release_completed_uploads
from ..operations import _encode_fingerprint_json, _group_import_units, _is_queue_unavailable, _OperationCancelledError
from ..runner import MediaOperationControlState, MediaQueueFullError, MediaRunnerStoppedError
from ..runtime import MediaLibraryService


def _allocate_image_stage_keys(
    media_runtime_service: MediaLibraryService, media_operation_id: int, import_plan_snapshot: _ImportPlanSnapshot
) -> dict[int, str]:
    """Allocate durable per-unit stage keys for a new image operation.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
    """
    if (
        import_plan_snapshot.media_import_request.imported_media_type != "image"
        or import_plan_snapshot.append_target_id is not None
    ):
        return {}
    return {
        import_entry_snapshot.import_unit_index: media_runtime_service.managed_media_paths.allocate_asset_stage_key(
            media_operation_id, import_entry_snapshot.import_unit_index
        )
        for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots
    }


def commit_import_plan(
    media_runtime_service: MediaLibraryService,
    import_preview_id: str,
    operation_retry_key: str,
    *,
    operation_caller_scope: OperationCallerScope = "workbench",
    operation_scheduled_callback: Callable[[Future[None]], None] | None = None,
) -> AcceptedMediaOperation:
    """Create or reactivate one owned import operation and schedule its worker job.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_preview_id: Identifier of a live import preview.
        operation_retry_key: Idempotency key for the submitted import operation.
        operation_caller_scope: Caller scope that owns the preview or operation.
        operation_scheduled_callback: Callback receiving the scheduled operation future.
    """
    with media_runtime_service._media_state_lock:
        with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
            matching_operation_record = find_media_operation(
                database_read_session,
                media_operation_kind="import",
                operation_caller_scope=operation_caller_scope,
                operation_idempotency_key=operation_retry_key,
            )
            if matching_operation_record is not None and matching_operation_record.media_operation_preview_id != import_preview_id:
                raise AstroPhotoError(
                    ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "idempotency_key_conflict"}
                )
            matching_operation_record = matching_operation_record or find_media_operation_by_preview(
                database_read_session, operation_caller_scope, import_preview_id
            )
            if matching_operation_record is not None and (
                not _is_queue_unavailable(matching_operation_record)
                or (matching_operation_record.media_operation_receipt or {}).get("pending_retry")
            ):
                return AcceptedMediaOperation(
                    media_operation_identifier=matching_operation_record.media_operation_id,
                    media_operation_kind="import",
                    operation_status_kind=matching_operation_record.media_operation_status,
                )
        import_plan_snapshot = _load_import_plan(media_runtime_service, import_preview_id)
        if import_plan_snapshot.operation_caller_scope != operation_caller_scope:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if import_plan_snapshot.media_import_request.import_retry_target is not None:
            raise AstroPhotoError(
                ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_plan_requires_retry"}
            )
        if import_plan_snapshot.import_blocker_codes or not import_plan_snapshot.import_entry_snapshots:
            raise AstroPhotoError(
                ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "import_plan_not_ready"}
            )
        check_import_plan_settings(import_plan_snapshot, media_runtime_service.media_runtime_settings)
        recorded_plan_digest = _compute_plan_digest(import_plan_snapshot)
        should_submit_job = False
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            matching_operation_record = find_media_operation_by_preview(
                database_write_transaction.database_write_session, operation_caller_scope, import_preview_id
            )
            if matching_operation_record is not None:
                media_operation_id = matching_operation_record.media_operation_id
                if not _is_queue_unavailable(matching_operation_record) or (matching_operation_record.media_operation_receipt or {}).get(
                    "pending_retry"
                ):
                    return AcceptedMediaOperation(
                        media_operation_identifier=media_operation_id,
                        media_operation_kind="import",
                        operation_status_kind=matching_operation_record.media_operation_status,
                    )
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {"status": "queued", "phase": "queued", "error": None},
                )
                operation_stage_keys_by_unit = {
                    import_unit_index: operation_work_items[0].media_operation_item_intent["asset_stage_key"]
                    for import_unit_index, operation_work_items in _group_import_units(
                        database_write_transaction.database_write_session, media_operation_id
                    ).items()
                    if (operation_work_items[0].media_operation_item_intent or {}).get("asset_stage_key")
                }
                should_submit_job = True
            else:
                if import_plan_snapshot.consumed_operation_id is not None:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "plan_already_consumed"}
                    )
                media_operation_record = create_media_operation(
                    database_write_transaction.database_write_session,
                    MediaOperationInput(
                        media_operation_kind="import",
                        media_operation_caller_scope=operation_caller_scope,
                        media_operation_idempotency_key=operation_retry_key,
                        media_operation_request_digest=recorded_plan_digest,
                        preview_resource_id=import_preview_id,
                        target_asset_id=import_plan_snapshot.append_target_id,
                        total_item_count=len(import_plan_snapshot.import_entry_snapshots),
                        media_operation_status="queued",
                        media_operation_phase="queued",
                        media_operation_receipt={
                            "planned_asset_count": 0
                            if import_plan_snapshot.append_target_id is not None
                            else len(
                                {
                                    import_entry_snapshot.import_unit_index
                                    for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots
                                }
                            ),
                            "append": import_plan_snapshot.append_target_id is not None,
                            "request_metadata": import_plan_snapshot.media_import_request.model_dump(
                                mode="json", by_alias=True, exclude_unset=True, exclude={"source"}
                            ),
                            "equipment_basis": import_plan_snapshot.equipment_basis_snapshot.model_dump(
                                mode="json", exclude_unset=True, by_alias=True
                            )
                            if import_plan_snapshot.equipment_basis_snapshot
                            else None,
                            "origin": import_plan_snapshot.asset_import_origin,
                            **(
                                {
                                    "append_result": {
                                        "asset_id": import_plan_snapshot.append_target_id,
                                        "added_count": None,
                                        "file_count": None,
                                        "row_version": None,
                                    }
                                }
                                if import_plan_snapshot.append_target_id is not None
                                else {}
                            ),
                        },
                    ),
                )
                operation_stage_keys_by_unit = _allocate_image_stage_keys(
                    media_runtime_service, media_operation_record.media_operation_id, import_plan_snapshot
                )
                add_operation_items(
                    database_write_transaction.database_write_session,
                    media_operation_record.media_operation_id,
                    [
                        MediaOperationItemInput(
                            operation_item_index=import_entry_snapshot.plan_item_index,
                            operation_unit_index=import_entry_snapshot.import_unit_index,
                            operation_stage_name="queued",
                            operation_intent_record={
                                **(
                                    {"asset_stage_key": operation_stage_keys_by_unit[import_entry_snapshot.import_unit_index]}
                                    if operation_stage_keys_by_unit
                                    else {}
                                ),
                                "source_index": import_entry_snapshot.input_source_index,
                                "asset_name": import_entry_snapshot.target_asset_name,
                                "stored_filename": import_entry_snapshot.stored_file_name,
                                "media_type": import_plan_snapshot.media_import_request.imported_media_type,
                                "source_fingerprint": _encode_fingerprint_json(import_entry_snapshot.source_file_fingerprint),
                                "source_asset_id": import_entry_snapshot.source_asset_id,
                                "source_file_id": import_entry_snapshot.source_file_id,
                                "source_row_version": import_entry_snapshot.source_row_version,
                                "upload_key": f"runtime/staging/uploads/{import_entry_snapshot.browser_upload_id}.upload"
                                if import_entry_snapshot.browser_upload_id
                                else None,
                                "equipment_basis": import_plan_snapshot.equipment_basis_snapshot.model_dump(
                                    mode="json", exclude_unset=True, by_alias=True
                                )
                                if import_plan_snapshot.equipment_basis_snapshot
                                else None,
                            },
                        )
                        for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots
                    ],
                )
                database_write_transaction.write_receipt_reference = {"operation_id": media_operation_record.media_operation_id}
                media_operation_id = media_operation_record.media_operation_id
                should_submit_job = True
        media_runtime_service._import_plans_by_id[import_preview_id] = _mark_plan_consumed(import_plan_snapshot, media_operation_id)
    if should_submit_job:
        try:
            media_operation_job = media_runtime_service.media_operation_runner.submit_media_operation(
                media_operation_id,
                lambda operation_control_state: _run_import_operation(
                    media_runtime_service, media_operation_id, import_plan_snapshot, operation_control_state, operation_stage_keys_by_unit
                ),
            )
        except (MediaQueueFullError, MediaRunnerStoppedError):
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {
                        "status": "blocked",
                        "phase": "finished",
                        "error": {
                            "code": "operation_queue_unavailable",
                            "stage": "queue",
                            "reason_code": "operation_queue_unavailable",
                            "request_id": None,
                        },
                    },
                )
            return AcceptedMediaOperation(
                media_operation_identifier=media_operation_id,
                media_operation_kind="import",
                operation_status_kind="blocked",
            )
        if operation_scheduled_callback:
            operation_scheduled_callback(media_operation_job)
    return AcceptedMediaOperation(
        media_operation_identifier=media_operation_id,
        media_operation_kind="import",
        operation_status_kind="queued",
    )


def _run_import_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_plan_snapshot: _ImportPlanSnapshot,
    operation_control_state: MediaOperationControlState,
    operation_stage_keys_by_unit: dict[int, str],
) -> None:
    """Execute publication and failure accounting for one admitted import operation.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        operation_control_state: Shared cancellation and stop state for worker execution.
        operation_stage_keys_by_unit: Allocated stage keys indexed by unit.
    """
    with media_runtime_service.media_operation_runner.acquire_library_binding() as preview_retry_binding:
        if preview_retry_binding.library_instance_identifier != media_runtime_service.database_transaction_manager.library_instance_id:
            return
        # A cancellation can commit before the runner registers this job.
        with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
            media_operation_record = get_media_operation(database_read_session, media_operation_id)
            if media_operation_record is None:
                return
            if media_operation_record.is_cancellation_requested:
                operation_control_state.operation_cancel_event.set()
        import_entries_by_unit: dict[int, list[_ImportEntrySnapshot]] = {}
        for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots:
            import_entries_by_unit.setdefault(import_entry_snapshot.import_unit_index, []).append(import_entry_snapshot)
        created_asset_count = 0
        failed_unit_count = 0
        prefetch_import_entries = (
            ()
            if (
                import_plan_snapshot.media_import_request.imported_media_type == "sequence"
                and import_plan_snapshot.append_target_id is None
            )
            else import_plan_snapshot.import_entry_snapshots
        )
        with open_conversion_window(
            media_runtime_service,
            prefetch_import_entries,
            operation_control_state,
            media_runtime_settings=import_plan_snapshot.runtime_media_settings,
        ) as take_conversion_callback:
            active_import_units = list(import_entries_by_unit.items())
            if (
                import_plan_snapshot.media_import_request.imported_media_type == "image"
                and import_plan_snapshot.append_target_id is None
            ):
                checkpoint_batch_count = max(1, media_runtime_service.media_runtime_settings.import_checkpoint_files)
                for page_start_index in range(0, len(active_import_units), checkpoint_batch_count):
                    batch_import_units = active_import_units[page_start_index : page_start_index + checkpoint_batch_count]
                    if operation_control_state.is_stop_requested:
                        _finish_import_operation(
                            media_runtime_service, media_operation_id, media_operation_status="cancelled", media_operation_phase="finished"
                        )
                        return
                    # Keep known item failures even if cancellation interrupts the batch.
                    unit_failures_by_index: dict[int, tuple[Exception, OperationPhaseKind]] = {}
                    is_operation_cancelled = False
                    try:
                        created_asset_count += _publish_image_batch(
                            media_runtime_service,
                            media_operation_id,
                            import_plan_snapshot,
                            [unit_member_entries for _, unit_member_entries in batch_import_units],
                            operation_control_state,
                            take_conversion_callback,
                            unit_failures_by_index,
                            operation_stage_keys_by_unit,
                        )
                    except _BatchRecoveryRequiredError:
                        raise
                    except _OperationCancelledError:
                        is_operation_cancelled = True
                    except Exception as raised_operation_error:
                        if (
                            isinstance(raised_operation_error, AstroPhotoError)
                            and raised_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
                        ):
                            return
                        for import_unit_index, unit_member_entries in batch_import_units:
                            if import_unit_index not in unit_failures_by_index:
                                failed_unit_count += 1
                                _record_import_unit_failure(
                                    media_runtime_service, media_operation_id, unit_member_entries, raised_operation_error
                                )
                    for import_unit_index, (operation_error_payload, media_operation_phase) in unit_failures_by_index.items():
                        failed_unit_count += 1
                        _record_import_unit_failure(
                            media_runtime_service,
                            media_operation_id,
                            import_entries_by_unit[import_unit_index],
                            operation_error_payload,
                            media_operation_phase=media_operation_phase,
                        )
                    if is_operation_cancelled or operation_control_state.is_stop_requested:
                        _finish_import_operation(
                            media_runtime_service, media_operation_id, media_operation_status="cancelled", media_operation_phase="finished"
                        )
                        return
            else:
                for _, unit_member_entries in active_import_units:
                    if operation_control_state.is_stop_requested:
                        _finish_import_operation(
                            media_runtime_service, media_operation_id, media_operation_status="cancelled", media_operation_phase="finished"
                        )
                        return

                    try:
                        _publish_import_unit(
                            media_runtime_service,
                            media_operation_id,
                            import_plan_snapshot,
                            unit_member_entries,
                            operation_control_state,
                            take_conversion_callback,
                        )
                    except _OperationCancelledError:
                        _finish_import_operation(
                            media_runtime_service, media_operation_id, media_operation_status="cancelled", media_operation_phase="finished"
                        )
                        return
                    except AstroPhotoError as raised_operation_error:
                        if raised_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED:
                            return
                        failed_unit_count += 1
                        _record_import_unit_failure(media_runtime_service, media_operation_id, unit_member_entries, raised_operation_error)
                        continue
                    except Exception as raised_operation_error:
                        failed_unit_count += 1
                        _record_import_unit_failure(media_runtime_service, media_operation_id, unit_member_entries, raised_operation_error)
                        continue
                    created_asset_count += 1
                    if operation_control_state.is_stop_requested:
                        _finish_import_operation(
                            media_runtime_service, media_operation_id, media_operation_status="cancelled", media_operation_phase="finished"
                        )
                        return
        media_operation_status: OperationStatusKind = "completed" if not failed_unit_count else "partial" if created_asset_count else "failed"
        _finish_import_operation(
            media_runtime_service, media_operation_id, media_operation_status=media_operation_status, media_operation_phase="finished"
        )


def _record_import_unit_failure(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_entry_snapshots: list[_ImportEntrySnapshot],
    raised_operation_error: BaseException,
    *,
    media_operation_phase: OperationPhaseKind | None = None,
) -> None:
    """Persist retryable failure details for every member of an import unit.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
        raised_operation_error: Exception raised by the wrapped operation.
        media_operation_phase: Durable operation phase to persist or inspect.
    """
    operation_error_code = (
        "insufficient_space"
        if isinstance(raised_operation_error, OSError) and getattr(raised_operation_error, "winerror", None) == 112
        else "import_failed"
    )
    diagnostic_request_id = None
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if media_operation_record is None:
            return
        for import_entry_snapshot in import_entry_snapshots:
            update_media_operation_item(
                database_write_transaction.database_write_session,
                media_operation_id,
                import_entry_snapshot.plan_item_index,
                {
                    "stage": "failed",
                    "error": {
                        "code": operation_error_code,
                        "stage": media_operation_phase or media_operation_record.media_operation_phase,
                        "reason_code": operation_error_code,
                        "request_id": diagnostic_request_id,
                        "retryable": True,
                    },
                },
            )


def _finish_import_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    *,
    media_operation_status: OperationStatusKind,
    media_operation_phase: OperationPhaseKind,
) -> None:
    """Finalize an operation receipt and release consumed plans and completed uploads.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        media_operation_status: Durable operation status to persist or inspect.
        media_operation_phase: Durable operation phase to persist or inspect.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if media_operation_record is None:
            return
        media_operation_receipt = dict(media_operation_record.media_operation_receipt or {})
        import_unit_groups_by_index = _group_import_units(database_write_transaction.database_write_session, media_operation_id)
        browser_upload_ids: set[str] = set()
        created_unit_receipts: list[dict[str, object]] = []
        failed_unit_receipts: list[dict[str, object]] = []
        remaining_unit_indices: list[int] = []
        for import_unit_index, operation_work_items in sorted(import_unit_groups_by_index.items()):
            for operation_work_item in operation_work_items:
                upload_mapping_key = (operation_work_item.media_operation_item_intent or {}).get("upload_key")
                if upload_mapping_key:
                    browser_upload_ids.add(Path(upload_mapping_key).stem)
            succeeded_operation_record = next(
                (
                    operation_work_item
                    for operation_work_item in operation_work_items
                    if operation_work_item.operation_item_receipt and operation_work_item.operation_item_receipt.get("asset_id")
                ),
                None,
            )
            failed_operation_item = next(
                (operation_work_item for operation_work_item in operation_work_items if operation_work_item.media_operation_item_error),
                None,
            )
            if succeeded_operation_record is not None:
                created_unit_receipts.append({"unit_index": import_unit_index, **(succeeded_operation_record.operation_item_receipt or {})})
            elif failed_operation_item is not None:
                operation_error_payload = failed_operation_item.media_operation_item_error or {}
                failed_unit_receipts.append(
                    {
                        "unit_index": import_unit_index,
                        "source_index": (failed_operation_item.media_operation_item_intent or {}).get("source_index"),
                        "code": operation_error_payload.get("code", "operation_failed"),
                        "stage": operation_error_payload.get("stage", failed_operation_item.media_operation_item_stage),
                        "reason_code": operation_error_payload.get("reason_code", "operation_failed"),
                        "request_id": operation_error_payload.get("request_id"),
                        "retryable": bool(operation_error_payload.get("retryable", False)),
                    }
                )
            else:
                if media_operation_status == "cancelled" and not media_operation_record.is_cleanup_pending:
                    for operation_work_item in operation_work_items:
                        if operation_work_item.operation_item_receipt and "fingerprint" in operation_work_item.operation_item_receipt:
                            operation_work_item.operation_item_receipt = None
                remaining_unit_indices.append(import_unit_index)
        planned_image_records = 0 if media_operation_receipt.get("append") else len(import_unit_groups_by_index)
        media_operation_receipt.update(
            {
                "planned_asset_count": planned_image_records,
                "created": created_unit_receipts,
                "failed": failed_unit_receipts,
                "remaining": remaining_unit_indices,
            }
        )
        media_operation_receipt["created_count"] = len(created_unit_receipts)
        media_operation_receipt["failed_count"] = len(failed_unit_receipts)
        media_operation_receipt["remaining_count"] = len(remaining_unit_indices)
        if media_operation_status not in ("cancelled", "unconfirmed"):
            media_operation_status = (
                "completed"
                if not remaining_unit_indices and not failed_unit_receipts
                else "partial"
                if created_unit_receipts
                else "failed"
                if failed_unit_receipts
                else "blocked"
            )
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {
                "status": media_operation_status,
                "phase": media_operation_phase,
                "processed": media_operation_record.processed_item_count,
                "receipt": media_operation_receipt,
            },
        )
    if media_operation_status == "completed":
        _release_completed_uploads(media_runtime_service, media_operation_id, browser_upload_ids)


def _compute_plan_digest(import_plan_snapshot: _ImportPlanSnapshot) -> str:
    """Compute the canonical digest that binds an operation to its preview plan.

    Args:
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
    """
    operation_field_values = {
        "preview_id": import_plan_snapshot.import_preview_id,
        "media_type": import_plan_snapshot.media_import_request.imported_media_type,
        "entries": [
            {
                "source_index": import_entry_snapshot.input_source_index,
                "unit_index": import_entry_snapshot.import_unit_index,
                "name": import_entry_snapshot.source_file_name,
                "fingerprint": _encode_fingerprint_json(import_entry_snapshot.source_file_fingerprint),
                "asset_name": import_entry_snapshot.target_asset_name,
                "stored_filename": import_entry_snapshot.stored_file_name,
            }
            for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots
        ],
    }
    serialized_plan_json = json.dumps(operation_field_values, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized_plan_json.encode("utf-8")).hexdigest()
