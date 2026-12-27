"""Bounded in-memory conversion. Only the coordinator touches durable state."""

import shutil
from dataclasses import replace
from typing import BinaryIO

import numpy

from ....core.config.system import RuntimeMediaSettings
from ....storage.media import MediaDirectoryIdentity, StagedMediaFile, reading, staging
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
    runtime_media_settings = media_runtime_settings or media_runtime_service.media_runtime_settings
    decoded_image_bytes = media_probe_result.estimated_decoded_bytes
    if media_probe_result.import_media_action == "to_zarr":
        if not decoded_image_bytes or decoded_image_bytes > runtime_media_settings.max_decoded_bytes:
            raise decoding.MediaDecodeError("decoded_memory_limit")
        source_image_facts = media_probe_result.media_probe_facts
        if decoded_image_bytes > runtime_media_settings.import_pixel_budget_bytes:
            raise decoding.MediaDecodeError("decoded_memory_limit")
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
            with reading.open_verified_source(import_entry_snapshot.source_file_path, expected_source_identity) as verified_source_stream:
                if source_image_facts.media_file_format == "npy":
                    stored_image_pixels = numpy.load(verified_source_stream, allow_pickle=False)
                    if not isinstance(stored_image_pixels, numpy.ndarray) or stored_image_pixels.ndim != 3:
                        raise decoding.MediaDecodeError("image_structure_conflict")
                    decoded_image_pixels = numpy.moveaxis(stored_image_pixels, -1, 0)
                else:
                    decoded_image_pixels = read_media_pixels(verified_source_stream, media_probe_facts=source_image_facts)
            if (
                decoded_image_pixels.dtype.name != source_image_facts.sample_data_type
                or decoded_image_pixels.shape[-2:] != (source_image_facts.image_height_pixels, source_image_facts.image_width_pixels)
                or (decoded_image_pixels.shape[0] if decoded_image_pixels.ndim == 3 else 1) != source_image_facts.image_channel_count
                or decoded_image_pixels.nbytes > decoded_image_bytes
            ):
                raise decoding.MediaDecodeError("image_structure_conflict")
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            runtime_zarr_settings = runtime_media_settings.runtime_zarr_settings
            staged_media_file = staging.write_image_array(
                media_runtime_service.managed_media_paths,
                operation_stage_key,
                decoded_image_pixels,
                stage_directory_identity=stage_directory_identity,
                runtime_zarr_settings=runtime_zarr_settings,
            )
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
            media_runtime_service.managed_media_paths,
            operation_stage_key,
            write_ser_video,
            stage_budget_bytes=shutil.disk_usage(media_runtime_service.managed_media_paths.library_storage_root).free,
            stage_directory_identity=stage_directory_identity,
        )
        managed_media_facts = conversion_result_record.media_probe_facts
        conversion_metadata_record = dict(conversion_result_record.conversion_metadata_record)
    elif media_probe_result.import_media_action == "copy":
        staged_media_file = staging.write_image_array(
            media_runtime_service.managed_media_paths,
            operation_stage_key,
            import_entry_snapshot.source_file_path,
            source_file_identity=expected_source_identity,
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
