"""Generate members directly inside the private directory of a new asset."""

from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import nullcontext
from itertools import batched

from ....core.config.system import RuntimeMediaSettings
from ....core.filesystem.paths import validate_storage_filename
from ....database.repositories.media_operations import get_media_operation, load_operation_checkpoint, update_media_operation
from ....storage.media import MediaFileIdentity, StagedAssetDirectoryRecord
from ...storage.capacity import is_volume_full
from ..decoding import MediaDecodeError, MediaProbeFactsRecord
from ..operations import _OperationCancelledError, _set_operation_item
from ..runner import MediaOperationControlState
from ..runtime import MediaLibraryService
from .models import _ImportEntrySnapshot
from .prepare import _measure_conversion_slots, prepare_import_file
from .sources import _load_library_checks, _verify_library_source

type FileRegistrationFields = tuple[MediaProbeFactsRecord, dict[str, object]]


def collect_staged_members[TImportMember, TStageResult](
    selected_import_members: Iterable[TImportMember],
    stage_member_callback: Callable[[TImportMember], TStageResult],
    available_worker_count: int,
    operation_control_state: MediaOperationControlState,
    *,
    should_stop_on_error: bool,
) -> Iterator[tuple[TImportMember, TStageResult | None, BaseException | None]]:
    """Refill freed slots and drain successful writes even when their siblings fail.

    Args:
        selected_import_members: Independent image units or ordered sequence members.
        stage_member_callback: File work with no database session.
        available_worker_count: Upper bound shared by decoding and compression.
        operation_control_state: Cancellation and shutdown signals.
        should_stop_on_error: Stop issuing new sequence members after a failure.

    Yields:
        Original member and either its completed output or the raised error.
    """
    pending_member_iterator = iter(selected_import_members)
    is_submission_finished = False
    with ThreadPoolExecutor(max_workers=available_worker_count, thread_name_prefix="image-stage") as stage_worker_pool:
        member_by_future = {}
        while True:
            while (
                not is_submission_finished
                and not operation_control_state.stage_failure_event.is_set()
                and not operation_control_state.is_stop_requested
                and len(member_by_future) < available_worker_count
            ):
                try:
                    selected_import_member = next(pending_member_iterator)
                except StopIteration:
                    is_submission_finished = True
                    break
                member_by_future[stage_worker_pool.submit(stage_member_callback, selected_import_member)] = selected_import_member
            if not member_by_future:
                return
            completed_stage_futures, _ = wait(member_by_future, return_when=FIRST_COMPLETED)
            for completed_stage_future in completed_stage_futures:
                selected_import_member = member_by_future.pop(completed_stage_future)
                stage_failure_error = completed_stage_future.exception()
                if stage_failure_error is not None:
                    is_submission_finished |= should_stop_on_error or is_volume_full(stage_failure_error)
                    yield selected_import_member, None, stage_failure_error
                else:
                    yield selected_import_member, completed_stage_future.result(), None


def stage_import_members(
    media_runtime_service: MediaLibraryService,
    media_runtime_settings: RuntimeMediaSettings,
    media_operation_id: int,
    import_entry_snapshots: list[_ImportEntrySnapshot],
    operation_control_state: MediaOperationControlState,
    staged_asset_directory: StagedAssetDirectoryRecord,
    staged_manifest_by_name: dict[str, MediaFileIdentity],
    registration_fields_by_item: dict[int, FileRegistrationFields],
    *,
    should_persist_progress: bool = True,
) -> None:
    """Prepare staged media files in checkpoint batches inside a private asset directory.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_runtime_settings: Effective media conversion and admission limits.
        media_operation_id: Identifier of the durable media operation.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
        operation_control_state: Shared cancellation and stop state for worker execution.
        staged_asset_directory: Private operation-owned directory receiving staged files.
        staged_manifest_by_name: Staged identities indexed by final stored filename.
        registration_fields_by_item: Stored file facts and conversion metadata by plan item index.
        should_persist_progress: Whether checkpoints should be committed for this staging call.
    """

    def stage_import_member(
        import_entry_snapshot: _ImportEntrySnapshot,
    ) -> tuple[MediaFileIdentity, MediaProbeFactsRecord, dict[str, object]]:
        """Prepare one entry and return its staged identity, facts, and conversion metadata.

        Args:
            import_entry_snapshot: One immutable import entry.
        """
        if import_entry_snapshot.source_asset_id is not None and not import_entry_snapshot.prepared_import_frame:
            _verify_library_source(media_runtime_service, import_entry_snapshot, library_source_checks_by_item)
        stored_file_name = validate_storage_filename(import_entry_snapshot.publication_file_name)
        staged_media_file, managed_media_facts, conversion_metadata_record = prepare_import_file(
            media_runtime_service,
            import_entry_snapshot,
            f"{staged_asset_directory.directory_stage_key}/{stored_file_name}",
            operation_control_state,
            stage_directory_identity=staged_asset_directory.stage_directory_identity,
            media_runtime_settings=media_runtime_settings,
        )
        return staged_media_file.staged_file_identity, managed_media_facts, conversion_metadata_record

    first_member_probe = import_entry_snapshots[0].media_probe_result
    if first_member_probe.import_media_action == "checking" and should_persist_progress:
        maximum_stage_workers = max(1, media_runtime_settings.conversion_worker_count // media_runtime_settings.media_worker_count)
        first_sequence_entry = import_entry_snapshots[0]
        frame_layouts_by_index = {}
        for import_entry_batch in batched(import_entry_snapshots, media_runtime_settings.import_checkpoint_files):
            first_member_error = None
            for selected_import_entry, member_stage_result, member_stage_failure in collect_staged_members(
                import_entry_batch, stage_import_member, maximum_stage_workers, operation_control_state, should_stop_on_error=True
            ):
                if member_stage_result is not None:
                    staged_member_identity, staged_media_facts, member_conversion_metadata = member_stage_result
                    staged_manifest_by_name[selected_import_entry.publication_file_name] = staged_member_identity
                    registration_fields_by_item[selected_import_entry.plan_item_index] = (staged_media_facts, member_conversion_metadata)
                    current_frame_layout = (
                        staged_media_facts.image_width_pixels,
                        staged_media_facts.image_height_pixels,
                        staged_media_facts.image_channel_count,
                        staged_media_facts.sample_data_type,
                    )
                    frame_layouts_by_index[selected_import_entry.plan_item_index] = current_frame_layout
                    # Completion order cannot decide which frame defines the sequence layout.
                    first_frame_layout = frame_layouts_by_index.get(first_sequence_entry.plan_item_index)
                    if first_frame_layout is not None and first_member_error is None:
                        comparable_frame_entries = (
                            import_entry_batch if selected_import_entry is first_sequence_entry else (selected_import_entry,)
                        )
                        for candidate_frame_entry in comparable_frame_entries:
                            if frame_layouts_by_index.get(candidate_frame_entry.plan_item_index, first_frame_layout) != first_frame_layout:
                                first_member_error = MediaDecodeError("image_structure_conflict")
                                operation_control_state.failed_source_name = candidate_frame_entry.source_file_name
                                operation_control_state.failed_source_index = candidate_frame_entry.input_source_index
                                operation_control_state.stage_failure_event.set()
                                break
                    if not selected_import_entry.prepared_import_frame:
                        media_runtime_service.prepared_counts_by_operation[media_operation_id] += 1
                if member_stage_failure is not None and first_member_error is None:
                    first_member_error = member_stage_failure
                    operation_control_state.failed_source_name = selected_import_entry.source_file_name
                    operation_control_state.failed_source_index = selected_import_entry.input_source_index
                    if not isinstance(member_stage_failure, _OperationCancelledError):
                        operation_control_state.stage_failure_event.set()
            if first_member_error:
                raise first_member_error
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            is_final_import_batch = import_entry_batch[-1] is import_entry_snapshots[-1]
            staged_identities_by_item = {
                selected_import_entry.plan_item_index: staged_manifest_by_name[
                    selected_import_entry.publication_file_name
                ].encode_file_identity()
                for selected_import_entry in import_entry_batch
            }
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                checkpoint_write_session = database_write_transaction.database_write_session
                checkpoint_operation_record = get_media_operation(checkpoint_write_session, media_operation_id)
                if checkpoint_operation_record is None or checkpoint_operation_record.is_cancellation_requested:
                    raise _OperationCancelledError
                for checkpoint_item_record in load_operation_checkpoint(
                    checkpoint_write_session, media_operation_id, staged_identities_by_item.keys()
                ):
                    checkpoint_item_record.media_operation_item_stage = "publishing" if is_final_import_batch else "staged"
                    checkpoint_item_record.operation_item_receipt = {
                        "fingerprint": staged_identities_by_item[checkpoint_item_record.operation_item_index]
                    }
                if is_final_import_batch:
                    checkpoint_operation_record.media_operation_phase = "publishing"
        return
    conversion_slot_count = (
        _measure_conversion_slots(media_runtime_settings, import_entry_snapshots)
        if first_member_probe.import_media_action == "to_zarr"
        else 1
    )
    with (
        ThreadPoolExecutor(max_workers=conversion_slot_count, thread_name_prefix="image-stage")
        if conversion_slot_count > 1
        else nullcontext() as conversion_worker_executor
    ):
        for import_entry_batch in batched(import_entry_snapshots, media_runtime_service.media_runtime_settings.import_checkpoint_files):
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            library_source_checks_by_item = _load_library_checks(
                media_runtime_service, tuple(import_entry_snapshot for import_entry_snapshot in import_entry_batch
                                             if not import_entry_snapshot.prepared_import_frame)
            )
            for conversion_window_entries in batched(import_entry_batch, conversion_slot_count):
                if operation_control_state.is_stop_requested:
                    raise _OperationCancelledError
                staged_conversion_futures = (
                    [
                        conversion_worker_executor.submit(stage_import_member, import_entry_snapshot)
                        for import_entry_snapshot in conversion_window_entries
                    ]
                    if conversion_worker_executor
                    else []
                )
                first_staging_error: BaseException | None = None
                for conversion_slot_index, import_entry_snapshot in enumerate(conversion_window_entries):
                    try:
                        staged_file_identity, managed_media_facts, conversion_metadata_record = (
                            staged_conversion_futures[conversion_slot_index].result()
                            if conversion_worker_executor
                            else stage_import_member(import_entry_snapshot)
                        )
                    except BaseException as raised_operation_error:
                        # Drain successful siblings so rollback knows their exact file identities.
                        first_staging_error = first_staging_error or raised_operation_error
                        continue
                    if should_persist_progress and not import_entry_snapshot.prepared_import_frame:
                        media_runtime_service.prepared_counts_by_operation[media_operation_id] += 1
                    staged_manifest_by_name[import_entry_snapshot.publication_file_name] = staged_file_identity
                    registration_fields_by_item[import_entry_snapshot.plan_item_index] = (
                        managed_media_facts,
                        conversion_metadata_record,
                    )
                if first_staging_error is not None:
                    raise first_staging_error
            if not should_persist_progress:
                continue
            is_final_import_batch = import_entry_batch[-1] is import_entry_snapshots[-1]
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                if is_final_import_batch:
                    update_media_operation(
                        database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "publishing"}
                    )
                for import_entry_snapshot in import_entry_batch:
                    staged_file_identity = staged_manifest_by_name[import_entry_snapshot.publication_file_name]
                    _set_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        import_entry_snapshot.plan_item_index,
                        operation_item_stage="publishing" if is_final_import_batch else "staged",
                        operation_result_payload={"fingerprint": staged_file_identity.encode_file_identity()},
                    )
