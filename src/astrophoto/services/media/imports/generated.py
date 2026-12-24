"""Generate members directly inside the private directory of a new asset."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from itertools import batched

from ....core.config.system import RuntimeMediaSettings
from ....core.filesystem.paths import validate_storage_filename
from ....database.repositories.media_operations import update_media_operation
from ....storage.media import MediaFileIdentity, StagedAssetDirectoryRecord
from ..decoding import MediaProbeFactsRecord
from ..operations import _OperationCancelledError, _set_operation_item
from ..runner import MediaOperationControlState
from ..runtime import MediaLibraryService
from .models import _ImportEntrySnapshot
from .prepare import ConversionRequestCallback, _measure_conversion_slots, prepare_import_file
from .sources import _load_library_checks, _verify_library_source


def stage_import_members(
    media_runtime_service: MediaLibraryService,
    media_runtime_settings: RuntimeMediaSettings,
    media_operation_id: int,
    import_entry_snapshots: list[_ImportEntrySnapshot],
    operation_control_state: MediaOperationControlState,
    take_conversion_callback: ConversionRequestCallback,
    staged_asset_directory: StagedAssetDirectoryRecord,
    staged_manifest_by_name: dict[str, MediaFileIdentity],
    converted_payloads_by_item: dict[int, tuple[MediaProbeFactsRecord, dict[str, object]]],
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
        take_conversion_callback: Callback returning a prefetched converted payload.
        staged_asset_directory: Private operation-owned directory receiving staged files.
        staged_manifest_by_name: Staged identities indexed by final stored filename.
        converted_payloads_by_item: Converted facts and metadata indexed by plan item index.
        should_persist_progress: Whether checkpoints should be committed for this staging call.
    """

    def write_import_callback(import_entry_snapshot: _ImportEntrySnapshot):
        """Prepare one entry and return its staged identity, facts, and conversion metadata.

        Args:
            import_entry_snapshot: One immutable import entry.
        """
        if import_entry_snapshot.source_asset_id is not None:
            _verify_library_source(media_runtime_service, import_entry_snapshot, library_source_checks_by_item)
        stored_file_name = validate_storage_filename(import_entry_snapshot.stored_file_name or import_entry_snapshot.source_file_name)
        staged_media_file, managed_media_facts, conversion_metadata_record = prepare_import_file(
            media_runtime_service,
            import_entry_snapshot,
            f"{staged_asset_directory.directory_stage_key}/{stored_file_name}",
            take_conversion_callback,
            operation_control_state,
            stage_directory_identity=staged_asset_directory.stage_directory_identity,
        )
        return (
            MediaFileIdentity.decode_file_identity(staged_media_file.staged_file_fingerprint),
            managed_media_facts,
            conversion_metadata_record,
        )

    first_import_item = import_entry_snapshots[0].media_probe_result
    conversion_slot_count = (
        _measure_conversion_slots(media_runtime_settings, import_entry_snapshots)
        if first_import_item.import_media_action == "to_fits" or first_import_item.can_copy_fits
        else 1
    )
    # Image units use the outer prefetch window. A sequence owns its workers until rollback or publication.
    with (
        ThreadPoolExecutor(max_workers=conversion_slot_count, thread_name_prefix="fits-stage")
        if conversion_slot_count > 1
        else nullcontext() as conversion_worker_executor
    ):
        for import_entry_batch in batched(import_entry_snapshots, media_runtime_service.media_runtime_settings.import_checkpoint_files):
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            library_source_checks_by_item = _load_library_checks(media_runtime_service, import_entry_batch)
            for conversion_window_entries in batched(import_entry_batch, conversion_slot_count):
                if operation_control_state.is_stop_requested:
                    raise _OperationCancelledError
                staged_conversion_futures = (
                    [
                        conversion_worker_executor.submit(write_import_callback, operation_work_item)
                        for operation_work_item in conversion_window_entries
                    ]
                    if conversion_worker_executor
                    else []
                )
                operation_error_payload: BaseException | None = None
                for loop_position_index, operation_work_item in enumerate(conversion_window_entries):
                    try:
                        source_file_identity, managed_media_facts, conversion_metadata_record = (
                            staged_conversion_futures[loop_position_index].result()
                            if conversion_worker_executor
                            else write_import_callback(operation_work_item)
                        )
                    except BaseException as raised_operation_error:
                        # Drain successful siblings so rollback knows their exact file identities.
                        operation_error_payload = operation_error_payload or raised_operation_error
                        continue
                    staged_manifest_by_name[operation_work_item.stored_file_name or operation_work_item.source_file_name] = (
                        source_file_identity
                    )
                    converted_payloads_by_item[operation_work_item.plan_item_index] = (managed_media_facts, conversion_metadata_record)
                if operation_error_payload is not None:
                    raise operation_error_payload
            if not should_persist_progress:
                continue
            is_final_import_batch = import_entry_batch[-1] is import_entry_snapshots[-1]
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                if is_final_import_batch:
                    update_media_operation(
                        database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "publishing"}
                    )
                for operation_work_item in import_entry_batch:
                    stored_file_name = operation_work_item.stored_file_name or operation_work_item.source_file_name
                    source_file_fingerprint = staged_manifest_by_name[stored_file_name]
                    _set_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        operation_work_item.plan_item_index,
                        operation_item_stage="publishing" if is_final_import_batch else "staged",
                        operation_result_payload={"fingerprint": source_file_fingerprint.encode_file_identity()},
                    )
