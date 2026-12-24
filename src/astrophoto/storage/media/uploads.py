"""Receive bounded browser uploads and remove expired upload files."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from .identity import (
    MediaFileIdentity,
    delete_owned_file,
    read_regular_file_stat,
    remove_partial_file,
    verify_open_identity,
    verify_written_file,
)
from .paths import ManagedMediaPaths, validate_media_directory


@dataclass(frozen=True, slots=True)
class UploadedMediaFile:
    """Record one completed browser upload in the managed staging directory."""

    browser_upload_id: str
    staging_relative_key: str
    uploaded_size_bytes: int
    uploaded_file_fingerprint: dict[str, int]


def _resolve_upload_path(managed_media_files: ManagedMediaPaths, browser_upload_id: str) -> Path:
    """Resolve one canonical browser upload UUID to its staging file path.

    Args:
        managed_media_files: Managed media paths for the verified storage root.
        browser_upload_id: UUID text identifying the browser upload.

    Returns:
        Canonical path under the upload staging directory.
    """
    if not isinstance(browser_upload_id, str):
        raise ValueError("Upload ID must be a UUID")
    canonical_upload_id = str(uuid.UUID(browser_upload_id))
    if canonical_upload_id != browser_upload_id.lower():
        raise ValueError("Upload ID must be a UUID")
    return managed_media_files.resolve_library_path("runtime", "staging", "uploads", canonical_upload_id + ".upload")


def resolve_upload_path(managed_media_files: ManagedMediaPaths, browser_upload_id: str) -> Path:
    """Create the upload staging parent and return one canonical upload path.

    Args:
        managed_media_files: Managed media paths for the verified storage root.
        browser_upload_id: UUID text identifying the browser upload.

    Returns:
        Canonical upload path whose parent directory exists.
    """
    upload_file_path = _resolve_upload_path(managed_media_files, browser_upload_id)
    managed_media_files.ensure_media_directory(upload_file_path.parent)
    return upload_file_path


def create_upload_writer(
    managed_media_files: ManagedMediaPaths,
    browser_upload_id: str,
    *,
    maximum_upload_bytes: int,
) -> BoundedUploadWriter:
    """Open an exclusive bounded stream writer for one browser upload UUID.

    Args:
        managed_media_files: Managed media paths for the verified storage root.
        browser_upload_id: UUID text identifying the browser upload.
        maximum_upload_bytes: Positive maximum byte count accepted for the upload.

    Returns:
        Exclusive bounded writer for the newly created upload file.
    """
    if maximum_upload_bytes <= 0:
        raise ValueError("A positive byte budget is required")
    upload_file_path = resolve_upload_path(managed_media_files, browser_upload_id)
    upload_file_stream = upload_file_path.open("xb")
    opened_file_stat = os.fstat(upload_file_stream.fileno())
    return BoundedUploadWriter(
        managed_media_files,
        browser_upload_id.lower(),
        upload_file_path,
        upload_file_stream,
        opened_file_stat,
        maximum_upload_bytes,
    )


def release_uploaded_file(
    managed_media_files: ManagedMediaPaths,
    browser_upload_id: str,
    expected_file_identity: MediaFileIdentity,
) -> None:
    """Remove one owned browser upload file when its recorded identity still matches.

    Args:
        managed_media_files: Managed media paths for the verified storage root.
        browser_upload_id: UUID text identifying the browser upload.
        expected_file_identity: File identity required before unlinking the upload.
    """
    upload_file_path = _resolve_upload_path(managed_media_files, browser_upload_id)
    delete_owned_file(upload_file_path, expected_file_identity, is_absence_allowed=True)


def remove_expired_uploads(
    managed_media_files: ManagedMediaPaths,
    *,
    expiration_cutoff_time: datetime,
) -> tuple[int, int]:
    """Remove canonical, direct, regular upload files older than an aware cutoff.

    Args:
        managed_media_files: Managed media paths for the verified storage root.
        expiration_cutoff_time: Timezone-aware instant separating expired uploads.

    Returns:
        Removed upload count and removed byte count.
    """
    if expiration_cutoff_time.tzinfo is None:
        raise ValueError("Upload cleanup cutoff must be timezone-aware")
    upload_staging_directory = managed_media_files.resolve_library_path("runtime", "staging", "uploads")
    if not upload_staging_directory.exists():
        return 0, 0
    validate_media_directory(upload_staging_directory)
    upload_cutoff_ns = int(expiration_cutoff_time.astimezone(UTC).timestamp() * 1_000_000_000)
    removed_upload_count = 0
    removed_upload_bytes = 0
    for upload_file_path in upload_staging_directory.iterdir():
        if upload_file_path.suffix != ".upload":
            continue
        try:
            browser_upload_id = str(uuid.UUID(upload_file_path.stem))
            if browser_upload_id != upload_file_path.stem:
                continue
            initial_file_stat = read_regular_file_stat(upload_file_path, is_single_link_required=True)
            if initial_file_stat.st_mtime_ns >= upload_cutoff_ns:
                continue
            current_file_stat = read_regular_file_stat(upload_file_path, is_single_link_required=True)
            verify_open_identity(initial_file_stat, current_file_stat)
            upload_file_path.unlink()
        except (ValueError, OSError):
            # Leave changed or busy uploads in place without blocking startup recovery.
            continue
        removed_upload_count += 1
        removed_upload_bytes += initial_file_stat.st_size
    return removed_upload_count, removed_upload_bytes


class BoundedUploadWriter:
    """Exclusive bounded stream writer for one browser upload UUID."""

    def __init__(
        self,
        managed_media_files: ManagedMediaPaths,
        browser_upload_id: str,
        upload_file_path: Path,
        upload_file_stream: BinaryIO,
        opened_file_stat: os.stat_result,
        maximum_upload_bytes: int,
    ) -> None:
        """Initialize the exclusive bounded stream state for one upload file.

        Args:
            managed_media_files: Managed media paths for the verified storage root.
            browser_upload_id: Canonical UUID text identifying the upload.
            upload_file_path: Exclusive staging file path owned by this writer.
            upload_file_stream: Open binary stream writing the upload file.
            opened_file_stat: Initial file metadata captured from the open stream.
            maximum_upload_bytes: Positive maximum byte count accepted for the upload.
        """
        self._managed_media_files = managed_media_files
        self.browser_upload_id = browser_upload_id
        self._upload_file_path = upload_file_path
        self._upload_file_stream = upload_file_stream
        self._opened_file_stat = opened_file_stat
        self._maximum_upload_bytes = maximum_upload_bytes
        self._written_upload_bytes = 0
        self._is_upload_write_finished = False

    def write_upload_chunk(self, upload_chunk_bytes: bytes) -> None:
        """Append one byte chunk while enforcing the configured upload budget.

        Args:
            upload_chunk_bytes: Complete bytes object to append to the open upload.
        """
        if self._is_upload_write_finished or self._upload_file_stream.closed:
            raise ValueError("Upload is already finished")
        if not isinstance(upload_chunk_bytes, bytes):
            raise TypeError("Upload chunks must be bytes")
        if self._written_upload_bytes + len(upload_chunk_bytes) > self._maximum_upload_bytes:
            raise ValueError("Upload exceeds byte budget")
        if self._upload_file_stream.write(upload_chunk_bytes) != len(upload_chunk_bytes):
            raise OSError("Incomplete upload write")
        self._written_upload_bytes += len(upload_chunk_bytes)

    def finish_upload_file(self, *, is_durable_write: bool = True) -> UploadedMediaFile:
        """Close the upload after optional durability and verify its final identity.

        Args:
            is_durable_write: Whether to flush the completed bytes before closing.

        Returns:
            Record identifying the finalized upload file and its fingerprint.
        """
        if self._is_upload_write_finished or self._upload_file_stream.closed:
            raise ValueError("Upload is already finished")
        if self._written_upload_bytes == 0:
            self.cancel_upload_write()
            raise ValueError("Upload is empty")
        try:
            self._upload_file_stream.flush()
            if is_durable_write:
                os.fsync(self._upload_file_stream.fileno())
            self._upload_file_stream.close()
        except BaseException as upload_finish_error:
            try:
                self.cancel_upload_write()
            except (OSError, ValueError) as upload_cleanup_error:
                upload_finish_error.add_note(f"Upload cleanup failed: {type(upload_cleanup_error).__name__}")
            raise
        self._is_upload_write_finished = True
        upload_file_identity = verify_written_file(
            self._upload_file_path,
            self._opened_file_stat,
            self._written_upload_bytes,
        )
        return UploadedMediaFile(
            self.browser_upload_id,
            self._managed_media_files.build_storage_relative_key(self._upload_file_path),
            upload_file_identity.media_size_bytes,
            upload_file_identity.encode_file_identity(),
        )

    def cancel_upload_write(self) -> None:
        """Close the stream and remove an unfinished identity-verified partial file."""
        if self._is_upload_write_finished:
            return
        try:
            self._upload_file_stream.close()
        finally:
            remove_partial_file(self._upload_file_path, self._opened_file_stat)
            self._is_upload_write_finished = True
