"""Checkpoint complete staged files on disk exhaustion, never authorizing external paths on restart."""

from __future__ import annotations

import errno
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from pydantic import TypeAdapter

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.repositories.media_operations import get_media_operation
from ....schemas.assets import EquipmentAssociationBasisInput
from ....schemas.media import AcceptedMediaOperation, ImportResumeRequest, MediaImportInput
from ....storage.media import MediaFileIdentity, StagedAssetDirectoryRecord, publication, staging
from ....storage.media.identity import assert_directory_identity, assert_file_identity
from ..operations import _build_queue_rejection_error, _group_import_units, _resolve_import_unit_outcome
from ..runtime import MediaLibraryService
from .models import PreparedImportFrameRecord, _ImportEntrySnapshot, _ImportPlanSnapshot

_ENTRY_SNAPSHOT_ADAPTER = TypeAdapter(_ImportEntrySnapshot)
_DIRECTORY_STAGE_ADAPTER = TypeAdapter(StagedAssetDirectoryRecord)


class ImportVolumeFullError(OSError):
    """Hand complete file evidence back to the coordinator after workers have drained."""

    def __init__(
        self, prepared_frames_by_index: dict[int,PreparedImportFrameRecord], retained_stage_directory: StagedAssetDirectoryRecord | None = None,
        *, is_publication_reverted: bool = False,
    ) -> None:
        """Preserve only acknowledged files and the verified parent directory.

        Args:
            prepared_frames_by_index: Complete stages and their registration facts.
            retained_stage_directory: Sequence stage before publication, absent for appends.
            is_publication_reverted: Previously staged frames were removed during rollback.
        """
        super().__init__(errno.ENOSPC, "Import destination is full")
        self.prepared_frames_by_index = prepared_frames_by_index
        self.retained_stage_directory = retained_stage_directory
        self.is_publication_reverted = is_publication_reverted


def record_import_pause(
    media_runtime_service: MediaLibraryService, media_operation_id: int, import_plan_snapshot: _ImportPlanSnapshot,
    storage_location_id: int, storage_write_error: BaseException,
) -> None:
    """Persist reusable frames with the original assignment before releasing the worker slot.

    Args:
        media_runtime_service: Library holding authorizations until restart.
        media_operation_id: Operation to keep open for continuation.
        import_plan_snapshot: Original user-reviewed placement and metadata.
        storage_location_id: Disk on which the next write failed.
        storage_write_error: Drained staging exception, possibly carrying successful sibling receipts.
    """
    prepared_frames_by_index = {
        selected_import_entry.plan_item_index: selected_import_entry.prepared_import_frame
        for selected_import_entry in import_plan_snapshot.import_entry_snapshots if selected_import_entry.prepared_import_frame
    }
    retained_stage_directory = import_plan_snapshot.retained_stage_directory
    if isinstance(storage_write_error, ImportVolumeFullError):
        if storage_write_error.is_publication_reverted:
            prepared_frames_by_index.clear()
        prepared_frames_by_index.update(storage_write_error.prepared_frames_by_index)
        retained_stage_directory = storage_write_error.retained_stage_directory
    paused_entry_snapshots = tuple(
        replace(selected_import_entry, prepared_import_frame=prepared_frames_by_index.get(selected_import_entry.plan_item_index))
        for selected_import_entry in import_plan_snapshot.import_entry_snapshots
    )
    snapshot_fields_by_index = {
        selected_import_entry.plan_item_index: _ENTRY_SNAPSHOT_ADAPTER.dump_python(
            selected_import_entry,mode="json",exclude={"source_file_path"}
        ) for selected_import_entry in paused_entry_snapshots
    }
    storage_management_service = media_runtime_service.storage_management_service
    paused_location_name = storage_management_service.read_location_settings(storage_location_id).storage_location_name if storage_management_service else None
    pause_receipt_fields = {
        "location_name":paused_location_name,
        "directory":_DIRECTORY_STAGE_ADAPTER.dump_python(retained_stage_directory,mode="json") if retained_stage_directory else None,
        "before_count":import_plan_snapshot.append_before_count,
        "original_frames":{stored_member_name:member_file_identity.encode_file_identity()
                           for stored_member_name,member_file_identity in import_plan_snapshot.target_append_manifest},
    }
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        storage_write_session = database_write_transaction.database_write_session
        import_operation_record = get_media_operation(storage_write_session,media_operation_id)
        original_receipt_fields = dict(import_operation_record.media_operation_receipt or {})
        remaining_item_indices = set()
        for unit_operation_items in _group_import_units(storage_write_session,media_operation_id).values():
            if any(_resolve_import_unit_outcome(unit_operation_items)):
                continue
            for import_item_record in unit_operation_items:
                operation_item_index = import_item_record.operation_item_index
                remaining_item_indices.add(operation_item_index)
                import_item_record.media_operation_item_intent = {
                    **import_item_record.media_operation_item_intent,"checkpoint":snapshot_fields_by_index[operation_item_index],
                }
                retained_frame_record = prepared_frames_by_index.get(operation_item_index)
                if retained_frame_record:
                    import_item_record.media_operation_item_stage = "staged"
                    import_item_record.operation_item_receipt = {
                        "fingerprint":retained_frame_record.staged_media_file.staged_file_identity.encode_file_identity(),
                        "relative_key":media_runtime_service.managed_media_paths.build_asset_relative_key(
                            import_plan_snapshot.media_import_request.imported_media_type,
                            import_item_record.media_operation_item_intent["asset_name"],
                            import_item_record.media_operation_item_intent["stored_filename"],
                        ),
                    }
        pause_receipt_fields["prepared"] = import_operation_record.processed_item_count + len(
            remaining_item_indices.intersection(prepared_frames_by_index)
        )
        pause_receipt_fields["requires_selection"] = any(
            selected_import_entry.plan_item_index in remaining_item_indices
            and not selected_import_entry.prepared_import_frame
            and selected_import_entry.source_asset_id is None
            for selected_import_entry in paused_entry_snapshots
        )
        pause_receipt_fields["version"] = original_receipt_fields.get("pause_version",0)+1
        import_operation_record.media_operation_receipt = {
            **original_receipt_fields,"pause":pause_receipt_fields,"pause_version":pause_receipt_fields["version"],
        }
        import_operation_record.media_operation_status = "paused"
        import_operation_record.media_operation_phase = "preparing"
        import_operation_record.media_operation_error = {"code":"insufficient_space","stage":"preparing","reason_code":"insufficient_space","request_id":None}
        is_cancellation_requested = import_operation_record.is_cancellation_requested
    media_runtime_service.paused_plans_by_operation[media_operation_id] = replace(
        import_plan_snapshot, retained_stage_directory=retained_stage_directory,
        import_entry_snapshots=tuple(selected_import_entry for selected_import_entry in paused_entry_snapshots
                                     if selected_import_entry.plan_item_index in remaining_item_indices)
    )
    if is_cancellation_requested:
        cancel_paused_import(media_runtime_service,media_operation_id)


def restore_queued_continuation(
    media_runtime_service: MediaLibraryService, media_operation_id: int
) -> AcceptedMediaOperation:
    """Restore a paused import after its continuation cannot enter the queue.

    Args:
        media_runtime_service: Runtime owning the operation and its staged files.
        media_operation_id: Original import operation.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        import_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        saved_import_receipt = dict(import_operation_record.media_operation_receipt or {})
        if import_operation_record.media_operation_status != "queued" or not saved_import_receipt.get("pause"):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        next_pause_version = saved_import_receipt["pause_version"] + 1
        import_operation_record.media_operation_receipt = {
            **saved_import_receipt,
            "pause_version": next_pause_version,
            "pause": {**saved_import_receipt["pause"], "version": next_pause_version},
        }
        import_operation_record.media_operation_status = "paused"
        import_operation_record.media_operation_phase = "preparing"
        import_operation_record.media_operation_error = _build_queue_rejection_error()
        is_cancellation_requested = import_operation_record.is_cancellation_requested
    if is_cancellation_requested:
        cancel_paused_import(media_runtime_service, media_operation_id)
    return AcceptedMediaOperation(
        operation_id=media_operation_id, kind="import",
        status="cancelled" if is_cancellation_requested else "paused",
    )


def _read_pause_checkpoint(
    media_runtime_service: MediaLibraryService, media_operation_id: int, import_resume_request: ImportResumeRequest | None,
) -> _ImportPlanSnapshot | AcceptedMediaOperation:
    """Recover the original intent without trusting paths from serialized task state.

    Args:
        media_runtime_service: Library holding any still-authorized selection.
        media_operation_id: Paused operation.
        import_resume_request: Reviewed revision, omitted only for cleanup.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
        import_operation_record = get_media_operation(storage_read_session,media_operation_id)
        if not import_operation_record or import_operation_record.media_operation_kind != "import":
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        saved_import_receipt = import_operation_record.media_operation_receipt or {}
        operation_caller_scope = import_operation_record.media_operation_caller_scope
        if import_resume_request:
            prior_resume_versions = saved_import_receipt.get("resume_keys",{})
            if import_resume_request.operation_idempotency_key in prior_resume_versions:
                if prior_resume_versions[import_resume_request.operation_idempotency_key] != [import_resume_request.expected_pause_version,import_resume_request.replacement_preview_id]:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                return AcceptedMediaOperation(operation_id=media_operation_id,kind="import",status=import_operation_record.media_operation_status)
            if (import_operation_record.is_cancellation_requested or saved_import_receipt.get("pause_version") != import_resume_request.expected_pause_version):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        if import_operation_record.media_operation_status != "paused":
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        paused_import_snapshot = media_runtime_service.paused_plans_by_operation.get(media_operation_id)
        if paused_import_snapshot and (not import_resume_request or not import_resume_request.replacement_preview_id):
            return paused_import_snapshot
        import_preview_id = import_operation_record.media_operation_preview_id
        checkpoint_entry_fields = [
            import_item_record.media_operation_item_intent["checkpoint"]
            for unit_operation_items in _group_import_units(storage_read_session,media_operation_id).values()
            if not any(_resolve_import_unit_outcome(unit_operation_items))
            for import_item_record in unit_operation_items
        ]
    if not checkpoint_entry_fields:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    reselected_paths_by_identity: dict[MediaFileIdentity,Path] = {}
    if import_resume_request and import_resume_request.replacement_preview_id:
        from .preview import _load_owned_import_plan

        replacement_import_plan = _load_owned_import_plan(media_runtime_service,import_resume_request.replacement_preview_id,"workbench")
        if not replacement_import_plan.is_native_selection or replacement_import_plan.consumed_operation_id:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        reselected_paths_by_identity = {
            selected_import_entry.source_file_fingerprint:selected_import_entry.source_file_path
            for selected_import_entry in replacement_import_plan.import_entry_snapshots if selected_import_entry.source_file_fingerprint
        }
    restored_import_entries = []
    for stored_entry_fields in checkpoint_entry_fields:
        restored_import_entry = _ENTRY_SNAPSHOT_ADAPTER.validate_python({**stored_entry_fields,"source_file_path":Path()})
        if import_resume_request and not restored_import_entry.prepared_import_frame and restored_import_entry.source_asset_id is None:
            selected_source_path = reselected_paths_by_identity.get(restored_import_entry.source_file_fingerprint)
            if not selected_source_path or selected_source_path.name != restored_import_entry.source_file_name:
                raise AstroPhotoError(ApplicationErrorCode.ASSET_FILE_UNAVAILABLE)
            restored_import_entry = replace(restored_import_entry,source_file_path=selected_source_path)
        restored_import_entries.append(restored_import_entry)
    if import_resume_request:
        from .sources import _load_library_checks, _verify_library_source

        pending_library_entries = tuple(
            import_entry_snapshot for import_entry_snapshot in restored_import_entries
            if import_entry_snapshot.source_asset_id is not None and not import_entry_snapshot.prepared_import_frame
        )
        library_source_checks_by_item = _load_library_checks(media_runtime_service, pending_library_entries)
        for import_entry_index, import_entry_snapshot in enumerate(restored_import_entries):
            if import_entry_snapshot.plan_item_index not in library_source_checks_by_item:
                continue
            _verify_library_source(media_runtime_service, import_entry_snapshot, library_source_checks_by_item)
            source_location_id, source_relative_key, _ = library_source_checks_by_item[import_entry_snapshot.plan_item_index]
            source_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(source_location_id)
            restored_import_entries[import_entry_index] = replace(
                import_entry_snapshot, source_file_path=source_media_paths.resolve_managed_file_path(source_relative_key)
            )
    pause_receipt_fields = saved_import_receipt["pause"]
    import_request_fields = dict(saved_import_receipt["request_metadata"])
    import_request_fields.pop("sequence_groups", None)
    restored_import_request = MediaImportInput.model_validate({
        **import_request_fields,"source":{"kind":"plan","preview_id":import_preview_id,
                                        "indices":[selected_import_entry.input_source_index for selected_import_entry in restored_import_entries]},
    })
    sequence_append_target = restored_import_request.append_target_sequence
    return _ImportPlanSnapshot(
        runtime_media_settings=media_runtime_service.media_runtime_settings, import_preview_id=import_preview_id,
        operation_caller_scope=operation_caller_scope,preview_created_at=datetime.now(UTC),
        media_import_request=restored_import_request,import_entry_snapshots=tuple(restored_import_entries),
        ignored_file_count=0,planned_import_items=(),import_blocker_codes=(),import_warning_codes=(),estimated_peak_bytes=None,
        available_storage_bytes=None,asset_import_origin=saved_import_receipt["origin"],
        equipment_basis_snapshot=EquipmentAssociationBasisInput.model_validate(saved_import_receipt["equipment_basis"]) if saved_import_receipt.get("equipment_basis") else None,
        append_target_id=sequence_append_target.target_asset_identifier if sequence_append_target else None,
        append_target_version=sequence_append_target.expected_asset_version if sequence_append_target else None,
        append_before_count=pause_receipt_fields["before_count"],
        target_append_manifest=tuple((stored_member_name,MediaFileIdentity.decode_file_identity(member_fingerprint_fields))
            for stored_member_name,member_fingerprint_fields in pause_receipt_fields["original_frames"].items()),
        retained_stage_directory=_DIRECTORY_STAGE_ADAPTER.validate_python(pause_receipt_fields["directory"]) if pause_receipt_fields["directory"] else None,
    )


def submit_paused_import(
    media_runtime_service: MediaLibraryService, media_operation_id: int, import_resume_request: ImportResumeRequest
) -> AcceptedMediaOperation:
    """Validate the pending files outside the writer and queue the exact original operation.

    Args:
        media_runtime_service: Live library and outstanding operation authorizations.
        media_operation_id: Stable task identifier.
        import_resume_request: User-confirmed pause revision and optional fresh native selection.
    """
    from .commit import _allocate_image_stage_keys, _submit_import_job

    import_plan_snapshot = _read_pause_checkpoint(media_runtime_service,media_operation_id,import_resume_request)
    if isinstance(import_plan_snapshot,AcceptedMediaOperation):
        return import_plan_snapshot
    storage_management_service = media_runtime_service.storage_management_service
    if storage_management_service:
        storage_allocation_policy = storage_management_service.read_allocation_policy("assets")
        for selected_location_id in {import_entry_snapshot.storage_location_id for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots}:
            selected_location_entry = storage_allocation_policy.storage_locations_by_id.get(selected_location_id)
            if not selected_location_entry or selected_location_entry.location_availability_status != "online":
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
            if storage_allocation_policy.available_bytes_by_volume[selected_location_entry.storage_volume_id] <= 0:
                raise AstroPhotoError(ApplicationErrorCode.INSUFFICIENT_DISK_SPACE)
    retained_stage_directory = import_plan_snapshot.retained_stage_directory
    try:
        if retained_stage_directory:
            retained_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(import_plan_snapshot.import_entry_snapshots[0].storage_location_id)
            assert_directory_identity(retained_media_paths.resolve_asset_stage_path(retained_stage_directory.directory_stage_key),
                                      retained_stage_directory.stage_directory_identity)
        for selected_import_entry in import_plan_snapshot.import_entry_snapshots:
            if selected_import_entry.prepared_import_frame:
                retained_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(selected_import_entry.storage_location_id)
                retained_stage_file = selected_import_entry.prepared_import_frame.staged_media_file
                retained_stage_path, _ = retained_media_paths.resolve_stage_destination(retained_stage_file.storage_relative_key)
                assert_file_identity(retained_stage_path,retained_stage_file.staged_file_identity)
            elif selected_import_entry.source_file_fingerprint:
                assert_file_identity(selected_import_entry.source_file_path,selected_import_entry.source_file_fingerprint)
    except (OSError,ValueError,TypeError) as source_access_error:
        raise AstroPhotoError(ApplicationErrorCode.ASSET_FILE_UNAVAILABLE) from source_access_error
    operation_stage_keys_by_unit = _allocate_image_stage_keys(media_runtime_service,media_operation_id,import_plan_snapshot)
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        storage_write_session = database_write_transaction.database_write_session
        import_operation_record = get_media_operation(storage_write_session,media_operation_id)
        saved_import_receipt = dict(import_operation_record.media_operation_receipt or {})
        if (import_operation_record.media_operation_status != "paused" or import_operation_record.is_cancellation_requested
            or saved_import_receipt.get("pause_version") != import_resume_request.expected_pause_version):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        saved_import_receipt["resume_keys"] = {
            **saved_import_receipt.get("resume_keys",{}),
            import_resume_request.operation_idempotency_key:[import_resume_request.expected_pause_version,import_resume_request.replacement_preview_id],
        }
        if operation_stage_keys_by_unit:
            for import_unit_index,unit_operation_items in _group_import_units(storage_write_session,media_operation_id).items():
                if import_unit_index in operation_stage_keys_by_unit:
                    import_item_record = unit_operation_items[0]
                    import_item_record.media_operation_item_intent = {
                        **import_item_record.media_operation_item_intent,"asset_stage_key":operation_stage_keys_by_unit[import_unit_index]
                    }
        import_operation_record.media_operation_receipt = saved_import_receipt
        import_operation_record.media_operation_status = "queued"
        import_operation_record.media_operation_phase = "queued"
        import_operation_record.media_operation_error = None
        database_write_transaction.write_receipt_reference={"operation_id":media_operation_id}
    media_runtime_service.paused_plans_by_operation[media_operation_id] = import_plan_snapshot
    return _submit_import_job(
        media_runtime_service, media_operation_id, import_plan_snapshot, operation_stage_keys_by_unit,
        is_retry_submission=False, is_resume_submission=True,
    )


def cancel_paused_import(media_runtime_service: MediaLibraryService,media_operation_id: int) -> None:
    """Release the task's private stages and keep every already registered image.

    Args:
        media_runtime_service: Authoritative library and registered locations.
        media_operation_id: Paused task with a durable cancellation request.
    """
    from .commit import _finish_import_operation

    paused_import_snapshot = _read_pause_checkpoint(media_runtime_service,media_operation_id,None)
    if isinstance(paused_import_snapshot,AcceptedMediaOperation):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    retained_stage_directory = paused_import_snapshot.retained_stage_directory
    if retained_stage_directory:
        retained_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(paused_import_snapshot.import_entry_snapshots[0].storage_location_id)
        publication.remove_interrupted_asset_stage(
            retained_media_paths,retained_stage_directory.directory_stage_key,
            {selected_import_entry.publication_file_name:selected_import_entry.prepared_import_frame.staged_media_file.staged_file_identity
             for selected_import_entry in paused_import_snapshot.import_entry_snapshots if selected_import_entry.prepared_import_frame},
            expected_directory_identity=retained_stage_directory.stage_directory_identity,
        )
    else:
        for selected_import_entry in paused_import_snapshot.import_entry_snapshots:
            if selected_import_entry.prepared_import_frame:
                retained_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(selected_import_entry.storage_location_id)
                staging.remove_staged_file(retained_media_paths,selected_import_entry.prepared_import_frame.staged_media_file)
    _finish_import_operation(media_runtime_service,media_operation_id,is_operation_cancelled=True)
