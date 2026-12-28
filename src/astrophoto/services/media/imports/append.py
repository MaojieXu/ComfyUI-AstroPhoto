"""Append verified frames to a sequence and checkpoint each publication batch."""

from __future__ import annotations

from itertools import batched

from sqlalchemy import func, select

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.connection.transactions import DatabaseChangeScope
from ....database.models.assets import ManagedFileRecord, MediaAssetRecord
from ....database.models.base import generate_record_timestamp_utc
from ....database.repositories.assets import append_asset_sources, get_asset_record
from ....database.repositories.media_operations import get_media_operation, update_media_operation, update_media_operation_item
from ....storage.media import MediaFileIdentity, PublishedMediaFile, StagedMediaFile
from ....storage.media import deletions as media_deletion_storage
from ....storage.media import publication as media_publication_service
from ....storage.media import reading as media_reading_service
from ...storage.capacity import is_volume_full
from ..decoding import MediaProbeFactsRecord
from ..operations import _mark_cleanup_pending, _mark_commit_unconfirmed, _OperationCancelledError, _set_operation_item
from ..recovery.imports import delete_append_stage_file
from ..runner import MediaOperationControlState
from ..runtime import MediaLibraryService
from .models import PreparedImportFrameRecord, _ImportEntrySnapshot, _ImportPlanSnapshot
from .pause import ImportVolumeFullError
from .prepare import prepare_import_file
from .registration import build_imported_file_record, load_import_source_inputs
from .sources import _load_library_checks, _verify_library_source

type _StagedFrameRecord = tuple[_ImportEntrySnapshot, StagedMediaFile, MediaProbeFactsRecord, dict[str, object]]
type _PublishedFrameRecord = tuple[_ImportEntrySnapshot, PublishedMediaFile, MediaProbeFactsRecord, dict[str, object]]


def _append_sequence_unit(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_plan_snapshot: _ImportPlanSnapshot,
    import_entry_snapshots: list[_ImportEntrySnapshot],
    target_sequence_name: str,
    operation_control_state: MediaOperationControlState,
) -> None:
    """Stage, verify, and publish every frame appended to an existing sequence.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
        target_sequence_name: Name verified by the caller before dispatching the sequence.
        operation_control_state: Shared cancellation and stop state for worker execution.
    """
    if (
        import_plan_snapshot.append_target_id is None
        or import_plan_snapshot.append_target_version is None
        or import_plan_snapshot.append_before_count is None
    ):
        raise ValueError("Append plan has no target snapshot")
    first_import_item = import_entry_snapshots[0]
    files_per_checkpoint = media_runtime_service.media_runtime_settings.import_checkpoint_files
    staged_append_frames: list[_StagedFrameRecord] = []
    published_append_frames: list[_PublishedFrameRecord] = []
    is_append_registering = False
    try:
        for import_entry_batch in batched(import_entry_snapshots, files_per_checkpoint):
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            library_source_checks_by_item = _load_library_checks(
                media_runtime_service, tuple(import_entry_snapshot for import_entry_snapshot in import_entry_batch
                                             if not import_entry_snapshot.prepared_import_frame)
            )
            allocated_stage_keys = [
                import_entry_snapshot.prepared_import_frame.staged_media_file.storage_relative_key
                if import_entry_snapshot.prepared_import_frame
                else media_runtime_service.managed_media_paths.allocate_operation_stage_key(
                    media_operation_id, import_entry_snapshot.plan_item_index
                )
                for import_entry_snapshot in import_entry_batch
            ]
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                if import_entry_batch[0] is first_import_item:
                    update_media_operation(
                        database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "preparing"}
                    )
                for import_entry_snapshot, operation_stage_key in zip(import_entry_batch, allocated_stage_keys, strict=True):
                    _set_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        import_entry_snapshot.plan_item_index,
                        operation_item_stage="staging",
                        operation_item_intent={"stage_key": operation_stage_key},
                    )
            for import_entry_snapshot, operation_stage_key in zip(import_entry_batch, allocated_stage_keys, strict=True):
                if operation_control_state.is_stop_requested:
                    raise _OperationCancelledError
                if import_entry_snapshot.source_asset_id is not None and not import_entry_snapshot.prepared_import_frame:
                    _verify_library_source(media_runtime_service, import_entry_snapshot, library_source_checks_by_item)
                staged_media_file, managed_media_facts, conversion_metadata_record = prepare_import_file(
                    media_runtime_service,
                    import_entry_snapshot,
                    operation_stage_key,
                    operation_control_state,
                    media_runtime_settings=import_plan_snapshot.runtime_media_settings,
                )
                staged_append_frames.append((import_entry_snapshot, staged_media_file, managed_media_facts, conversion_metadata_record))
                if not import_entry_snapshot.prepared_import_frame:
                    media_runtime_service.prepared_counts_by_operation[media_operation_id] += 1

            # A rename can finish before the next checkpoint. Persist both names and the identity first.
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                for import_entry_snapshot, staged_media_file, _, _ in staged_append_frames[-len(import_entry_batch) :]:
                    target_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key(
                        "sequence",
                        target_sequence_name,
                        import_entry_snapshot.publication_file_name,
                    )
                    _set_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        import_entry_snapshot.plan_item_index,
                        operation_item_stage="staged",
                        operation_result_payload={
                            "relative_key": target_relative_key,
                            "fingerprint": staged_media_file.staged_file_identity.encode_file_identity(),
                        },
                    )
                if import_entry_batch[-1] is import_entry_snapshots[-1]:
                    update_media_operation(database_write_transaction.database_write_session, media_operation_id, {"phase": "publishing"})

        if operation_control_state.is_stop_requested:
            raise _OperationCancelledError
        frame_count_statement = (
            select(func.count())
            .select_from(ManagedFileRecord)
            .where(ManagedFileRecord.media_asset_id == import_plan_snapshot.append_target_id)
        )
        with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
            _validate_append_target(
                get_asset_record(database_read_session, import_plan_snapshot.append_target_id),
                database_read_session.execute(frame_count_statement).scalar_one(),
                import_plan_snapshot,
            )
        expected_identities_by_name = dict(import_plan_snapshot.target_append_manifest)
        _verify_append_directory(media_runtime_service, import_plan_snapshot, expected_identities_by_name)
        for staged_file_batch in batched(staged_append_frames, files_per_checkpoint):
            for import_entry_snapshot, staged_media_file, managed_media_facts, conversion_metadata_record in staged_file_batch:
                if operation_control_state.is_stop_requested:
                    raise _OperationCancelledError
                published_media_file = media_publication_service.publish_staged_file(
                    media_runtime_service.managed_media_paths,
                    staged_media_file,
                    asset_media_type="sequence",
                    media_asset_name=target_sequence_name,
                    stored_media_filename=import_entry_snapshot.publication_file_name,
                )
                published_append_frames.append(
                    (import_entry_snapshot, published_media_file, managed_media_facts, conversion_metadata_record)
                )
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                for import_entry_snapshot, published_media_file, _, _ in published_append_frames[-len(staged_file_batch) :]:
                    _set_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        import_entry_snapshot.plan_item_index,
                        operation_item_stage="published",
                        operation_result_payload={"relative_key": published_media_file.published_relative_key},
                    )
                if len(published_append_frames) == len(import_entry_snapshots):
                    update_media_operation(database_write_transaction.database_write_session, media_operation_id, {"phase": "committing"})

        for _, published_media_file, _, _ in published_append_frames:
            expected_identities_by_name[published_media_file.stored_media_filename] = published_media_file.published_file_identity
        _verify_append_directory(media_runtime_service, import_plan_snapshot, expected_identities_by_name)
        if operation_control_state.is_stop_requested:
            raise _OperationCancelledError
        is_append_registering = True
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            database_write_session = database_write_transaction.database_write_session
            append_target_record = get_asset_record(database_write_session, import_plan_snapshot.append_target_id)
            # Frame positions remain sparse after deletion. Read both facts under the writer lock.
            current_file_count, last_file_position = database_write_session.execute(
                frame_count_statement.add_columns(func.max(ManagedFileRecord.managed_file_position))
            ).one()
            media_asset_record = _validate_append_target(append_target_record, current_file_count, import_plan_snapshot)
            asset_provenance_inputs = load_import_source_inputs(database_write_session, import_entry_snapshots)
            media_asset_record.asset_row_version += 1
            media_asset_record.asset_last_used_at_utc = generate_record_timestamp_utc()
            for sequence_frame_position, (
                import_entry_snapshot,
                published_media_file,
                managed_media_facts,
                conversion_metadata_record,
            ) in enumerate(published_append_frames, start=last_file_position + 1):
                database_write_session.add(
                    build_imported_file_record(
                        media_asset_id=media_asset_record.media_asset_id,
                        managed_file_position=sequence_frame_position,
                        source_file_name=import_entry_snapshot.source_file_name,
                        stored_file_name=published_media_file.stored_media_filename,
                        published_file_identity=published_media_file.published_file_identity,
                        managed_media_facts=managed_media_facts,
                        conversion_metadata_record=conversion_metadata_record,
                    )
                )
            database_write_session.flush()
            append_asset_sources(database_write_session, media_asset_record.media_asset_id, asset_provenance_inputs)
            media_operation_record = get_media_operation(database_write_session, media_operation_id)
            if media_operation_record is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            media_operation_receipt = dict(media_operation_record.media_operation_receipt or {})
            append_receipt_fields = {
                "asset_id": media_asset_record.media_asset_id,
                "added_count": len(published_append_frames),
                "file_count": import_plan_snapshot.append_before_count + len(published_append_frames),
                "row_version": media_asset_record.asset_row_version,
            }
            media_operation_receipt.update({"append": True, "append_result": append_receipt_fields})
            for appended_frame_index, (import_entry_snapshot, published_media_file, _, _) in enumerate(published_append_frames):
                update_media_operation_item(
                    database_write_session,
                    media_operation_id,
                    import_entry_snapshot.plan_item_index,
                    {
                        "asset_id": media_asset_record.media_asset_id,
                        "stage": "committed",
                        "error": None,
                        "result": {**append_receipt_fields, "relative_key": published_media_file.published_relative_key}
                        if appended_frame_index == 0
                        else {"relative_key": published_media_file.published_relative_key},
                    },
                )
            update_media_operation(
                database_write_session,
                media_operation_id,
                {
                    "processed": media_operation_record.processed_item_count + len(published_append_frames),
                    "receipt": media_operation_receipt,
                    "target_asset_id": media_asset_record.media_asset_id,
                },
            )
            database_write_transaction.write_receipt_reference = {
                "resource_id": media_asset_record.media_asset_id,
                "operation_id": media_operation_id,
            }
            database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
    except BaseException as raised_operation_error:
        if is_volume_full(raised_operation_error) and not is_append_registering:
            # Only the uncommitted append owns these frames. Return them to the
            # original stage keys before recording a resumable checkpoint.
            try:
                for staged_frame_record, published_frame_record in zip(staged_append_frames, published_append_frames, strict=False):
                    staged_media_file = staged_frame_record[1]
                    media_deletion_storage.stage_file_deletion(
                        media_runtime_service.managed_media_paths,
                        published_frame_record[1].published_relative_key,
                        media_operation_id,
                        staged_media_file.staged_file_identity,
                        requested_stage_key=staged_media_file.storage_relative_key,
                    )
            except (OSError, ValueError, AstroPhotoError) as restaging_failure_error:
                _mark_cleanup_pending(media_runtime_service, media_operation_id)
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT) from restaging_failure_error
            raise ImportVolumeFullError(
                {
                    selected_import_entry.plan_item_index: PreparedImportFrameRecord(
                        staged_media_file, managed_media_facts, conversion_metadata_record
                    )
                    for selected_import_entry, staged_media_file, managed_media_facts, conversion_metadata_record in staged_append_frames
                }
            ) from raised_operation_error
        if (
            isinstance(raised_operation_error, AstroPhotoError)
            and raised_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            _mark_commit_unconfirmed(media_runtime_service, media_operation_id)
            raise
        is_cleanup_pending = False
        for import_entry_snapshot, staged_media_file, _, _ in reversed(staged_append_frames):
            try:
                target_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key(
                    "sequence",
                    target_sequence_name,
                    import_entry_snapshot.publication_file_name,
                )
                delete_append_stage_file(media_runtime_service, media_operation_id, staged_media_file, target_relative_key)
            except Exception:
                is_cleanup_pending = True
        if is_cleanup_pending:
            _mark_cleanup_pending(media_runtime_service, media_operation_id)
        elif is_volume_full(raised_operation_error):
            raise ImportVolumeFullError({}, is_publication_reverted=True) from raised_operation_error
        raise


def _validate_append_target(
    media_asset_record: MediaAssetRecord | None, current_file_count: int, import_plan_snapshot: _ImportPlanSnapshot
) -> MediaAssetRecord:
    """Require the previewed sequence and file count in the caller's current snapshot.

    Args:
        media_asset_record: Target loaded before publication or under the registration lock.
        current_file_count: Number of files in that same database snapshot.
        import_plan_snapshot: Previewed target revision and frame count.

    Returns:
        The verified sequence in the caller's session.
    """
    if (
        media_asset_record is None
        or media_asset_record.asset_media_type != "sequence"
        or media_asset_record.asset_row_version != import_plan_snapshot.append_target_version
        or current_file_count != import_plan_snapshot.append_before_count
    ):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    return media_asset_record


def _verify_append_directory(
    media_runtime_service: MediaLibraryService,
    import_plan_snapshot: _ImportPlanSnapshot,
    expected_identities_by_name: dict[str, MediaFileIdentity],
) -> None:
    """Compare the live sequence directory with the expected files at this publication stage.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        expected_identities_by_name: Previewed files plus any frames published by this operation.
    """
    actual_managed_manifest = dict(
        media_reading_service.list_asset_entries(
            media_runtime_service.managed_media_paths,
            "sequence",
            import_plan_snapshot.import_entry_snapshots[0].target_asset_name or "",
        )
    )
    if actual_managed_manifest != expected_identities_by_name:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "managed_files_changed"})
