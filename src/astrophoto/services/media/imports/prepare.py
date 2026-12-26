"""Bounded in-memory conversion. Only the coordinator touches durable state."""

import shutil
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from typing import BinaryIO

from ....core.config.system import RuntimeMediaSettings
from ....storage.media import MediaDirectoryIdentity, StagedMediaFile, reading, staging
from .. import decoding
from ..decoding.video import convert_to_ser
from ..operations import _OperationCancelledError
from ..runner import MediaOperationControlState
from ..runtime import MediaLibraryService
from .models import _ImportEntrySnapshot

type ConvertedMediaPayload = tuple[decoding.MediaConversionResult, bytes]
type ConversionRequestCallback = Callable[[_ImportEntrySnapshot], ConvertedMediaPayload]


def _convert_import_source(
    media_runtime_settings: RuntimeMediaSettings,
    import_entry_snapshot: _ImportEntrySnapshot,
    operation_control_state: MediaOperationControlState,
) -> ConvertedMediaPayload:
    """Convert one verified source stream to FITS while honoring cancellation.

    Args:
        media_runtime_settings: Effective media conversion and admission limits.
        import_entry_snapshot: One immutable import entry.
        operation_control_state: Shared cancellation and stop state for worker execution.
    """
    if operation_control_state.is_stop_requested:
        raise _OperationCancelledError
    with reading.open_verified_source(
        import_entry_snapshot.source_file_path, import_entry_snapshot.source_file_fingerprint
    ) as verified_source_stream:
        return decoding.convert_to_fits(
            verified_source_stream,
            media_probe_facts=import_entry_snapshot.media_probe_result.media_probe_facts,
            max_decoded_bytes=media_runtime_settings.max_decoded_bytes,
        )


def _measure_conversion_slots(
    media_runtime_settings: RuntimeMediaSettings,
    image_import_entries: list[_ImportEntrySnapshot],
) -> int:
    """Calculate bounded conversion concurrency from worker and memory budgets.

    Args:
        media_runtime_settings: Effective media conversion and admission limits.
        image_import_entries: Image entries eligible for parallel conversion.
    """
    largest_image_decoded_bytes = max(
        (image_import_entry.media_probe_result.estimated_decoded_bytes or 0 for image_import_entry in image_import_entries),
        default=0,
    )
    return min(
        len(image_import_entries),
        max(
            1,
            media_runtime_settings.conversion_worker_count // media_runtime_settings.media_worker_count,
        ),
        max(1, media_runtime_settings.import_pixel_budget_bytes // max(1, largest_image_decoded_bytes)),
    )


@contextmanager
def open_conversion_window(
    media_runtime_service: MediaLibraryService,
    import_entry_snapshots: tuple[_ImportEntrySnapshot, ...],
    operation_control_state: MediaOperationControlState,
    *,
    media_runtime_settings: RuntimeMediaSettings | None = None,
) -> Iterator[ConversionRequestCallback]:
    """Prefetch FITS conversions for independent images and sequence appends.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
        operation_control_state: Shared cancellation and stop state for worker execution.
        media_runtime_settings: Effective media conversion and admission limits.
    """
    image_import_entries = [
        import_entry_snapshot
        for import_entry_snapshot in import_entry_snapshots
        if import_entry_snapshot.media_probe_result.import_media_action == "to_fits"
    ]
    media_runtime_settings = media_runtime_settings or media_runtime_service.media_runtime_settings
    conversion_slot_count = _measure_conversion_slots(media_runtime_settings, image_import_entries)
    if conversion_slot_count < 2:
        yield lambda import_entry_snapshot: _convert_import_source(media_runtime_settings, import_entry_snapshot, operation_control_state)
        return
    conversion_worker_executor = ThreadPoolExecutor(max_workers=conversion_slot_count, thread_name_prefix="astrophoto-fits")
    pending_futures_by_conversion_index: dict[int, Future[ConvertedMediaPayload]] = {}
    conversion_index_by_item = {
        image_import_entry.plan_item_index: fits_conversion_index
        for fits_conversion_index, image_import_entry in enumerate(image_import_entries)
    }
    next_prefetch_index = 0

    def acquire_converted_media_payload(import_entry_snapshot: _ImportEntrySnapshot) -> ConvertedMediaPayload:
        """Take the next converted payload and cancel obsolete prefetched work.

        Args:
            import_entry_snapshot: One immutable import entry.
        """
        nonlocal next_prefetch_index
        if operation_control_state.is_stop_requested:
            raise _OperationCancelledError
        # A failed image can leave the unit before take() is called.
        requested_conversion_index = conversion_index_by_item[import_entry_snapshot.plan_item_index]
        for pending_conversion_index in list(pending_futures_by_conversion_index):
            if pending_conversion_index < requested_conversion_index:
                pending_futures_by_conversion_index.pop(pending_conversion_index).cancel()
        next_prefetch_index = max(next_prefetch_index, requested_conversion_index)
        while (
            len(pending_futures_by_conversion_index) < conversion_slot_count
            and next_prefetch_index < len(image_import_entries)
            and not operation_control_state.is_stop_requested
        ):
            submitted_conversion_index = next_prefetch_index
            next_prefetch_index += 1
            pending_futures_by_conversion_index[submitted_conversion_index] = conversion_worker_executor.submit(
                _convert_import_source, media_runtime_settings, image_import_entries[submitted_conversion_index], operation_control_state
            )
        if operation_control_state.is_stop_requested:
            raise _OperationCancelledError
        return pending_futures_by_conversion_index.pop(requested_conversion_index).result()

    try:
        yield acquire_converted_media_payload
    finally:
        conversion_worker_executor.shutdown(wait=True, cancel_futures=True)
        pending_futures_by_conversion_index.clear()


def prepare_import_file(
    media_runtime_service: MediaLibraryService,
    import_entry_snapshot: _ImportEntrySnapshot,
    operation_stage_key: str,
    take_conversion_callback: ConversionRequestCallback,
    operation_control_state: MediaOperationControlState,
    *,
    stage_directory_identity: MediaDirectoryIdentity | None = None,
) -> tuple[StagedMediaFile, decoding.MediaProbeFactsRecord, dict[str, object]]:
    """Convert or copy one verified source into its operation-owned stage file.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_entry_snapshot: One immutable import entry.
        operation_stage_key: Storage key allocated for the staged file.
        take_conversion_callback: Callback returning a prefetched converted payload.
        operation_control_state: Shared cancellation and stop state for worker execution.
        stage_directory_identity: Expected device and inode identity of the stage directory.
    """
    expected_source_identity = import_entry_snapshot.source_file_fingerprint
    if expected_source_identity is None:
        raise ValueError("Missing source identity")
    media_probe_result = import_entry_snapshot.media_probe_result
    conversion_metadata_record: dict[str, object]
    if media_probe_result.import_media_action == "to_npy":
        from ..decoding.matrix import write_image_matrix

        if not media_runtime_service.is_image_demo_enabled or not media_probe_result.estimated_output_bytes:
            raise ValueError("Unexpected matrix import")

        def write_image_matrix_payload(staged_output_stream: BinaryIO) -> None:
            """Write matrix output from a freshly reverified source stream.

            Args:
                staged_output_stream: Exclusive binary stream for staged conversion output.
            """
            nonlocal managed_media_facts
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            with reading.open_verified_source(import_entry_snapshot.source_file_path, expected_source_identity) as verified_source_stream:
                managed_media_facts = write_image_matrix(verified_source_stream, media_probe_result, staged_output_stream)
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError

        staged_media_file = staging.write_staged_file(
            media_runtime_service.managed_media_paths,
            operation_stage_key,
            write_image_matrix_payload,
            stage_budget_bytes=media_probe_result.estimated_output_bytes,
            stage_directory_identity=stage_directory_identity,
        )
        conversion_metadata_record = {"source_format": "fits", "conversion_method": "to_npy"}
    elif media_probe_result.import_media_action == "to_fits":
        conversion_result_record, converted_fits_bytes = take_conversion_callback(import_entry_snapshot)
        if operation_control_state.is_stop_requested:
            raise _OperationCancelledError

        staged_media_file = staging.write_image_payload(
            media_runtime_service.managed_media_paths,
            operation_stage_key,
            converted_fits_bytes,
            stage_directory_identity=stage_directory_identity,
        )
        managed_media_facts = conversion_result_record.media_probe_facts
        conversion_metadata_record = dict(conversion_result_record.conversion_metadata_record)
    elif media_probe_result.import_media_action == "to_ser":

        def validate_conversion_continuation() -> None:
            """Raise cancellation when a video conversion should stop."""
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError

        def write_ser_video(staged_output_stream: BinaryIO) -> None:
            """Decode a reverified video source into SER while enforcing cancellation checks.

            Args:
                staged_output_stream: Exclusive binary stream for staged conversion output.
            """
            nonlocal conversion_result_record
            with reading.open_verified_source(import_entry_snapshot.source_file_path, expected_source_identity) as verified_source_stream:
                conversion_result_record = convert_to_ser(
                    verified_source_stream,
                    staged_output_stream,
                    file_size_bytes=expected_source_identity.media_size_bytes,
                    media_probe_result=media_probe_result,
                    operation_control_callback=validate_conversion_continuation,
                )

        staged_media_file = staging.write_staged_file(
            media_runtime_service.managed_media_paths,
            operation_stage_key,
            write_ser_video,
            stage_budget_bytes=shutil.disk_usage(media_runtime_service.managed_media_paths.library_storage_root).free,
            stage_directory_identity=stage_directory_identity,
        )
        managed_media_facts = conversion_result_record.media_probe_facts
        conversion_metadata_record = dict(conversion_result_record.conversion_metadata_record)
    elif media_probe_result.import_media_action == "copy":
        staged_media_file = staging.stage_source_copy(
            media_runtime_service.managed_media_paths,
            import_entry_snapshot.source_file_path,
            operation_stage_key=operation_stage_key,
            stage_budget_bytes=expected_source_identity.media_size_bytes
            if media_probe_result.can_copy_fits
            else media_runtime_service.media_runtime_settings.max_upload_bytes,
            expected_source_identity=expected_source_identity,
            stage_directory_identity=stage_directory_identity,
        )
        managed_media_facts = media_probe_result.media_probe_facts
        conversion_metadata_record = {
            "source_format": media_probe_result.source_file_format,
            "conversion_method": "copy",
        }
    else:
        raise ValueError("Cannot publish a blocked source")
    try:
        expected_stage_size_bytes = (
            expected_source_identity.media_size_bytes
            if media_probe_result.import_media_action == "copy"
            else managed_media_facts.media_file_size_bytes
        )
        if staged_media_file.staged_file_identity.media_size_bytes != expected_stage_size_bytes:
            raise ValueError("Unexpected staged file size")
        if (
            media_probe_result.import_media_action == "to_ser"
            and reading.read_source_fingerprint(import_entry_snapshot.source_file_path) != expected_source_identity
        ):
            raise ValueError("Source changed during import")
    except Exception:
        staging.remove_staged_file(media_runtime_service.managed_media_paths, staged_media_file)
        raise
    conversion_metadata_record["source_size_bytes"] = expected_source_identity.media_size_bytes
    return staged_media_file, managed_media_facts, conversion_metadata_record
