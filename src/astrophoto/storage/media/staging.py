"""Stage copies and converter output with exclusive creation and bounded writes."""

from __future__ import annotations

import io
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import numpy

from ...core.config.system import RUNTIME_DEFAULT_ZARR_SETTINGS, RuntimeZarrSettings
from ...core.filesystem.paths import parse_storage_key, resolve_checked_path
from .identity import (
    MEDIA_COPY_CHUNK_BYTES,
    ZARR_IMAGE_FILENAMES,
    MediaDirectoryIdentity,
    MediaFileIdentity,
    assert_directory_identity,
    assert_file_identity,
    build_image_identity,
    delete_owned_file,
    read_media_directory_identity,
    remove_partial_file,
    verify_open_identity,
    verify_source_after_read,
    verify_written_file,
)
from .paths import ManagedMediaPaths, validate_asset_stage_parts


@dataclass(frozen=True, slots=True)
class StagedMediaFile:
    """Describe an unpublished file with its final physical identity."""

    storage_relative_key: str
    staged_file_identity: MediaFileIdentity


def write_image_array(
    managed_media_paths: ManagedMediaPaths,
    operation_stage_key: str,
    source_pixel_array: numpy.ndarray | Path,
    *,
    stage_directory_identity: MediaDirectoryIdentity | None = None,
    runtime_zarr_settings: RuntimeZarrSettings = RUNTIME_DEFAULT_ZARR_SETTINGS,
    source_file_identity: MediaFileIdentity | None = None,
    write_admission_callback: Callable[[int], None] | None = None,
) -> StagedMediaFile:
    """Stage one encoded frame or copy an already compressed library member.

    Args:
        managed_media_paths: Checked paths for the active library.
        operation_stage_key: Private operation destination.
        source_pixel_array: Plane-first samples or a verified library array to duplicate.
        stage_directory_identity: Expected identity of the enclosing asset stage.
        runtime_zarr_settings: Blosc policy for new pixels, ignored when copying an array.
        source_file_identity: Original registered identity when copying a library image.
        write_admission_callback: Authorize actual encoded bytes before touching the destination.
    """
    stage_file_path = _resolve_stage_path(managed_media_paths, operation_stage_key, stage_directory_identity)
    staged_file_identity = write_image_directory(
        stage_file_path,
        source_pixel_array,
        source_file_identity,
        stage_directory_identity,
        runtime_zarr_settings=runtime_zarr_settings,
        write_admission_callback=write_admission_callback,
    )
    return StagedMediaFile(operation_stage_key, staged_file_identity)


def write_image_directory(
    stage_file_path: Path,
    source_pixel_array: numpy.ndarray | Path,
    source_file_identity: MediaFileIdentity | None,
    stage_directory_identity: MediaDirectoryIdentity | None = None,
    runtime_zarr_settings: RuntimeZarrSettings = RUNTIME_DEFAULT_ZARR_SETTINGS,
    write_admission_callback: Callable[[int], None] | None = None,
    *,
    is_archive_frame: bool = False,
) -> MediaFileIdentity:
    """Write a new flat Zarr store under an authorized directory without replacing anything.

    Args:
        stage_file_path: Checked destination in an import or export stage.
        write_admission_callback: Charge known image size against the target disk.
        source_pixel_array: Native samples or a library store whose bytes can be reused.
        source_file_identity: Required registered identity for a library copy.
        stage_directory_identity: Asset stage expected after the encoding step.
        runtime_zarr_settings: Codec policy for new pixels, ignored when copying an array.
        is_archive_frame: Use the archive serializer for this new frame.
    """
    image_buffers_by_name: dict[str, memoryview] = {}
    if isinstance(source_pixel_array, Path):
        if source_file_identity is None or not source_file_identity.image_part_identities:
            raise ValueError("Missing source image identity")
        assert_file_identity(source_pixel_array, source_file_identity)
    else:
        from ..matrices import encode_image_array

        image_buffers_by_name = encode_image_array(source_pixel_array, runtime_zarr_settings, is_archive_frame=is_archive_frame)
    if write_admission_callback:
        write_admission_callback(
            source_file_identity.media_size_bytes
            if isinstance(source_pixel_array, Path) and source_file_identity
            else sum(encoded_part_buffer.nbytes for encoded_part_buffer in image_buffers_by_name.values())
        )
    if stage_directory_identity:
        assert_directory_identity(stage_file_path.parent, stage_directory_identity)
    else:
        resolve_checked_path(stage_file_path.parent)
    stage_file_path.mkdir()
    image_directory_identity = read_media_directory_identity(stage_file_path)
    image_identities_by_name: dict[str, MediaFileIdentity] = {}
    try:
        for image_part_index, image_part_name in enumerate(ZARR_IMAGE_FILENAMES):
            assert_directory_identity(stage_file_path, image_directory_identity)
            destination_part_path = stage_file_path / image_part_name
            if isinstance(source_pixel_array, Path):
                image_part_identity = source_file_identity.image_part_identities[image_part_index]
                image_identities_by_name[image_part_name] = _copy_image_part(
                    source_pixel_array / image_part_name, destination_part_path, image_part_identity
                )
            else:
                image_part_bytes = image_buffers_by_name[image_part_name]
                image_identities_by_name[image_part_name] = _write_stage_stream(
                    destination_part_path,
                    lambda stage_output_stream, payload_view_bytes=image_part_bytes: stage_output_stream.write(payload_view_bytes),
                    len(image_part_bytes),
                )
        if isinstance(source_pixel_array, Path):
            assert_file_identity(source_pixel_array, source_file_identity)
        staged_file_identity = build_image_identity(image_directory_identity, *image_identities_by_name.values())
        assert_file_identity(stage_file_path, staged_file_identity)
        return staged_file_identity
    except BaseException as staging_failure_error:
        try:
            for image_part_name, image_part_identity in image_identities_by_name.items():
                assert_directory_identity(stage_file_path, image_directory_identity)
                delete_owned_file(stage_file_path / image_part_name, image_part_identity)
            assert_directory_identity(stage_file_path, image_directory_identity)
            stage_file_path.rmdir()
        except (OSError, ValueError) as cleanup_failure_error:
            staging_failure_error.add_note(f"Image cleanup failed: {type(cleanup_failure_error).__name__}")
        raise


def write_staged_file(
    managed_media_paths: ManagedMediaPaths,
    operation_stage_key: str,
    stage_write_callback: Callable[[BinaryIO], None],
    *,
    stage_budget_bytes: int,
    stage_directory_identity: MediaDirectoryIdentity | None = None,
    write_admission_callback: Callable[[int], None] | None = None,
) -> StagedMediaFile:
    """Let a trusted converter write directly to an exclusive budgeted stage file.

    Args:
        managed_media_paths: Checked paths for the active library.
        operation_stage_key: Reserved library key for this output.
        stage_write_callback: Converter invoked with the bounded binary stream.
        stage_budget_bytes: Maximum permitted output length in bytes.
        stage_directory_identity: Expected identity of an already created asset stage.
        write_admission_callback: Authorize only stream growth, not header rewrites.
    """
    if stage_budget_bytes <= 0:
        raise ValueError("A positive byte budget is required")
    stage_file_path = _resolve_stage_path(managed_media_paths, operation_stage_key, stage_directory_identity)
    return StagedMediaFile(
        operation_stage_key, _write_stage_stream(stage_file_path, stage_write_callback, stage_budget_bytes, write_admission_callback)
    )


def _resolve_stage_path(
    managed_media_paths: ManagedMediaPaths, operation_stage_key: str, stage_directory_identity: MediaDirectoryIdentity | None
) -> Path:
    """Check the stage ancestry before creating an exclusive entry.

    Args:
        managed_media_paths: Checked paths for the active library.
        operation_stage_key: Reserved location inside the private stage.
        stage_directory_identity: Enclosing directory captured by the publisher.
    """
    if stage_directory_identity is not None:
        storage_key_components = parse_storage_key(operation_stage_key)
        validate_asset_stage_parts(storage_key_components[:-1])
        stage_file_path = managed_media_paths.library_storage_root.joinpath(*storage_key_components)
        # This also checks every ancestor immediately before exclusive creation.
        assert_directory_identity(stage_file_path.parent, stage_directory_identity)
    else:
        stage_file_path, needs_stage_parent = managed_media_paths.resolve_stage_destination(operation_stage_key)
        if needs_stage_parent:
            managed_media_paths.ensure_media_directory(stage_file_path.parent)
    return stage_file_path


def _write_stage_stream(
    stage_file_path: Path,
    stage_write_callback: Callable[[BinaryIO], object],
    stage_budget_bytes: int,
    write_admission_callback: Callable[[int], None] | None = None,
) -> MediaFileIdentity:
    """Flush an exclusive file and remove its partial output on failure.

    Args:
        stage_file_path: Verified stage destination.
        stage_write_callback: Converter or encoded chunk writer.
        stage_budget_bytes: Maximum output length.
        write_admission_callback: Optional admission for streaming writes.
    """
    opened_stage_stat = None
    try:
        with stage_file_path.open("xb", buffering=0) as raw_stage_stream:
            opened_stage_stat = os.fstat(raw_stage_stream.fileno())
            with _StageBudgetWriter(raw_stage_stream, stage_budget_bytes, write_admission_callback) as bounded_stage_stream:
                stage_write_callback(bounded_stage_stream)
                bounded_stage_stream.flush()
                os.fsync(bounded_stage_stream.fileno())
                if os.fstat(bounded_stage_stream.fileno()).st_size != bounded_stage_stream.stage_length_bytes:
                    raise OSError("Stage length differs from bytes written")
    except BaseException as operation_failure_error:
        if opened_stage_stat is not None:
            try:
                remove_partial_file(stage_file_path, opened_stage_stat)
            except (OSError, ValueError) as partial_cleanup_error:
                operation_failure_error.add_note(f"Stage cleanup failed: {type(partial_cleanup_error).__name__}")
        raise
    staged_file_identity = verify_written_file(stage_file_path, opened_stage_stat, bounded_stage_stream.stage_length_bytes)
    return staged_file_identity


def copy_registered_file(
    source_file_path: Path,
    destination_file_path: Path,
    registered_file_identity: MediaFileIdentity,
    destination_parent_identity: MediaDirectoryIdentity,
    write_admission_callback: Callable[[int], None],
) -> MediaFileIdentity:
    """Copy a single registered SER or Zarr member into a new owned directory.

    Args:
        source_file_path: Verified library or backup file.
        destination_file_path: Absent target inside this operation.
        registered_file_identity: Durable source identity, including Zarr parts.
        destination_parent_identity: Previously claimed output directory.
        write_admission_callback: Shared volume approval using the exact length.
    """
    resolve_checked_path(source_file_path)
    resolve_checked_path(destination_file_path)
    if registered_file_identity.image_part_identities:
        return write_image_directory(
            destination_file_path,
            source_file_path,
            registered_file_identity,
            destination_parent_identity,
            write_admission_callback=write_admission_callback,
        )
    assert_file_identity(source_file_path, registered_file_identity)
    write_admission_callback(registered_file_identity.media_size_bytes)
    assert_directory_identity(destination_file_path.parent, destination_parent_identity)
    return _copy_image_part(source_file_path, destination_file_path, registered_file_identity)


def _copy_image_part(source_part_path: Path, destination_part_path: Path, image_part_identity: MediaFileIdentity) -> MediaFileIdentity:
    """Stream a registered array member without decompressing or buffering the whole image.

    Args:
        source_part_path: Checked metadata or compressed chunk path.
        destination_part_path: New member of the private destination array.
        image_part_identity: Registered size, time and physical file coordinates.
    """

    def copy_image_part(stage_output_stream: BinaryIO) -> None:
        """Verify the source handle before reading and before the output is accepted.

        Args:
            stage_output_stream: Size-bounded output for the new array member.
        """
        with source_part_path.open("rb") as source_input_stream:
            verify_open_identity(image_part_identity, os.fstat(source_input_stream.fileno()))
            while source_chunk_bytes := source_input_stream.read(MEDIA_COPY_CHUNK_BYTES):
                stage_output_stream.write(source_chunk_bytes)
            verify_open_identity(image_part_identity, os.fstat(source_input_stream.fileno()))
            verify_source_after_read(source_part_path, image_part_identity)
            if stage_output_stream.tell() != image_part_identity.media_size_bytes:
                raise OSError("Incomplete image copy")

    return _write_stage_stream(destination_part_path, copy_image_part, image_part_identity.media_size_bytes)


def remove_staged_file(managed_media_paths: ManagedMediaPaths, staged_media_file: StagedMediaFile) -> None:
    """Remove only this operation's stage file, and only while its identity matches.

    Args:
        managed_media_paths: Checked paths for the active library.
        staged_media_file: Receipt for the file being discarded.
    """
    media_file_path, is_operation_file = managed_media_paths.resolve_stage_destination(staged_media_file.storage_relative_key)
    delete_owned_file(media_file_path, staged_media_file.staged_file_identity)
    if is_operation_file:
        managed_media_paths.remove_empty_parent_directories(media_file_path.parent, is_operation_stage=True)


class _StageBudgetWriter(io.BufferedWriter):
    """File-like wrapper enforcing the output size limit as bytes are written."""

    def __init__(
        self, media_file_stream: io.FileIO, stage_budget_bytes: int, write_admission_callback: Callable[[int], None] | None = None
    ) -> None:
        """Bind the writer to the exclusive stage file and its byte limit.

        Args:
            media_file_stream: Exclusive destination for the encoded bytes.
            stage_budget_bytes: Maximum permitted output length in bytes.
            write_admission_callback: Approve each newly allocated range.
        """
        super().__init__(media_file_stream)
        self._stage_budget_bytes = stage_budget_bytes
        self._write_admission_callback = write_admission_callback
        self.stage_length_bytes = 0

    def write(self, output_chunk_bytes: bytes | bytearray | memoryview) -> int:
        """Reject short writes and any write exceeding the stage byte budget.

        Args:
            output_chunk_bytes: Bytes to write at the current offset.
        """
        chunk_size_bytes = output_chunk_bytes.nbytes if isinstance(output_chunk_bytes, memoryview) else len(output_chunk_bytes)
        projected_end_bytes = self.tell() + chunk_size_bytes
        if projected_end_bytes > self._stage_budget_bytes:
            raise ValueError("Stage exceeds byte budget")
        if self._write_admission_callback and projected_end_bytes > self.stage_length_bytes:
            self._write_admission_callback(projected_end_bytes - self.stage_length_bytes)
        written_byte_count = super().write(output_chunk_bytes)
        if written_byte_count != chunk_size_bytes:
            raise OSError("Incomplete stage write")
        self.stage_length_bytes = max(self.stage_length_bytes, projected_end_bytes)
        return written_byte_count

    def seek(self, seek_offset_bytes: int, seek_reference_point: int = os.SEEK_SET) -> int:
        """Permit header rewrites without seeking outside the byte budget.

        Args:
            seek_offset_bytes: Signed displacement in bytes.
            seek_reference_point: Reference point for the displacement.
        """
        if seek_reference_point not in (os.SEEK_SET, os.SEEK_CUR, os.SEEK_END):
            raise ValueError("Invalid stage seek origin")
        current_offset_bytes = self.tell()
        seek_target_bytes = (
            seek_offset_bytes
            if seek_reference_point == os.SEEK_SET
            else current_offset_bytes + seek_offset_bytes
            if seek_reference_point == os.SEEK_CUR
            else super().seek(0, os.SEEK_END) + seek_offset_bytes
        )
        if seek_target_bytes < 0 or seek_target_bytes > self._stage_budget_bytes:
            raise ValueError("Stage exceeds byte budget")
        return super().seek(seek_offset_bytes, seek_reference_point)
