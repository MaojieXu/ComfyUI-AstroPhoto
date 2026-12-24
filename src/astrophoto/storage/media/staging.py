"""Stage copies and converter output with exclusive creation and bounded writes."""

from __future__ import annotations

import io
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from ...core.filesystem.paths import resolve_checked_path
from .identity import (
    MEDIA_COPY_CHUNK_BYTES,
    MediaDirectoryIdentity,
    MediaFileIdentity,
    assert_directory_identity,
    build_file_identity,
    delete_owned_file,
    read_regular_file_stat,
    remove_partial_file,
    verify_open_identity,
    verify_source_after_read,
    verify_written_file,
)
from .paths import ManagedMediaPaths, parse_storage_key, validate_asset_stage_parts


@dataclass(frozen=True, slots=True)
class StagedMediaFile:
    """Describe an unpublished file with its final physical identity."""

    storage_relative_key: str
    media_size_bytes: int
    staged_file_fingerprint: dict[str, int]


def write_image_payload(
    managed_media_paths: ManagedMediaPaths,
    storage_relative_key: str,
    image_payload_bytes: bytes,
    *,
    stage_directory_identity: MediaDirectoryIdentity | None = None,
) -> StagedMediaFile:
    """Write the immutable converter output directly into the private stage.

    Args:
        managed_media_paths: Checked paths for the active library.
        storage_relative_key: Slash-separated path relative to the library.
        image_payload_bytes: Immutable converter output.
        stage_directory_identity: Expected identity of an already created asset stage.
    """

    def write_image_bytes(media_file_stream: BinaryIO) -> None:
        """Send the immutable image payload through the bounded writer.

        Args:
            media_file_stream: Exclusive destination for the encoded bytes.
        """
        media_file_stream.write(image_payload_bytes)

    return write_staged_file(
        managed_media_paths,
        storage_relative_key,
        write_image_bytes,
        stage_budget_bytes=len(image_payload_bytes),
        stage_directory_identity=stage_directory_identity,
    )


def write_staged_file(
    managed_media_paths: ManagedMediaPaths,
    operation_stage_key: str,
    stage_write_callback: Callable[[BinaryIO], None],
    *,
    stage_budget_bytes: int,
    stage_directory_identity: MediaDirectoryIdentity | None = None,
) -> StagedMediaFile:
    """Let a trusted converter write directly to an exclusive budgeted stage file.

    Args:
        managed_media_paths: Checked paths for the active library.
        operation_stage_key: Reserved library key for this output.
        stage_write_callback: Converter invoked with the bounded binary stream.
        stage_budget_bytes: Maximum permitted output length in bytes.
        stage_directory_identity: Expected identity of an already created asset stage.
    """
    if stage_budget_bytes <= 0:
        raise ValueError("A positive byte budget is required")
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
    opened_file_stat = None
    try:
        with stage_file_path.open("xb", buffering=0) as media_file_stream:
            opened_file_stat = os.fstat(media_file_stream.fileno())
            with _StageBudgetWriter(media_file_stream, stage_budget_bytes) as bounded_stage_stream:
                stage_write_callback(bounded_stage_stream)
                bounded_stage_stream.flush()
                os.fsync(bounded_stage_stream.fileno())
                if os.fstat(bounded_stage_stream.fileno()).st_size != bounded_stage_stream.stage_length_bytes:
                    raise OSError("Stage length differs from bytes written")
    except BaseException as operation_failure_error:
        if opened_file_stat is not None:
            try:
                remove_partial_file(stage_file_path, opened_file_stat)
            except (OSError, ValueError) as partial_cleanup_error:
                operation_failure_error.add_note(f"Stage cleanup failed: {type(partial_cleanup_error).__name__}")
        raise
    media_file_identity = verify_written_file(stage_file_path, opened_file_stat, bounded_stage_stream.stage_length_bytes)
    return StagedMediaFile(operation_stage_key, media_file_identity.media_size_bytes, media_file_identity.encode_file_identity())


def stage_source_copy(
    managed_media_paths: ManagedMediaPaths,
    source_stream_or_path: Path | BinaryIO,
    *,
    operation_stage_key: str,
    stage_budget_bytes: int,
    expected_source_identity: MediaFileIdentity | None = None,
    stage_directory_identity: MediaDirectoryIdentity | None = None,
) -> StagedMediaFile:
    """Copy a caller-authorized source into an exclusive root-internal stage file.

    Args:
        managed_media_paths: Checked paths for the active library.
        source_stream_or_path: Authorized input to read or move.
        operation_stage_key: Reserved library key for this output.
        stage_budget_bytes: Maximum permitted output length in bytes.
        expected_source_identity: Source identity captured at preview time, if available.
        stage_directory_identity: Expected identity of an already created asset stage.
    """
    media_file_path = resolve_checked_path(source_stream_or_path) if isinstance(source_stream_or_path, Path) else None
    initial_file_stat = read_regular_file_stat(media_file_path) if media_file_path is not None else None
    if expected_source_identity is not None and (
        initial_file_stat is None or build_file_identity(initial_file_stat) != expected_source_identity
    ):
        raise ValueError("Source changed after preview")

    def copy_source_payload(stage_output_stream: BinaryIO) -> None:
        """Copy the authorized source and check its identity after reading.

        Args:
            stage_output_stream: Writable handle for the staged copy.
        """
        with media_file_path.open("rb") if media_file_path is not None else source_stream_or_path as media_file_stream:
            if initial_file_stat is not None:
                verify_open_identity(initial_file_stat, os.fstat(media_file_stream.fileno()))
            while source_chunk_bytes := media_file_stream.read(MEDIA_COPY_CHUNK_BYTES):
                stage_output_stream.write(source_chunk_bytes)
            if media_file_path is not None and initial_file_stat is not None:
                verify_open_identity(initial_file_stat, os.fstat(media_file_stream.fileno()))
                verify_source_after_read(media_file_path, build_file_identity(initial_file_stat))
                if stage_output_stream.tell() != initial_file_stat.st_size:
                    raise OSError("Incomplete source copy")

    return write_staged_file(
        managed_media_paths,
        operation_stage_key,
        copy_source_payload,
        stage_budget_bytes=stage_budget_bytes,
        stage_directory_identity=stage_directory_identity,
    )


def remove_staged_file(managed_media_paths: ManagedMediaPaths, staged_media_file: StagedMediaFile) -> None:
    """Remove only this operation's stage file, and only while its identity matches.

    Args:
        managed_media_paths: Checked paths for the active library.
        staged_media_file: Receipt for the file being discarded.
    """
    media_file_path, is_operation_file = managed_media_paths.resolve_stage_destination(staged_media_file.storage_relative_key)
    delete_owned_file(media_file_path, MediaFileIdentity.decode_file_identity(staged_media_file.staged_file_fingerprint))
    if is_operation_file:
        managed_media_paths.remove_empty_parent_directories(media_file_path.parent, is_operation_stage=True)


class _StageBudgetWriter(io.BufferedWriter):
    """File-like wrapper enforcing the output size limit as bytes are written."""

    def __init__(self, media_file_stream: io.FileIO, stage_budget_bytes: int) -> None:
        """Bind the writer to the exclusive stage file and its byte limit.

        Args:
            media_file_stream: Exclusive destination for the encoded bytes.
            stage_budget_bytes: Maximum permitted output length in bytes.
        """
        super().__init__(media_file_stream)
        self._stage_budget_bytes = stage_budget_bytes
        self.stage_length_bytes = 0

    def write(self, output_chunk_bytes: bytes | memoryview) -> int:
        """Reject short writes and any write exceeding the stage byte budget.

        Args:
            output_chunk_bytes: Bytes to write at the current offset.
        """
        chunk_size_bytes = output_chunk_bytes.nbytes if isinstance(output_chunk_bytes, memoryview) else len(output_chunk_bytes)
        projected_end_bytes = self.tell() + chunk_size_bytes
        if projected_end_bytes > self._stage_budget_bytes:
            raise ValueError("Stage exceeds byte budget")
        written_chunk_bytes = super().write(output_chunk_bytes)
        if written_chunk_bytes != chunk_size_bytes:
            raise OSError("Incomplete stage write")
        self.stage_length_bytes = max(self.stage_length_bytes, projected_end_bytes)
        return written_chunk_bytes

    def seek(self, seek_offset_bytes: int, seek_reference_point: int = 0) -> int:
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
