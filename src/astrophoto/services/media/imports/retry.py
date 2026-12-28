"""Rebind failed import units to authorized sources and queue them under the original operation."""

from __future__ import annotations

from dataclasses import replace
from itertools import chain

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.repositories.media_operations import update_media_operation, update_media_operation_item
from ....domain.operations import OperationCallerScope
from ....schemas.media import AcceptedMediaOperation, RetryImportInput
from ....storage.media.reading import read_managed_file_identity, read_source_fingerprint
from ..operations import (
    _check_import_retry_units,
    _compute_request_digest,
    _encode_fingerprint_json,
    _group_import_units,
    _load_owned_import_operation,
)
from ..runtime import MediaLibraryService
from .commit import _allocate_image_stage_keys, _build_import_item_intent, _get_import_replay, _submit_import_job
from .models import _ImportEntrySnapshot, _ImportPlanSnapshot, _mark_plan_consumed
from .preview import _load_import_plan, check_import_plan_settings


def retry_import_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    retry_import_request: RetryImportInput,
    *,
    operation_caller_scope: OperationCallerScope,
) -> AcceptedMediaOperation:
    """Serialize retry scheduling under the runtime plan lock.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        retry_import_request: Selected units, retry key and optional replacement preview.
        operation_caller_scope: Caller scope that owns the preview or operation.
    """
    with media_runtime_service._media_state_lock:
        return _schedule_retry_operation(media_runtime_service, media_operation_id, retry_import_request, operation_caller_scope)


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
    except AstroPhotoError as preview_lookup_error:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"}
        ) from preview_lookup_error


def _check_current_source(media_runtime_service: MediaLibraryService, import_entry_snapshot: _ImportEntrySnapshot) -> None:
    """Verify that a retried source still matches its admitted physical identity.

    Args:
        media_runtime_service: Owner of the registered library root.
        import_entry_snapshot: One immutable import entry.
    """
    try:
        if import_entry_snapshot.source_asset_id is None:
            current_file_identity = read_source_fingerprint(import_entry_snapshot.source_file_path)
        else:
            managed_media_paths = media_runtime_service.managed_media_paths
            storage_relative_key = managed_media_paths.build_storage_relative_key(import_entry_snapshot.source_file_path)
            current_file_identity = read_managed_file_identity(managed_media_paths, storage_relative_key)
    except (OSError, ValueError) as source_identity_error:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"}
        ) from source_identity_error
    if current_file_identity != import_entry_snapshot.source_file_fingerprint:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"})


def _schedule_retry_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    retry_import_request: RetryImportInput,
    operation_caller_scope: OperationCallerScope,
) -> AcceptedMediaOperation:
    """Validate retry eligibility, rebind unit sources, and reschedule the operation.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        retry_import_request: Selected units, retry key and optional replacement preview.
        operation_caller_scope: Caller scope that owns the preview or operation.
    """
    retry_idempotency_key = retry_import_request.operation_idempotency_key
    replacement_preview_id = retry_import_request.import_preview_identifier
    ordered_unit_indices = sorted(retry_import_request.retry_unit_indices)
    requested_unit_indices = set(ordered_unit_indices)
    retry_request_fields = {"unit_indices": ordered_unit_indices, "preview_id": replacement_preview_id}
    retry_request_digest = _compute_request_digest(retry_request_fields)
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        media_operation_record = _load_owned_import_operation(database_read_session, media_operation_id, operation_caller_scope)
        original_preview_id = media_operation_record.media_operation_preview_id
        previous_retry_receipt = (media_operation_record.media_operation_retry_receipts or {}).get(retry_idempotency_key)
        if previous_retry_receipt:
            if previous_retry_receipt.get("digest") != retry_request_digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            existing_import_receipt = _get_import_replay(media_operation_record, retry_idempotency_key)
            if existing_import_receipt is not None:
                return existing_import_receipt
        operation_items_by_unit = _group_import_units(database_read_session, media_operation_id, retry_import_request.retry_unit_indices)
        retry_eligibility_decision = _check_import_retry_units(
            media_operation_record,
            import_unit_groups_by_index=operation_items_by_unit,
        )
        if retry_eligibility_decision.operation_refusal_reason == "project_target_retired":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "project_target_retired"})
        if retry_eligibility_decision.operation_refusal_reason == "cleanup_pending":
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        if retry_eligibility_decision.operation_refusal_reason is not None or not requested_unit_indices.issubset(
            retry_eligibility_decision.retryable_unit_indices
        ):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "units_not_retryable"})
        saved_item_intents_by_unit = {
            import_unit_index: [
                (operation_work_item.operation_item_index, dict(operation_work_item.media_operation_item_intent or {}))
                for operation_work_item in operation_items_by_unit[import_unit_index]
            ]
            for import_unit_index in retry_import_request.retry_unit_indices
        }
        original_equipment_basis = (media_operation_record.media_operation_receipt or {}).get("equipment_basis")

    if replacement_preview_id and len(ordered_unit_indices) != 1:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_plan_unit_count_mismatch"})
    # A failed reselection keeps its own authorization even when the initial plan expires.
    preview_ids_by_unit = {
        import_unit_index: replacement_preview_id or saved_item_intents[0][1].get("source_preview_id") or original_preview_id
        for import_unit_index, saved_item_intents in saved_item_intents_by_unit.items()
    }
    import_plans_by_preview = {
        referenced_preview_id: _retry_source_plan(media_runtime_service, referenced_preview_id)
        for referenced_preview_id in dict.fromkeys(preview_ids_by_unit.values())
    }
    base_import_plan = import_plans_by_preview[preview_ids_by_unit[retry_import_request.retry_unit_indices[0]]]
    # These sources were pinned only for the original scheduled job. Re-running
    # the node obtains fresh references rather than queuing paths from an old canvas.
    if not replacement_preview_id and any(
        import_plan_snapshot.asset_import_origin == "workflow"
        and any(
            import_entry_snapshot.source_file_path.is_relative_to(media_runtime_service.managed_media_paths.library_storage_root / "cache")
            for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots
        )
        for import_plan_snapshot in import_plans_by_preview.values()
    ):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"})
    # Bound previews already carry the operation's original write target, metadata and equipment.
    replacement_units_by_index: dict[int, list[_ImportEntrySnapshot]] = {}
    media_runtime_settings = media_runtime_service.media_runtime_settings
    for import_preview_id, source_import_plan in import_plans_by_preview.items():
        if source_import_plan.operation_caller_scope != operation_caller_scope or source_import_plan.consumed_operation_id not in (
            None,
            media_operation_id,
        ):
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if source_import_plan.consumed_operation_id and replacement_preview_id and not previous_retry_receipt:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "plan_already_consumed"})
        check_import_plan_settings(source_import_plan, media_runtime_settings)
        if source_import_plan.import_blocker_codes or not source_import_plan.import_entry_snapshots:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "import_plan_not_ready"})
        preview_retry_binding = source_import_plan.media_import_request.import_retry_target
        if replacement_preview_id and preview_retry_binding is None:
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
    rebound_import_entries: list[_ImportEntrySnapshot] = []
    for target_unit_index in ordered_unit_indices:
        # The repository reads members in item-index order before grouping by unit.
        saved_item_intents = saved_item_intents_by_unit[target_unit_index]
        replacement_unit_entries = replacement_units_by_index.get(target_unit_index, [])
        if len(replacement_unit_entries) != len(saved_item_intents):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_plan_file_count_mismatch"})
        for import_entry_snapshot, (original_item_index, operation_item_intent) in zip(
            replacement_unit_entries, saved_item_intents, strict=True
        ):
            if (
                import_entry_snapshot.source_asset_id != operation_item_intent.get("source_asset_id")
                or import_entry_snapshot.source_file_id != operation_item_intent.get("source_file_id")
                or import_entry_snapshot.source_row_version != operation_item_intent.get("source_row_version")
            ):
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_library_source_changed"})
            if not replacement_preview_id and operation_item_intent.get("source_fingerprint") != _encode_fingerprint_json(
                import_entry_snapshot.source_file_fingerprint
            ):
                raise AstroPhotoError(
                    ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_source_reselection_required"}
                )
            _check_current_source(media_runtime_service, import_entry_snapshot)
            rebound_import_entries.append(
                replace(
                    import_entry_snapshot,
                    input_source_index=int(operation_item_intent["source_index"]),
                    plan_item_index=original_item_index,
                    import_unit_index=target_unit_index,
                    storage_location_id=operation_item_intent["storage_location_id"],
                    location_row_version=operation_item_intent["location_version"],
                    target_asset_name=operation_item_intent["asset_name"],
                    stored_file_name=operation_item_intent["stored_filename"],
                )
            )
    retried_import_plan = replace(
        base_import_plan, import_entry_snapshots=tuple(rebound_import_entries), consumed_operation_id=media_operation_id
    )
    operation_stage_keys_by_unit = _allocate_image_stage_keys(media_runtime_service, media_operation_id, retried_import_plan)
    retry_entries_by_index = {
        import_entry_snapshot.plan_item_index: import_entry_snapshot for import_entry_snapshot in rebound_import_entries
    }
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_session = database_write_transaction.database_write_session
        media_operation_record = _load_owned_import_operation(database_write_session, media_operation_id, operation_caller_scope)
        retry_receipts_by_key = dict(media_operation_record.media_operation_retry_receipts or {})
        previous_retry_receipt = retry_receipts_by_key.get(retry_idempotency_key)
        if previous_retry_receipt is not None:
            if previous_retry_receipt.get("digest") != retry_request_digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "idempotency_key_conflict"})
            existing_import_receipt = _get_import_replay(media_operation_record, retry_idempotency_key)
            if existing_import_receipt is not None:
                return existing_import_receipt
        elif media_operation_record.media_operation_status in ("queued", "running"):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "operation_retry_in_progress"})
        selected_items_by_unit = _group_import_units(database_write_session, media_operation_id, retry_import_request.retry_unit_indices)
        retry_eligibility_decision = _check_import_retry_units(
            media_operation_record,
            import_unit_groups_by_index=selected_items_by_unit,
        )
        if retry_eligibility_decision.operation_refusal_reason == "operation_not_retryable":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "operation_not_retryable"})
        if retry_eligibility_decision.operation_refusal_reason == "project_target_retired":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "project_target_retired"})
        if retry_eligibility_decision.operation_refusal_reason is not None or not requested_unit_indices.issubset(
            retry_eligibility_decision.retryable_unit_indices
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        for operation_work_item in chain.from_iterable(selected_items_by_unit.values()):
            import_entry_snapshot = retry_entries_by_index[operation_work_item.operation_item_index]
            operation_item_intent = _build_import_item_intent(
                import_entry_snapshot,
                base_import_plan.media_import_request.imported_media_type,
                original_equipment_basis,
                operation_stage_keys_by_unit,
            )
            operation_item_intent["source_preview_id"] = preview_ids_by_unit[import_entry_snapshot.import_unit_index]
            update_media_operation_item(
                database_write_session,
                media_operation_id,
                operation_work_item.operation_item_index,
                {
                    "stage": "queued",
                    "error": None,
                    "result": None,
                    "intent": operation_item_intent,
                },
            )
        retry_receipts_by_key[retry_idempotency_key] = {
            "digest": retry_request_digest,
            **retry_request_fields,
            "status": "queued",
        }
        update_media_operation(
            database_write_session,
            media_operation_id,
            {
                "status": "queued",
                "phase": "queued",
                "cancel_requested": False,
                "error": None,
                "retry_receipts": retry_receipts_by_key,
                "receipt": {
                    **(media_operation_record.media_operation_receipt or {}),
                    "pending_retry": retry_idempotency_key,
                },
            },
        )
    if replacement_preview_id is not None:
        media_runtime_service._import_plans_by_id[replacement_preview_id] = _mark_plan_consumed(base_import_plan, media_operation_id)
    return _submit_import_job(
        media_runtime_service,
        media_operation_id,
        retried_import_plan,
        operation_stage_keys_by_unit,
        is_retry_submission=True,
    )
