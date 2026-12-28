"""Bounded in-memory conversion. Only the coordinator touches durable state."""

import sys
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import replace
from typing import BinaryIO

import numpy

from ....core.config.system import RuntimeMediaSettings
from ....core.resource_lifecycle import open_resource_allocation
from ....storage.media import ManagedMediaPaths, MediaDirectoryIdentity, StagedMediaFile, reading, staging
from ....storage.nodes.matrices import open_node_image_stream
from .. import decoding
from ..decoding.fits import read_media_pixels
from ..decoding.video import convert_to_ser
from ..operations import _OperationCancelledError
from ..runner import MediaOperationControlState
from ..runtime import MediaLibraryService
from .models import _ImportEntrySnapshot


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


def prepare_import_file(
    media_runtime_service: MediaLibraryService,
    import_entry_snapshot: _ImportEntrySnapshot,
    operation_stage_key: str,
    operation_control_state: MediaOperationControlState,
    *,
    stage_directory_identity: MediaDirectoryIdentity | None = None,
    media_runtime_settings: RuntimeMediaSettings | None = None,
) -> tuple[StagedMediaFile, decoding.MediaProbeFactsRecord, dict[str, object]]:
    """Convert or copy one verified source into its operation-owned stage file.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_entry_snapshot: One immutable import entry.
        operation_stage_key: Storage key allocated for the staged file.
        operation_control_state: Shared cancellation and stop state for worker execution.
        media_runtime_settings: Limits reserved for the accepted import.
        stage_directory_identity: Expected device and inode identity of the stage directory.
    """
    retained_frame_record = import_entry_snapshot.prepared_import_frame
    if retained_frame_record:
        if retained_frame_record.staged_media_file.storage_relative_key != operation_stage_key:
            raise ValueError("Retained stage key changed")
        return (
            retained_frame_record.staged_media_file,
            retained_frame_record.managed_media_facts,
            retained_frame_record.conversion_metadata_record,
        )
    runtime_media_settings = media_runtime_settings or media_runtime_service.media_runtime_settings
    if operation_control_state.storage_worker_pool is not None and media_runtime_service.storage_management_service is not None:
        from ...storage.execution import request_import_stage

        return request_import_stage(
            media_runtime_service,
            import_entry_snapshot,
            operation_stage_key,
            operation_control_state,
            stage_directory_identity,
            runtime_media_settings,
        )
    return write_import_stage(
        media_runtime_service.managed_media_paths,
        import_entry_snapshot,
        operation_stage_key,
        operation_control_state,
        stage_directory_identity,
        runtime_media_settings,
    )


def write_import_stage(
    managed_media_paths: ManagedMediaPaths,
    import_entry_snapshot: _ImportEntrySnapshot,
    operation_stage_key: str,
    operation_control_state: MediaOperationControlState,
    stage_directory_identity: MediaDirectoryIdentity | None,
    runtime_media_settings: RuntimeMediaSettings,
    *,
    write_admission_callback: Callable[[int], None] | None = None,
    memory_admission_callback: Callable[[int], None] | None = None,
) -> tuple[StagedMediaFile, decoding.MediaProbeFactsRecord, dict[str, object]]:
    """Decode and stage an authorized member without a database or a library credential.

    Args:
        managed_media_paths: Private staging root on the confirmed volume.
        import_entry_snapshot: Checked source identity and format.
        operation_stage_key: Operation-owned destination.
        operation_control_state: Cancellation state and local image limit.
        stage_directory_identity: Directory recorded before processing a sequence.
        runtime_media_settings: Per-operation decoding and encoding settings.
        write_admission_callback: Request exact output bytes before writing.
        memory_admission_callback: Request the decoded image budget before allocation.
    """
    expected_source_identity = import_entry_snapshot.source_file_fingerprint
    if expected_source_identity is None:
        raise ValueError("Missing source identity")
    media_probe_result = import_entry_snapshot.media_probe_result
    conversion_metadata_record: dict[str, object]
    if media_probe_result.import_media_action == "checking":
        media_probe_result = decoding.probe_media_input(
            import_entry_snapshot.source_file_path,
            "video" if media_probe_result.internal_file_format == "ser" else "image",
            original_file_name=import_entry_snapshot.source_file_name,
        )
        if not media_probe_result.is_media_supported or not media_probe_result.media_probe_facts:
            raise decoding.MediaDecodeError(next(iter(media_probe_result.probe_blocker_codes), "unsupported_format"))
    if not media_probe_result.media_probe_facts:
        raise decoding.MediaDecodeError("unsupported_format")
    decoded_image_bytes = media_probe_result.estimated_decoded_bytes
    if media_probe_result.import_media_action == "to_zarr":
        if not decoded_image_bytes or decoded_image_bytes > runtime_media_settings.max_decoded_bytes:
            raise decoding.MediaDecodeError("decoded_memory_limit")
        source_image_facts = media_probe_result.media_probe_facts
        if decoded_image_bytes > runtime_media_settings.import_pixel_budget_bytes:
            raise decoding.MediaDecodeError("decoded_memory_limit")
        if memory_admission_callback:
            memory_admission_callback(decoded_image_bytes)
        with operation_control_state.image_budget_condition:
            operation_control_state.image_budget_condition.wait_for(
                lambda: (
                    operation_control_state.is_stop_requested
                    or operation_control_state.reserved_pixel_bytes + decoded_image_bytes
                    <= runtime_media_settings.import_pixel_budget_bytes
                )
            )
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            operation_control_state.reserved_pixel_bytes += decoded_image_bytes
        try:
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            runtime_zarr_settings = runtime_media_settings.runtime_zarr_settings
            with ExitStack() as import_pixel_resources:
                verified_image_source = reading.open_verified_source(import_entry_snapshot.source_file_path, expected_source_identity)
                if source_image_facts.media_file_format == "npy":
                    verified_source_stream = import_pixel_resources.enter_context(verified_image_source)
                    try:
                        mapped_image_pixels = import_pixel_resources.enter_context(open_node_image_stream(verified_source_stream))
                    except ValueError as invalid_matrix_error:
                        raise decoding.MediaDecodeError("image_structure_conflict") from invalid_matrix_error
                    decoded_image_pixels = numpy.moveaxis(mapped_image_pixels, -1, 0)
                else:
                    with verified_image_source as verified_source_stream:
                        decoded_image_pixels = read_media_pixels(verified_source_stream, media_probe_facts=source_image_facts)
                    import_pixel_resources.enter_context(open_resource_allocation("memory", decoded_image_pixels.nbytes))
                if (
                    decoded_image_pixels.dtype.name != source_image_facts.sample_data_type
                    or decoded_image_pixels.shape[-2:] != (source_image_facts.image_height_pixels, source_image_facts.image_width_pixels)
                    or (decoded_image_pixels.shape[0] if decoded_image_pixels.ndim == 3 else 1) != source_image_facts.image_channel_count
                    or decoded_image_pixels.nbytes > decoded_image_bytes
                ):
                    raise decoding.MediaDecodeError("image_structure_conflict")
                if operation_control_state.is_stop_requested:
                    raise _OperationCancelledError
                staged_media_file = staging.write_image_array(
                    managed_media_paths,
                    operation_stage_key,
                    decoded_image_pixels,
                    write_admission_callback=write_admission_callback,
                    stage_directory_identity=stage_directory_identity,
                    runtime_zarr_settings=runtime_zarr_settings,
                )
                del decoded_image_pixels
            managed_media_facts = replace(
                source_image_facts,
                media_file_format="zarr",
                media_format_properties={
                    **source_image_facts.media_format_properties,
                    "array_shape": [
                        source_image_facts.image_height_pixels,
                        source_image_facts.image_width_pixels,
                        source_image_facts.image_channel_count,
                    ],
                },
                media_file_size_bytes=staged_media_file.staged_file_identity.media_size_bytes,
            )
            return (
                staged_media_file,
                managed_media_facts,
                {
                    "source_format": source_image_facts.media_file_format,
                    "source_size_bytes": expected_source_identity.media_size_bytes,
                    "conversion_method": f"blosc_{runtime_zarr_settings.compression_shuffle_mode}_{runtime_zarr_settings.compression_codec_name}",
                    "level": runtime_zarr_settings.compression_level_value,
                },
            )
        finally:
            with operation_control_state.image_budget_condition:
                operation_control_state.reserved_pixel_bytes -= decoded_image_bytes
                operation_control_state.image_budget_condition.notify_all()
    if media_probe_result.import_media_action == "to_ser":
        if not decoded_image_bytes or decoded_image_bytes > runtime_media_settings.max_decoded_bytes:
            raise decoding.MediaDecodeError("decoded_memory_limit")

        conversion_result_record: decoding.MediaConversionResult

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
            managed_media_paths,
            operation_stage_key,
            write_ser_video,
            stage_budget_bytes=sys.maxsize,
            write_admission_callback=write_admission_callback,
            stage_directory_identity=stage_directory_identity,
        )
        managed_media_facts = conversion_result_record.media_probe_facts
        conversion_metadata_record = dict(conversion_result_record.conversion_metadata_record)
    elif media_probe_result.import_media_action == "copy":
        from ....storage.matrices import inspect_image_array

        original_image_array = inspect_image_array(import_entry_snapshot.source_file_path, expected_source_identity)
        is_frame_archived = original_image_array.serializer.to_dict()["name"] == "imagecodecs_pcodec"
        staged_media_file = staging.write_image_array(
            managed_media_paths,
            operation_stage_key,
            import_entry_snapshot.source_file_path,
            write_admission_callback=write_admission_callback,
            source_file_identity=expected_source_identity,
            stage_directory_identity=stage_directory_identity,
        )
        managed_media_facts = media_probe_result.media_probe_facts
        conversion_metadata_record = {
            "source_format": media_probe_result.source_file_format,
            "conversion_method": "copy",
            "archived": is_frame_archived,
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
        staging.remove_staged_file(managed_media_paths, staged_media_file)
        raise
    conversion_metadata_record["source_size_bytes"] = expected_source_identity.media_size_bytes
    return staged_media_file, managed_media_facts, conversion_metadata_record
