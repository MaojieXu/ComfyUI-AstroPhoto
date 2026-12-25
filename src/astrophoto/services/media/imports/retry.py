"""Imports retry for managed media."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from itertools import chain

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.repositories.media_operations import get_media_operation, update_media_operation, update_media_operation_item
from ....domain.operations import OperationCallerScope
from ....schemas.media import AcceptedMediaOperation, RetryImportInput
from ....storage.media.reading import read_source_fingerprint
from ..imports.commit import _allocate_image_stage_keys, _run_import_operation
from ..imports.models import _ImportEntrySnapshot, _ImportPlanSnapshot, _mark_plan_consumed
from ..imports.preview import _load_import_plan, check_import_plan_settings
from ..operations import _check_import_retry_units, _encode_fingerprint_json, _group_import_units, _is_queue_unavailable
from ..runner import MediaQueueFullError, MediaRunnerStoppedError
from ..runtime import MediaLibraryService


def retry_import_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    media_import_request: RetryImportInput,
    *,
    operation_caller_scope: OperationCallerScope,
) -> AcceptedMediaOperation:
    """Serialize retry scheduling under the runtime plan lock.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        media_import_request: Validated import request supplied by the caller.
        operation_caller_scope: Caller scope that owns the preview or operation.
    """
    with media_runtime_service._media_state_lock:
        return _schedule_retry_operation(media_runtime_service, media_operation_id, media_import_request, operation_caller_scope)


def _retry_source_plan(media_runtime_service: MediaLibraryService, import_preview_id: str | None) -> _ImportPlanSnapshot:
    """Load the live preview that authorizes a retried import unit.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_preview_id: Identifier of a live import preview.
    """
    if not import_preview_id:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"})
    try:
        return _load_import_plan(media_runtime_service, import_preview_id)
    except AstroPhotoError as raised_operation_error:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"}
        ) from raised_operation_error


def _check_current_source(import_entry_snapshot: _ImportEntrySnapshot) -> None:
    """Verify that a retried source still matches its admitted physical identity.

    Args:
        import_entry_snapshot: One immutable import entry.
    """
    try:
        current_file_identity = read_source_fingerprint(import_entry_snapshot.source_file_path)
    except (OSError, ValueError) as raised_operation_error:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"}
        ) from raised_operation_error
    if current_file_identity != import_entry_snapshot.source_file_fingerprint:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"})


def _schedule_retry_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    media_import_request: RetryImportInput,
    operation_caller_scope: OperationCallerScope,
) -> AcceptedMediaOperation:
    """Validate retry eligibility, rebind unit sources, and reschedule the operation.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        media_import_request: Validated import request supplied by the caller.
        operation_caller_scope: Caller scope that owns the preview or operation.
    """
    retry_request_digest = hashlib.sha256(
        json.dumps(
            {
                "unit_indices": sorted(media_import_request.retry_unit_indices),
                "preview_id": media_import_request.import_preview_identifier,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        media_operation_record = get_media_operation(database_read_session, media_operation_id)
        if (
            media_operation_record is None
            or media_operation_record.media_operation_kind != "import"
            or media_operation_record.media_operation_caller_scope != operation_caller_scope
        ):
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        original_preview_id = media_operation_record.media_operation_preview_id
        previous_import_plan = (media_operation_record.media_operation_retry_receipts or {}).get(
            media_import_request.operation_idempotency_key
        )
        if previous_import_plan:
            if previous_import_plan.get("digest") != retry_request_digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if (
                not _is_queue_unavailable(media_operation_record)
                or (media_operation_record.media_operation_receipt or {}).get("pending_retry")
                != media_import_request.operation_idempotency_key
            ):
                return AcceptedMediaOperation(
                    media_operation_identifier=media_operation_record.media_operation_id,
                    media_operation_kind="import",
                    operation_status_kind=media_operation_record.media_operation_status,
                )
        items_by_unit = _group_import_units(
            database_read_session, media_operation_id, media_import_request.retry_unit_indices
        )
        retry_eligibility_decision = _check_import_retry_units(
            media_operation_record,
            import_unit_groups_by_index=items_by_unit,
        )
        if retry_eligibility_decision.operation_refusal_reason == "project_target_retired":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "project_target_retired"})
        if retry_eligibility_decision.operation_refusal_reason == "cleanup_pending":
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        if retry_eligibility_decision.operation_refusal_reason is not None or not set(
            media_import_request.retry_unit_indices
        ).issubset(
            retry_eligibility_decision.retryable_unit_indices
        ):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "units_not_retryable"})
        retried_item_rows_by_unit = {
            import_unit_index: [
                (operation_work_item.operation_item_index, dict(operation_work_item.media_operation_item_intent or {}))
                for operation_work_item in items_by_unit[import_unit_index]
            ]
            for import_unit_index in media_import_request.retry_unit_indices
        }
        original_equipment_basis = (media_operation_record.media_operation_receipt or {}).get("equipment_basis")

    if media_import_request.import_preview_identifier and len(media_import_request.retry_unit_indices) != 1:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_plan_unit_count_mismatch"})
    # A failed reselection keeps its own authorization even when the initial plan expires.
    preview_ids_by_unit = {
        import_unit_index: media_import_request.import_preview_identifier
        or operation_work_item_rows[0][1].get("source_preview_id")
        or original_preview_id
        for import_unit_index, operation_work_item_rows in retried_item_rows_by_unit.items()
    }
    import_plans_by_preview = {
        referenced_preview_id: _retry_source_plan(media_runtime_service, referenced_preview_id)
        for referenced_preview_id in dict.fromkeys(preview_ids_by_unit.values())
    }
    base_import_plan = import_plans_by_preview[preview_ids_by_unit[media_import_request.retry_unit_indices[0]]]
    # These sources were pinned only for the original scheduled job. Re-running
    # the node obtains fresh references rather than queuing paths from an old canvas.
    if not media_import_request.import_preview_identifier and any(
        import_plan_snapshot.asset_import_origin == "workflow"
        and any(
            import_entry_snapshot.source_file_path.is_relative_to(media_runtime_service.managed_media_paths.library_storage_root / "cache")
            for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots
        )
        for import_plan_snapshot in import_plans_by_preview.values()
    ):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"})
    # Bound previews already carry the operation's original write target, metadata and equipment.
    original_import_request = base_import_plan.media_import_request
    replacement_units_by_index: dict[int, list[_ImportEntrySnapshot]] = {}
    media_runtime_settings = media_runtime_service.media_runtime_settings
    for import_preview_id, source_import_plan in import_plans_by_preview.items():
        if source_import_plan.operation_caller_scope != operation_caller_scope or source_import_plan.consumed_operation_id not in (
            None,
            media_operation_id,
        ):
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if (
            source_import_plan.consumed_operation_id
            and media_import_request.import_preview_identifier
            and not previous_import_plan
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "plan_already_consumed"})
        check_import_plan_settings(source_import_plan, media_runtime_settings)
        if source_import_plan.import_blocker_codes or not source_import_plan.import_entry_snapshots:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "import_plan_not_ready"})
        preview_retry_binding = source_import_plan.media_import_request.import_retry_target
        if media_import_request.import_preview_identifier and preview_retry_binding is None:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_plan_binding_required"})
        if preview_retry_binding is not None:
            if (
                preview_retry_binding.source_operation_identifier != media_operation_id
                or preview_ids_by_unit.get(preview_retry_binding.failed_unit_index) != import_preview_id
            ):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "retry_target_changed"})
            replacement_units_by_index[preview_retry_binding.failed_unit_index] = list(source_import_plan.import_entry_snapshots)
        else:
            for import_entry_snapshot in source_import_plan.import_entry_snapshots:
                if preview_ids_by_unit.get(import_entry_snapshot.import_unit_index) == import_preview_id:
                    replacement_units_by_index.setdefault(import_entry_snapshot.import_unit_index, []).append(import_entry_snapshot)
    retry_entries_list: list[_ImportEntrySnapshot] = []
    for target_unit_index in sorted(media_import_request.retry_unit_indices):
        existing_unit_rows = sorted(retried_item_rows_by_unit[target_unit_index], key=lambda operation_item_row: operation_item_row[0])
        import_unit_group = replacement_units_by_index.get(target_unit_index, [])
        if len(import_unit_group) != len(existing_unit_rows):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_plan_file_count_mismatch"})
        for import_entry_snapshot, (old_item_index, operation_item_intent) in zip(import_unit_group, existing_unit_rows, strict=True):
            if (
                import_entry_snapshot.source_asset_id != operation_item_intent.get("source_asset_id")
                or import_entry_snapshot.source_file_id != operation_item_intent.get("source_file_id")
                or import_entry_snapshot.source_row_version != operation_item_intent.get("source_row_version")
            ):
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_library_source_changed"})
            if not media_import_request.import_preview_identifier and operation_item_intent.get("source_fingerprint") != _encode_fingerprint_json(
                import_entry_snapshot.source_file_fingerprint
            ):
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"})
            _check_current_source(import_entry_snapshot)
            retry_entries_list.append(
                replace(
                    import_entry_snapshot,
                    input_source_index=int(operation_item_intent["source_index"]),
                    plan_item_index=old_item_index,
                    import_unit_index=target_unit_index,
                )
            )
    retried_import_entries = tuple(retry_entries_list)
    retried_import_plan = replace(base_import_plan, import_entry_snapshots=retried_import_entries, consumed_operation_id=media_operation_id)
    operation_stage_keys_by_unit = _allocate_image_stage_keys(media_runtime_service, media_operation_id, retried_import_plan)
    retry_entries_by_index = {
        import_entry_snapshot.plan_item_index: import_entry_snapshot for import_entry_snapshot in retried_import_entries
    }
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if (
            media_operation_record is None
            or media_operation_record.media_operation_caller_scope != operation_caller_scope
            or media_operation_record.media_operation_kind != "import"
        ):
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        upload_receipts_by_id = dict(media_operation_record.media_operation_retry_receipts or {})
        previous_import_plan = upload_receipts_by_id.get(media_import_request.operation_idempotency_key)
        if previous_import_plan is not None:
            if previous_import_plan.get("digest") != retry_request_digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "idempotency_key_conflict"})
            if (
                not _is_queue_unavailable(media_operation_record)
                or (media_operation_record.media_operation_receipt or {}).get("pending_retry")
                != media_import_request.operation_idempotency_key
            ):
                return AcceptedMediaOperation(
                    media_operation_identifier=media_operation_record.media_operation_id,
                    media_operation_kind="import",
                    operation_status_kind=media_operation_record.media_operation_status,
                )
        elif media_operation_record.media_operation_status in ("queued", "running"):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "operation_retry_in_progress"})
        selected_rows_by_unit = _group_import_units(
            database_write_transaction.database_write_session, media_operation_id, media_import_request.retry_unit_indices
        )
        retry_eligibility_decision = _check_import_retry_units(
            media_operation_record,
            import_unit_groups_by_index=selected_rows_by_unit,
        )
        if retry_eligibility_decision.operation_refusal_reason == "operation_not_retryable":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "operation_not_retryable"})
        if retry_eligibility_decision.operation_refusal_reason == "project_target_retired":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "project_target_retired"})
        if retry_eligibility_decision.operation_refusal_reason is not None or not set(
            media_import_request.retry_unit_indices
        ).issubset(
            retry_eligibility_decision.retryable_unit_indices
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        for operation_work_item in chain.from_iterable(selected_rows_by_unit.values()):
            import_entry_snapshot = retry_entries_by_index[operation_work_item.operation_item_index]
            operation_item_intent = {
                **(
                    {"asset_stage_key": operation_stage_keys_by_unit[import_entry_snapshot.import_unit_index]}
                    if operation_stage_keys_by_unit
                    else {}
                ),
                "source_index": import_entry_snapshot.input_source_index,
                "source_preview_id": preview_ids_by_unit[import_entry_snapshot.import_unit_index],
                "asset_name": import_entry_snapshot.target_asset_name,
                "stored_filename": import_entry_snapshot.stored_file_name,
                "source_fingerprint": _encode_fingerprint_json(import_entry_snapshot.source_file_fingerprint),
                "source_asset_id": import_entry_snapshot.source_asset_id,
                "source_file_id": import_entry_snapshot.source_file_id,
                "source_row_version": import_entry_snapshot.source_row_version,
                "media_type": original_import_request.imported_media_type,
                "equipment_basis": original_equipment_basis,
            }
            operation_item_intent["upload_key"] = (
                f"runtime/staging/uploads/{import_entry_snapshot.browser_upload_id}.upload"
                if import_entry_snapshot.browser_upload_id
                else None
            )
            update_media_operation_item(
                database_write_transaction.database_write_session,
                media_operation_id,
                operation_work_item.operation_item_index,
                {
                    "stage": "queued",
                    "error": None,
                    "result": None,
                    "intent": operation_item_intent,
                },
            )
        upload_receipts_by_id[media_import_request.operation_idempotency_key] = {
            "digest": retry_request_digest,
            "unit_indices": sorted(media_import_request.retry_unit_indices),
            "preview_id": media_import_request.import_preview_identifier,
            "status": "queued",
        }
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {
                "status": "queued",
                "phase": "queued",
                "cancel_requested": False,
                "error": None,
                "retry_receipts": upload_receipts_by_id,
                "receipt": {
                    **(media_operation_record.media_operation_receipt or {}),
                    "pending_retry": media_import_request.operation_idempotency_key,
                },
            },
        )
    if media_import_request.import_preview_identifier is not None:
        media_runtime_service._import_plans_by_id[media_import_request.import_preview_identifier] = _mark_plan_consumed(
            base_import_plan, media_operation_id
        )
    try:
        media_runtime_service.media_operation_runner.submit_media_operation(
            media_operation_id,
            lambda operation_control_state: _run_import_operation(
                media_runtime_service, media_operation_id, retried_import_plan, operation_control_state, operation_stage_keys_by_unit
            ),
        )
    except (MediaQueueFullError, MediaRunnerStoppedError, ValueError):
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
            if media_operation_record is not None:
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
    return AcceptedMediaOperation(
        media_operation_identifier=media_operation_id,
        media_operation_kind="import",
        operation_status_kind="queued",
    )
