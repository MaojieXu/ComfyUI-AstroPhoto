"""Admit import plans, schedule publication and reconcile durable unit receipts."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import replace
from itertools import batched, groupby

from sqlalchemy.orm import Session

from ....core.constants import WINDOWS_DISK_FULL_ERROR_CODE
from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.models.media_operations import MediaOperationRecord
from ....database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    add_operation_items,
    create_media_operation,
    find_media_operation,
    find_media_operation_by_preview,
    find_reserved_asset_names,
    get_media_operation,
    update_media_operation,
    update_media_operation_item,
)
from ....database.repositories.storage_locations import list_storage_locations
from ....domain.assets import AssetMediaType
from ....domain.equipment import normalize_search_name_key
from ....domain.operations import OperationCallerScope, OperationPhaseKind, OperationStatusKind
from ....schemas.media import AcceptedMediaOperation, ImportLocationTarget, MediaImportInput, PlanSelectionSource
from ....storage.media.uploads import build_upload_key
from ...assets.equipment import capture_equipment_basis
from ...storage.capacity import is_volume_full
from ..decoding import MediaDecodeError
from ..operations import (
    _build_queue_rejection_error,
    _compute_request_digest,
    _encode_fingerprint_json,
    _group_import_units,
    _is_blocked_by_queue,
    _OperationCancelledError,
    _resolve_import_unit_outcome,
)
from ..runner import MediaOperationControlState, MediaQueueFullError, MediaRunnerStoppedError
from ..runtime import MediaLibraryService
from .locations import validate_import_locations
from .models import _ImportEntrySnapshot, _ImportPlanSnapshot, _mark_plan_consumed
from .pause import record_import_pause, restore_queued_continuation
from .preview import _load_owned_import_plan, check_import_plan_settings
from .publish import _BatchRecoveryRequiredError, _publish_image_batch, _publish_import_unit
from .sources import _allocate_asset_names
from .uploads import _read_item_upload_ids, _release_completed_uploads


def _allocate_image_stage_keys(
    media_runtime_service: MediaLibraryService, media_operation_id: int, import_plan_snapshot: _ImportPlanSnapshot
) -> dict[int, str]:
    """Allocate durable per-unit stage keys for a new image operation.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
    """
    if not import_plan_snapshot.is_independent_image_import:
        return {}
    return {
        import_entry_snapshot.import_unit_index: media_runtime_service.managed_media_paths.allocate_asset_stage_key(
            media_operation_id, import_entry_snapshot.import_unit_index
        )
        for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots
    }


def _build_import_item_intent(
    import_entry_snapshot: _ImportEntrySnapshot,
    imported_media_type: AssetMediaType,
    equipment_basis_payload: dict[str, object] | None,
    operation_stage_keys_by_unit: dict[int, str],
) -> dict[str, object]:
    """Record the same source, destination and recovery fields for initial and retried items.

    Args:
        import_entry_snapshot: Entry with the operation's original source and item positions.
        imported_media_type: Asset category authorized by the plan.
        equipment_basis_payload: Equipment versions from the initial admission.
        operation_stage_keys_by_unit: Allocated keys for independent images, empty otherwise.
    """
    operation_item_intent = {
        "source_index": import_entry_snapshot.input_source_index,
        "storage_location_id": import_entry_snapshot.storage_location_id,
        "location_version": import_entry_snapshot.location_row_version,
        "source_name": import_entry_snapshot.source_file_name,
        "asset_name": import_entry_snapshot.target_asset_name,
        "stored_filename": import_entry_snapshot.stored_file_name,
        "media_type": imported_media_type,
        "source_fingerprint": _encode_fingerprint_json(import_entry_snapshot.source_file_fingerprint),
        "source_asset_id": import_entry_snapshot.source_asset_id,
        "source_file_id": import_entry_snapshot.source_file_id,
        "source_row_version": import_entry_snapshot.source_row_version,
        "upload_key": build_upload_key(import_entry_snapshot.browser_upload_id) if import_entry_snapshot.browser_upload_id else None,
        "equipment_basis": equipment_basis_payload,
    }
    if operation_stage_keys_by_unit:
        operation_item_intent["asset_stage_key"] = operation_stage_keys_by_unit[import_entry_snapshot.import_unit_index]
    return operation_item_intent


def _get_import_replay(
    media_operation_record: MediaOperationRecord, retry_idempotency_key: str | None = None
) -> AcceptedMediaOperation | None:
    """Return the current receipt unless the same submission can resume after a queue failure.

    Args:
        media_operation_record: Import found by idempotency key or preview in the current session.
        retry_idempotency_key: Key of the explicit retry, or None for initial admission.

    Returns:
        The existing operation or None if this submission owns the blocked queue entry.
    """
    if _is_blocked_by_queue(media_operation_record):
        pending_retry_key = (media_operation_record.media_operation_receipt or {}).get("pending_retry") or None
        if pending_retry_key == retry_idempotency_key:
            return None
    return AcceptedMediaOperation(
        media_operation_identifier=media_operation_record.media_operation_id,
        media_operation_kind="import",
        operation_status_kind=media_operation_record.media_operation_status,
    )


@contextmanager
def _acquire_import_submission(media_runtime_service: MediaLibraryService, import_preview_id: str) -> Iterator[None]:
    """Reserve a manifest without holding the global state lock across native admission.

    Args:
        media_runtime_service: Library owning the selection.
        import_preview_id: Selection being confirmed.

    Yields:
        Exclusive submission rights for the selected manifest.
    """
    with media_runtime_service.import_submission_condition:
        stored_import_plan = media_runtime_service._import_plans_by_id.get(import_preview_id)
        if stored_import_plan is not None and not stored_import_plan.is_deferred_selection:
            yield
            return
        # A concurrent replay reads the original receipt after admission, without holding a connection.
        media_runtime_service.import_submission_condition.wait_for(
            lambda: import_preview_id not in media_runtime_service.pending_import_submissions
        )
        media_runtime_service.pending_import_submissions.add(import_preview_id)
    try:
        yield
    finally:
        with media_runtime_service.import_submission_condition:
            media_runtime_service.pending_import_submissions.discard(import_preview_id)
            media_runtime_service.import_submission_condition.notify_all()


def _resolve_selection_metadata(
    media_runtime_service: MediaLibraryService,
    database_read_session: Session,
    import_plan_snapshot: _ImportPlanSnapshot,
    confirmed_import_request: MediaImportInput | None,
) -> _ImportPlanSnapshot:
    """Bind editable fields to the original immutable source list.

    Args:
        media_runtime_service: Owner of the selected paths.
        database_read_session: Shared snapshot for equipment and name resolution.
        import_plan_snapshot: Picker or MCP selection.
        confirmed_import_request: Edited browser metadata with original member indices.
    """
    selected_import_request = confirmed_import_request or import_plan_snapshot.media_import_request
    selected_import_entries = import_plan_snapshot.import_entry_snapshots
    if confirmed_import_request is not None:
        selection_source_spec = confirmed_import_request.import_source_spec
        if (
            not import_plan_snapshot.is_deferred_selection
            or not isinstance(selection_source_spec, PlanSelectionSource)
            or selection_source_spec.import_preview_identifier != import_plan_snapshot.import_preview_id
            or selection_source_spec.selected_plan_indices
            != [selected_import_entry.input_source_index for selected_import_entry in selected_import_entries]
            or confirmed_import_request.imported_media_type != import_plan_snapshot.media_import_request.imported_media_type
            or confirmed_import_request.append_target_sequence
            or confirmed_import_request.import_retry_target
        ):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        selected_import_request = selected_import_request.model_copy(
            update={"import_source_spec": import_plan_snapshot.media_import_request.import_source_spec}
        )
    requested_asset_names = _allocate_asset_names(selected_import_request, selected_import_entries)
    captured_equipment_basis = capture_equipment_basis(
        media_runtime_service.database_transaction_manager, selected_import_request, [], selection_read_session=database_read_session
    )
    return replace(
        import_plan_snapshot,
        media_import_request=selected_import_request,
        equipment_basis_snapshot=captured_equipment_basis,
        import_entry_snapshots=tuple(
            replace(selected_import_entry, target_asset_name=confirmed_asset_name)
            for selected_import_entry, confirmed_asset_name in zip(selected_import_entries, requested_asset_names, strict=True)
        ),
    )


def commit_import_plan(
    media_runtime_service: MediaLibraryService,
    import_preview_id: str,
    operation_retry_key: str,
    *,
    operation_caller_scope: OperationCallerScope = "workbench",
    operation_scheduled_callback: Callable[[Future[None]], None] | None = None,
    confirmed_import_request: MediaImportInput | None = None,
    confirmed_location_targets: list[ImportLocationTarget] | None = None,
    is_split_confirmed: bool = False,
) -> AcceptedMediaOperation:
    """Create or reactivate one owned import operation and schedule its worker job.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_preview_id: Identifier of a live import preview.
        operation_retry_key: Idempotency key for the submitted import operation.
        confirmed_import_request: Optional edits to the browser selection.
        confirmed_location_targets: Reviewed storage assignment for every selected unit.
        is_split_confirmed: Acceptance of a multi-disk allocation in the agent preview.
        operation_caller_scope: Caller scope that owns the preview or operation.
        operation_scheduled_callback: Callback receiving the scheduled operation future.
    """
    with _acquire_import_submission(media_runtime_service, import_preview_id):
        confirmed_request_digest = (
            _compute_request_digest({
                "selection": confirmed_import_request.model_dump(mode="json", by_alias=True, exclude_unset=True) if confirmed_import_request else None,
                "targets": [location_target_entry.model_dump(by_alias=True) for location_target_entry in confirmed_location_targets or ()],
                "split": is_split_confirmed,
            })
            if confirmed_import_request or confirmed_location_targets or is_split_confirmed
            else None
        )
        with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
            matching_operation_record = find_media_operation(
                database_read_session,
                media_operation_kind="import",
                operation_caller_scope=operation_caller_scope,
                operation_idempotency_key=operation_retry_key,
            )
            if matching_operation_record is not None and matching_operation_record.media_operation_preview_id != import_preview_id:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "idempotency_key_conflict"})
            matching_operation_record = matching_operation_record or find_media_operation_by_preview(
                database_read_session, operation_caller_scope, import_preview_id
            )
            if matching_operation_record is not None:
                if (matching_operation_record.media_operation_receipt or {}).get("confirmation") != confirmed_request_digest:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                existing_import_receipt = _get_import_replay(matching_operation_record)
                if existing_import_receipt is not None:
                    return existing_import_receipt
            import_plan_snapshot = _load_owned_import_plan(media_runtime_service, import_preview_id, operation_caller_scope)
            if import_plan_snapshot.is_deferred_selection or confirmed_import_request is not None:
                import_plan_snapshot = _resolve_selection_metadata(
                    media_runtime_service, database_read_session, import_plan_snapshot, confirmed_import_request
                )
                selected_media_type = import_plan_snapshot.media_import_request.imported_media_type
                selected_asset_entries = import_plan_snapshot.import_entry_snapshots
                if selected_media_type == "sequence":
                    selected_asset_entries = tuple(
                        {selected_import_entry.import_unit_index: selected_import_entry for selected_import_entry in selected_asset_entries}.values()
                    )
                candidate_name_keys = {
                    normalize_search_name_key(proposed_import_entry.target_asset_name)
                    for proposed_import_entry in selected_asset_entries
                    if proposed_import_entry.target_asset_name
                }
                occupied_asset_names = find_reserved_asset_names(database_read_session, selected_media_type, candidate_name_keys)
        import_plan_snapshot = validate_import_locations(
            media_runtime_service, import_plan_snapshot, confirmed_location_targets, is_split_confirmed=is_split_confirmed
        )
        if import_plan_snapshot.is_deferred_selection:
            for confirmed_location_id in {selected_import_entry.storage_location_id for selected_import_entry in import_plan_snapshot.import_entry_snapshots}:
                occupied_asset_names.update(
                    media_runtime_service.managed_media_paths.bind_storage_location(confirmed_location_id).list_asset_directory_names(
                        import_plan_snapshot.media_import_request.imported_media_type
                    )
                )
            for selected_import_entry in selected_asset_entries:
                requested_asset_name = selected_import_entry.target_asset_name
                suggested_asset_name = media_runtime_service.managed_media_paths.allocate_asset_directory_name(
                    requested_asset_name, occupied_storage_names=occupied_asset_names
                )
                if suggested_asset_name != requested_asset_name:
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT,
                        public_error_details={
                            "reason": "import_name_conflict",
                            "source_index": selected_import_entry.input_source_index,
                            "suggested_name": suggested_asset_name,
                        },
                    )
                occupied_asset_names.add(normalize_search_name_key(requested_asset_name))
        if import_plan_snapshot.media_import_request.import_retry_target is not None:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_plan_requires_retry"})
        if import_plan_snapshot.import_blocker_codes or not import_plan_snapshot.import_entry_snapshots:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "import_plan_not_ready"})
        check_import_plan_settings(import_plan_snapshot, media_runtime_service.media_runtime_settings)
        recorded_plan_digest = _compute_plan_digest(import_plan_snapshot)
        equipment_basis_payload = import_plan_snapshot.build_equipment_basis_payload()
        prepared_item_intents = [
            _build_import_item_intent(
                selected_import_entry, import_plan_snapshot.media_import_request.imported_media_type, equipment_basis_payload, {}
            )
            for selected_import_entry in import_plan_snapshot.import_entry_snapshots
        ]
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            matching_operation_record = find_media_operation_by_preview(
                database_write_transaction.database_write_session, operation_caller_scope, import_preview_id
            )
            if import_plan_snapshot.import_location_options:
                current_versions_by_id = {
                    active_location_record.storage_location_id: active_location_record.location_row_version
                    for active_location_record in list_storage_locations(database_write_transaction.database_write_session)
                    if active_location_record.location_binding_state == "active" and active_location_record.asset_priority_order is not None
                }
                if any(current_versions_by_id.get(selected_import_entry.storage_location_id) != selected_import_entry.location_row_version
                       for selected_import_entry in import_plan_snapshot.import_entry_snapshots):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if matching_operation_record is not None:
                if (matching_operation_record.media_operation_receipt or {}).get("confirmation") != confirmed_request_digest:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                existing_import_receipt = _get_import_replay(matching_operation_record)
                if existing_import_receipt is not None:
                    return existing_import_receipt
                media_operation_id = matching_operation_record.media_operation_id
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
            else:
                if import_plan_snapshot.consumed_operation_id is not None:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "plan_already_consumed"})
                if import_plan_snapshot.is_deferred_selection and (
                    candidate_name_keys.intersection(
                        find_reserved_asset_names(
                            database_write_transaction.database_write_session, selected_media_type, candidate_name_keys
                        )
                    )
                    or find_media_operation(
                        database_write_transaction.database_write_session,
                        media_operation_kind="import",
                        operation_caller_scope=operation_caller_scope,
                        operation_idempotency_key=operation_retry_key,
                    )
                    is not None
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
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
                            "planned_asset_count": import_plan_snapshot.planned_asset_count,
                            "asset_name": import_plan_snapshot.import_entry_snapshots[0].target_asset_name,
                            "confirmation": confirmed_request_digest,
                            "append": import_plan_snapshot.append_target_id is not None,
                            "request_metadata": import_plan_snapshot.media_import_request.model_dump(
                                mode="json", by_alias=True, exclude_unset=True, exclude={"import_source_spec"}
                            ),
                            "equipment_basis": equipment_basis_payload,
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
                                **prepared_item_intent,
                                **(
                                    {"asset_stage_key": operation_stage_keys_by_unit[import_entry_snapshot.import_unit_index]}
                                    if operation_stage_keys_by_unit
                                    else {}
                                ),
                            },
                        )
                        for import_entry_snapshot, prepared_item_intent in zip(
                            import_plan_snapshot.import_entry_snapshots, prepared_item_intents, strict=True
                        )
                    ],
                )
                database_write_transaction.write_receipt_reference = {"operation_id": media_operation_record.media_operation_id}
                media_operation_id = media_operation_record.media_operation_id
        with media_runtime_service._media_state_lock:
            media_runtime_service._import_plans_by_id[import_preview_id] = _mark_plan_consumed(import_plan_snapshot, media_operation_id)
    return _submit_import_job(
        media_runtime_service,
        media_operation_id,
        import_plan_snapshot,
        operation_stage_keys_by_unit,
        is_retry_submission=False,
        operation_scheduled_callback=operation_scheduled_callback,
    )


def _submit_import_job(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_plan_snapshot: _ImportPlanSnapshot,
    operation_stage_keys_by_unit: dict[int, str],
    *,
    is_retry_submission: bool,
    is_resume_submission: bool = False,
    operation_scheduled_callback: Callable[[Future[None]], None] | None = None,
) -> AcceptedMediaOperation:
    """Submit an admitted job and persist a blocked receipt if the runner cannot accept it.

    Args:
        media_runtime_service: Runtime owning the runner and durable receipt.
        media_operation_id: Already committed operation identifier.
        import_plan_snapshot: Authorized entries for this submission.
        operation_stage_keys_by_unit: Stage keys recorded before scheduling.
        is_retry_submission: Only retries can legitimately encounter a still-registered job.
        is_resume_submission: Preserve the paused checkpoint if admission fails.
        operation_scheduled_callback: Observer notified after successful submission.
    """
    try:
        import_job_future = media_runtime_service.media_operation_runner.submit_media_operation(
            media_operation_id,
            lambda operation_control_state: _run_import_operation(
                media_runtime_service, media_operation_id, import_plan_snapshot, operation_control_state, operation_stage_keys_by_unit
            ),
        )
    except (MediaQueueFullError, MediaRunnerStoppedError, ValueError) as job_submission_error:
        if is_resume_submission:
            # The previous worker may still own this id while draining after a pause.
            # A rejected submission has no new worker, even on a duplicate runner id.
            return restore_queued_continuation(media_runtime_service, media_operation_id)
        if isinstance(job_submission_error, ValueError) and not is_retry_submission:
            raise
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            update_media_operation(
                database_write_transaction.database_write_session,
                media_operation_id,
                {
                    "status": "blocked",
                    "phase": "finished",
                    "error": _build_queue_rejection_error(),
                },
            )
        return AcceptedMediaOperation(
            media_operation_identifier=media_operation_id,
            media_operation_kind="import",
            operation_status_kind="blocked",
        )
    if operation_scheduled_callback:
        operation_scheduled_callback(import_job_future)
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
    try:
        _process_import_units(
            media_runtime_service, media_operation_id, import_plan_snapshot, operation_control_state, operation_stage_keys_by_unit
        )
    finally:
        media_runtime_service.prepared_counts_by_operation.pop(media_operation_id, None)


def _process_import_units(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_plan_snapshot: _ImportPlanSnapshot,
    operation_control_state: MediaOperationControlState,
    operation_stage_keys_by_unit: dict[int, str],
) -> None:
    """Run admitted units under a fresh library lease.

    Args:
        media_runtime_service: Runtime that owns the queued work.
        media_operation_id: Durable identifier for progress and cancellation.
        import_plan_snapshot: Authorized source identities and metadata.
        operation_control_state: Cancellation signals shared with stage workers.
        operation_stage_keys_by_unit: Preallocated independent image destinations.
    """
    with media_runtime_service.media_operation_runner.acquire_library_binding() as worker_library_binding:
        if worker_library_binding.library_instance_identifier != media_runtime_service.database_transaction_manager.library_instance_id:
            return
        # A cancellation can commit before the runner registers this job.
        with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
            media_operation_record = get_media_operation(database_read_session, media_operation_id)
            if media_operation_record is None:
                return
            if media_operation_record.is_cancellation_requested:
                operation_control_state.operation_cancel_event.set()
            is_queued_continuation = media_operation_record.media_operation_status == "queued" and bool(
                (media_operation_record.media_operation_receipt or {}).get("pause")
            )
            media_runtime_service.prepared_counts_by_operation[media_operation_id] = media_operation_record.processed_item_count + sum(
                selected_import_entry.prepared_import_frame is not None
                for selected_import_entry in import_plan_snapshot.import_entry_snapshots
            )
        if is_queued_continuation and operation_control_state.is_stop_requested:
            restore_queued_continuation(media_runtime_service, media_operation_id)
            return
        import_entries_by_unit: dict[int, list[_ImportEntrySnapshot]] = {}
        for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots:
            import_entries_by_unit.setdefault(import_entry_snapshot.import_unit_index, []).append(import_entry_snapshot)
        if import_plan_snapshot.is_independent_image_import:
            files_per_checkpoint = media_runtime_service.media_runtime_settings.import_checkpoint_files
            location_import_batches = (
                unit_group_batch for _, location_import_units in groupby(
                    import_entries_by_unit.items(),key=lambda unit_group_entry: unit_group_entry[1][0].storage_location_id
                ) for unit_group_batch in batched(location_import_units, files_per_checkpoint)
            )
            for batch_import_units in location_import_batches:
                if operation_control_state.is_stop_requested:
                    _finish_import_operation(media_runtime_service, media_operation_id, is_operation_cancelled=True)
                    return
                # Keep known item failures even if cancellation interrupts the batch.
                unit_failures_by_index: dict[int, tuple[Exception, OperationPhaseKind]] = {}
                is_operation_cancelled = False
                try:
                    batch_location_id = batch_import_units[0][1][0].storage_location_id
                    if media_runtime_service.storage_management_service:
                        media_runtime_service.storage_management_service.update_location_capacity(batch_location_id)
                    _publish_image_batch(
                        media_runtime_service.bind_media_location(batch_location_id),
                        media_operation_id,
                        import_plan_snapshot,
                        [unit_member_entries for _, unit_member_entries in batch_import_units],
                        operation_control_state,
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
                    if is_volume_full(raised_operation_error):
                        record_import_pause(media_runtime_service,media_operation_id,import_plan_snapshot,
                                            batch_location_id,raised_operation_error)
                        return
                    for import_unit_index, unit_member_entries in batch_import_units:
                        if import_unit_index not in unit_failures_by_index:
                            _record_import_unit_failure(
                                media_runtime_service, media_operation_id, unit_member_entries, raised_operation_error
                            )
                volume_full_error = None
                for import_unit_index, (unit_failure_error, unit_failure_phase) in unit_failures_by_index.items():
                    if is_volume_full(unit_failure_error):
                        volume_full_error = unit_failure_error
                        continue
                    _record_import_unit_failure(
                        media_runtime_service,
                        media_operation_id,
                        import_entries_by_unit[import_unit_index],
                        unit_failure_error,
                        media_operation_phase=unit_failure_phase,
                    )
                if volume_full_error is not None and not operation_control_state.is_stop_requested:
                    record_import_pause(media_runtime_service,media_operation_id,import_plan_snapshot,
                                        batch_location_id,volume_full_error)
                    return
                if is_operation_cancelled or operation_control_state.is_stop_requested:
                    _finish_import_operation(media_runtime_service, media_operation_id, is_operation_cancelled=True)
                    return
        else:
            for import_unit_index, unit_member_entries in import_entries_by_unit.items():
                if operation_control_state.is_stop_requested:
                    _finish_import_operation(media_runtime_service, media_operation_id, is_operation_cancelled=True)
                    return
                operation_control_state.stage_failure_event.clear()
                operation_control_state.failed_source_name = None
                operation_control_state.failed_source_index = None
                unit_import_plan = import_plan_snapshot
                if import_unit_index != import_plan_snapshot.import_entry_snapshots[0].import_unit_index:
                    unit_import_plan = replace(import_plan_snapshot, retained_stage_directory=None)
                unit_location_id = unit_member_entries[0].storage_location_id
                try:
                    if media_runtime_service.storage_management_service:
                        media_runtime_service.storage_management_service.update_location_capacity(unit_location_id)
                    _publish_import_unit(
                        media_runtime_service.bind_media_location(unit_location_id),
                        media_operation_id,
                        unit_import_plan,
                        unit_member_entries,
                        operation_control_state,
                    )
                except _OperationCancelledError:
                    _finish_import_operation(media_runtime_service, media_operation_id, is_operation_cancelled=True)
                    return
                except Exception as raised_operation_error:
                    if (
                        isinstance(raised_operation_error, AstroPhotoError)
                        and raised_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
                    ):
                        return
                    if is_volume_full(raised_operation_error):
                        record_import_pause(media_runtime_service,media_operation_id,unit_import_plan,
                                            unit_location_id,raised_operation_error)
                        return
                    _record_import_unit_failure(
                        media_runtime_service,
                        media_operation_id,
                        unit_member_entries,
                        raised_operation_error,
                        failed_source_name=operation_control_state.failed_source_name,
                        failed_source_index=operation_control_state.failed_source_index,
                    )
                    continue
                if operation_control_state.is_stop_requested:
                    _finish_import_operation(media_runtime_service, media_operation_id, is_operation_cancelled=True)
                    return
        _finish_import_operation(media_runtime_service, media_operation_id)


def _record_import_unit_failure(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_entry_snapshots: list[_ImportEntrySnapshot],
    raised_operation_error: BaseException,
    *,
    media_operation_phase: OperationPhaseKind | None = None,
    failed_source_name: str | None = None,
    failed_source_index: int | None = None,
) -> None:
    """Persist retryable failure details for every member of an import unit.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
        raised_operation_error: Exception raised by the wrapped operation.
        media_operation_phase: Durable operation phase to persist or inspect.
        failed_source_name: Basename of the failing sequence frame.
        failed_source_index: Original position of the failed frame.
    """
    operation_error_code = (
        "insufficient_space"
        if isinstance(raised_operation_error, OSError) and getattr(raised_operation_error, "winerror", None) == WINDOWS_DISK_FULL_ERROR_CODE
        else "import_failed"
    )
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
                        "reason_code": raised_operation_error.media_error_code
                        if isinstance(raised_operation_error, MediaDecodeError)
                        else operation_error_code,
                        "filename": failed_source_name or import_entry_snapshot.source_file_name,
                        "source_index": failed_source_index
                        if failed_source_index is not None
                        else import_entry_snapshot.input_source_index,
                        "request_id": None,
                        "retryable": True,
                    },
                },
            )


def _finish_import_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    *,
    is_operation_cancelled: bool = False,
) -> None:
    """Reconcile all persisted units and release uploads after a completed import.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        is_operation_cancelled: Preserve cancellation even if some units have already committed.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if media_operation_record is None:
            return
        media_operation_receipt = dict(media_operation_record.media_operation_receipt or {})
        import_unit_groups_by_index = _group_import_units(database_write_transaction.database_write_session, media_operation_id)
        if media_operation_receipt.pop("pause", None):
            for import_unit_items in import_unit_groups_by_index.values():
                for completed_item_record in import_unit_items:
                    completed_item_intent = dict(completed_item_record.media_operation_item_intent or {})
                    if "checkpoint" in completed_item_intent:
                        del completed_item_intent["checkpoint"]
                        completed_item_record.media_operation_item_intent = completed_item_intent
        browser_upload_ids: set[str] = set()
        created_unit_receipts: list[dict[str, object]] = []
        failed_unit_receipts: list[dict[str, object]] = []
        remaining_unit_indices: list[int] = []
        for import_unit_index, operation_work_items in sorted(import_unit_groups_by_index.items()):
            browser_upload_ids.update(_read_item_upload_ids(operation_work_items))
            committed_operation_item, failed_operation_item = _resolve_import_unit_outcome(operation_work_items)
            if committed_operation_item is not None:
                created_unit_receipts.append({"unit_index": import_unit_index, **(committed_operation_item.operation_item_receipt or {})})
                continue
            if failed_operation_item is not None:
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
                if is_operation_cancelled and not media_operation_record.is_cleanup_pending:
                    for operation_work_item in operation_work_items:
                        if operation_work_item.operation_item_receipt and "fingerprint" in operation_work_item.operation_item_receipt:
                            operation_work_item.operation_item_receipt = None
                remaining_unit_indices.append(import_unit_index)
        planned_asset_count = 0 if media_operation_receipt.get("append") else len(import_unit_groups_by_index)
        media_operation_receipt.update(
            {
                "planned_asset_count": planned_asset_count,
                "created": created_unit_receipts,
                "failed": failed_unit_receipts,
                "remaining": remaining_unit_indices,
                "created_count": len(created_unit_receipts),
                "failed_count": len(failed_unit_receipts),
                "remaining_count": len(remaining_unit_indices),
            }
        )
        media_operation_status: OperationStatusKind
        if is_operation_cancelled:
            media_operation_status = "cancelled"
        elif not remaining_unit_indices and not failed_unit_receipts:
            media_operation_status = "completed"
        elif created_unit_receipts:
            media_operation_status = "partial"
        elif failed_unit_receipts:
            media_operation_status = "failed"
        else:
            media_operation_status = "blocked"
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {
                "status": media_operation_status,
                "phase": "finished",
                "receipt": media_operation_receipt,
            },
        )
    media_runtime_service.paused_plans_by_operation.pop(media_operation_id,None)
    if media_operation_status == "completed":
        _release_completed_uploads(media_runtime_service, media_operation_id, browser_upload_ids)


def _compute_plan_digest(import_plan_snapshot: _ImportPlanSnapshot) -> str:
    """Compute the canonical digest that binds an operation to its preview plan.

    Args:
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
    """
    plan_digest_fields = {
        "preview_id": import_plan_snapshot.import_preview_id,
        "media_type": import_plan_snapshot.media_import_request.imported_media_type,
        "entries": [
            {
                "source_index": import_entry_snapshot.input_source_index,
                "unit_index": import_entry_snapshot.import_unit_index,
                "storage_location_id": import_entry_snapshot.storage_location_id,
                "location_version": import_entry_snapshot.location_row_version,
                "name": import_entry_snapshot.source_file_name,
                "fingerprint": _encode_fingerprint_json(import_entry_snapshot.source_file_fingerprint),
                "asset_name": import_entry_snapshot.target_asset_name,
                "stored_filename": import_entry_snapshot.stored_file_name,
            }
            for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots
        ],
    }
    return _compute_request_digest(plan_digest_fields)
