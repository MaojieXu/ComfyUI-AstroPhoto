"""Capture and compare file identities and directory manifests."""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ...core.filesystem import local_filesystem_driver
from ...core.filesystem.operations import rename_without_replacement, retry_file_operation
from ...core.filesystem.paths import validate_storage_filename
from .paths import validate_media_directory

MEDIA_COPY_CHUNK_BYTES = 1024 * 1024
ZARR_METADATA_FILENAME = "zarr.json"
ZARR_CHUNK_FILENAME = "c.0.0.0"
ZARR_IMAGE_FILENAMES = (ZARR_METADATA_FILENAME, ZARR_CHUNK_FILENAME)
_FILE_IDENTITY_FIELDS = {"size_bytes", "modified_ns", "device", "inode"}
_STAGED_FILE_MISMATCH = "Staged file identity changed"


@dataclass(frozen=True, slots=True)
class MediaFileIdentity:
    """Record size, modification time and physical file coordinates without hashing contents."""

    media_size_bytes: int
    media_modified_ns: int
    storage_device_id: int
    storage_file_number: int
    image_part_identities: tuple[MediaFileIdentity, MediaFileIdentity] | None = None

    @classmethod
    def decode_file_identity(cls, stored_identity_fields: Mapping[str, int]) -> MediaFileIdentity:
        """Decode the exact field set shared by file receipts and database records.

        Args:
            stored_identity_fields: Recorded size, timestamp and filesystem coordinates.
        """
        if "chunk_inode" in stored_identity_fields:
            image_part_identities = tuple(
                cls.decode_file_identity(
                    {
                        identity_field_name: stored_identity_fields[f"{image_part_name}_{identity_field_name}"]
                        for identity_field_name in _FILE_IDENTITY_FIELDS
                    }
                )
                for image_part_name in ("metadata", "chunk")
            )
            stored_image_identity = build_image_identity(
                MediaDirectoryIdentity(stored_identity_fields["device"], stored_identity_fields["inode"]),
                *image_part_identities,
            )
            if stored_image_identity.encode_file_identity() != stored_identity_fields:
                raise TypeError("Invalid image identity fields")
            return stored_image_identity
        if stored_identity_fields.keys() != _FILE_IDENTITY_FIELDS:
            raise TypeError("Invalid media identity fields")
        return cls(
            stored_identity_fields["size_bytes"],
            stored_identity_fields["modified_ns"],
            stored_identity_fields["device"],
            stored_identity_fields["inode"],
        )

    def encode_file_identity(self) -> dict[str, int]:
        """Preserve the identity keys shared by database records and operation receipts."""
        stored_identity_fields = {
            "size_bytes": self.media_size_bytes,
            "modified_ns": self.media_modified_ns,
            "device": self.storage_device_id,
            "inode": self.storage_file_number,
        }
        if self.image_part_identities:
            for image_part_name, image_part_identity in zip(("metadata", "chunk"), self.image_part_identities, strict=True):
                stored_identity_fields.update(
                    {
                        f"{image_part_name}_{identity_field_name}": identity_field_value
                        for identity_field_name, identity_field_value in image_part_identity.encode_file_identity().items()
                    }
                )
        return stored_identity_fields


@dataclass(frozen=True, slots=True)
class MediaDirectoryIdentity:
    """Identify the directory independently of its current name."""

    storage_device_id: int
    storage_file_number: int

    @classmethod
    def decode_directory_identity(cls, stored_directory_fields: Mapping[str, int]) -> MediaDirectoryIdentity:
        """Decode the directory coordinates saved before a move.

        Args:
            stored_directory_fields: Recorded volume and file number.
        """
        if stored_directory_fields.keys() != {"device", "inode"}:
            raise TypeError("Invalid directory identity fields")
        return cls(stored_directory_fields["device"], stored_directory_fields["inode"])

    def encode_directory_identity(self) -> dict[str, int]:
        """Preserve the directory coordinates shared by staging receipts and rename markers."""
        return {"device": self.storage_device_id, "inode": self.storage_file_number}


type MediaManifestSnapshot = tuple[tuple[str, MediaFileIdentity], ...]


def read_media_directory_identity(media_directory_path: Path) -> MediaDirectoryIdentity:
    """Capture the identity of a directory after rejecting redirected paths.

    Args:
        media_directory_path: Path to inspect without following links.
    """
    _, media_directory_stat = validate_media_directory(media_directory_path)
    return MediaDirectoryIdentity(media_directory_stat.st_dev, media_directory_stat.st_ino)


def assert_directory_identity(media_directory_path: Path, expected_directory_identity: MediaDirectoryIdentity) -> None:
    """Reject a directory replaced after the caller captured its identity.

    Args:
        media_directory_path: Path to inspect without following links.
        expected_directory_identity: Previously recorded directory coordinates.
    """
    if read_media_directory_identity(media_directory_path) != expected_directory_identity:
        raise ValueError("Asset directory identity changed")


def list_directory_entries(
    media_directory_path: Path, *, expected_directory_identity: MediaDirectoryIdentity | None = None
) -> list[tuple[str, MediaFileIdentity]]:
    """Inventory verified media entries in deterministic name order.

    Args:
        media_directory_path: Directory to inspect or clean.
        expected_directory_identity: Previously recorded directory coordinates.
    """
    if expected_directory_identity is None:
        validate_media_directory(media_directory_path)
    else:
        assert_directory_identity(media_directory_path, expected_directory_identity)
    media_directory_entries: list[tuple[str, MediaFileIdentity]] = []
    for media_directory_item in media_directory_path.iterdir():
        validate_storage_filename(media_directory_item.name)
        media_directory_entries.append(
            (media_directory_item.name, read_media_file_identity(media_directory_item, is_single_link_required=True))
        )
    media_directory_entries.sort(key=lambda media_directory_entry: (media_directory_entry[0].casefold(), media_directory_entry[0]))
    return media_directory_entries


def verify_directory_manifest(
    media_directory_path: Path,
    expected_files_by_name: Mapping[str, MediaFileIdentity],
    *,
    expected_directory_identity: MediaDirectoryIdentity | None = None,
) -> None:
    """Require the exact registered names and identities, including no extras.

    Args:
        media_directory_path: Directory to inspect or clean.
        expected_files_by_name: Registered identities indexed by exact filename.
        expected_directory_identity: Previously recorded directory coordinates.
    """
    if (
        dict(list_directory_entries(media_directory_path, expected_directory_identity=expected_directory_identity))
        != expected_files_by_name
    ):
        raise ValueError("Asset directory contents changed")


def verify_same_file(initial_file_stat: os.stat_result, current_file_stat: os.stat_result) -> None:
    """Compare physical coordinates while a write may still change size or timestamps.

    Args:
        initial_file_stat: Metadata captured before the operation.
        current_file_stat: Metadata captured after opening or reading.
    """
    if (initial_file_stat.st_dev, initial_file_stat.st_ino) != (current_file_stat.st_dev, current_file_stat.st_ino):
        raise ValueError("File was replaced during operation")


def build_image_identity(
    image_directory_identity: MediaDirectoryIdentity,
    metadata_file_identity: MediaFileIdentity,
    chunk_file_identity: MediaFileIdentity,
) -> MediaFileIdentity:
    """Track one movable Zarr directory and both owned members.

    Args:
        image_directory_identity: Directory coordinates stable across publication.
        metadata_file_identity: Verified array descriptor identity.
        chunk_file_identity: Verified compressed pixel identity.
    """
    return MediaFileIdentity(
        metadata_file_identity.media_size_bytes + chunk_file_identity.media_size_bytes,
        max(metadata_file_identity.media_modified_ns, chunk_file_identity.media_modified_ns),
        image_directory_identity.storage_device_id,
        image_directory_identity.storage_file_number,
        (metadata_file_identity, chunk_file_identity),
    )


def read_media_file_identity(media_file_path: Path, *, is_single_link_required: bool) -> MediaFileIdentity:
    """Inspect an ordinary file or one flat managed array without reading pixels.

    Args:
        media_file_path: Path to inspect without following links.
        is_single_link_required: Whether the file must have exactly one link.
    """
    if is_single_link_required and media_file_path.suffix in {".zarr", ".part"} and media_file_path.is_dir():
        image_directory_identity = read_media_directory_identity(media_file_path)
        if {image_part_path.name for image_part_path in media_file_path.iterdir()} != set(ZARR_IMAGE_FILENAMES):
            raise ValueError("Unexpected image directory contents")
        return build_image_identity(
            image_directory_identity,
            build_file_identity(read_regular_file_stat(media_file_path / ZARR_METADATA_FILENAME, is_single_link_required=True)),
            build_file_identity(read_regular_file_stat(media_file_path / ZARR_CHUNK_FILENAME, is_single_link_required=True)),
        )
    return build_file_identity(read_regular_file_stat(media_file_path, is_single_link_required=is_single_link_required))


def build_file_identity(media_file_stat: os.stat_result) -> MediaFileIdentity:
    """Project one stat result into the stored media identity.

    Args:
        media_file_stat: File metadata returned by one stat call.
    """
    return MediaFileIdentity(media_file_stat.st_size, media_file_stat.st_mtime_ns, media_file_stat.st_dev, media_file_stat.st_ino)


def read_regular_file_stat(media_file_path: Path, *, is_single_link_required: bool = False) -> os.stat_result:
    """Reject non-files, redirected entries and optionally hard links.

    Args:
        media_file_path: Path to inspect without following links.
        is_single_link_required: Whether the file must have exactly one link.
    """
    media_file_stat = media_file_path.lstat()
    if (
        not stat.S_ISREG(media_file_stat.st_mode)
        or local_filesystem_driver.is_reparse_point(media_file_stat)
        or (is_single_link_required and media_file_stat.st_nlink != 1)
    ):
        raise ValueError("Expected an owned regular file")
    return media_file_stat


def assert_file_destination_available(destination_file_path: Path) -> None:
    """Distinguish an occupied file from an unsafe destination before an exclusive move.

    Args:
        destination_file_path: Checked path to be created without replacing an existing entry.

    Raises:
        ValueError: An existing entry is not an ordinary single-link file.
        FileExistsError: An ordinary file already occupies the destination.
    """
    if destination_file_path.exists():
        read_media_file_identity(destination_file_path, is_single_link_required=True)
        raise FileExistsError(destination_file_path.name)


def verify_source_after_read(media_file_path: Path, expected_file_identity: MediaFileIdentity) -> None:
    """Detect a redirected parent or changed source after a sequential copy.

    Admission checked the full path. A redirected parent can still point to
    the original file, so the file identity alone is insufficient.

    Args:
        media_file_path: Path to inspect without following links.
        expected_file_identity: Recorded identity to compare with the current entry.
    """
    source_parent_stat = media_file_path.parent.lstat()
    if stat.S_ISLNK(source_parent_stat.st_mode) or local_filesystem_driver.is_reparse_point(source_parent_stat):
        raise ValueError("Source directory was redirected")
    if read_media_file_identity(media_file_path, is_single_link_required=False) != expected_file_identity:
        raise ValueError("Source changed during read")


def verify_open_identity(initial_file_identity: MediaFileIdentity, current_file_stat: os.stat_result) -> None:
    """Reject a change in physical identity, size or modification time.

    Args:
        initial_file_identity: File coordinates, size and timestamp observed before opening.
        current_file_stat: Live handle or path metadata captured after opening or reading.
    """
    if initial_file_identity != build_file_identity(current_file_stat):
        raise ValueError("File identity changed during operation")


def assert_file_identity(
    media_file_path: Path, expected_file_identity: MediaFileIdentity, *, identity_mismatch_message: str = _STAGED_FILE_MISMATCH
) -> None:
    """Require the expected single-link file before a destructive operation.

    Args:
        media_file_path: Path to inspect without following links.
        expected_file_identity: Recorded identity to compare with the current entry.
        identity_mismatch_message: Diagnostic distinguishing an original file from a staging entry.
    """
    observed_file_identity = read_media_file_identity(media_file_path, is_single_link_required=True)
    if observed_file_identity != expected_file_identity:
        raise ValueError(identity_mismatch_message)


def assert_path_matches(media_file_path: Path, opened_file_identity: MediaFileIdentity) -> None:
    """Verify that the managed path still refers to the opened file.

    Args:
        media_file_path: Path to inspect without following links.
        opened_file_identity: File identity confirmed against the open handle.
    """
    verify_open_identity(opened_file_identity, read_regular_file_stat(media_file_path, is_single_link_required=True))


def delete_owned_file(media_file_path: Path, expected_file_identity: MediaFileIdentity, *, is_absence_allowed: bool = False) -> None:
    """Delete only the expected single-link file, tolerating absence only when requested.

    Args:
        media_file_path: Path to inspect without following links.
        expected_file_identity: Recorded identity to compare with the current entry.
        is_absence_allowed: Whether an already absent file counts as successful removal.
    """
    try:
        assert_file_identity(media_file_path, expected_file_identity)
    except FileNotFoundError:
        if is_absence_allowed:
            return
        raise
    if expected_file_identity.image_part_identities:
        image_directory_identity = MediaDirectoryIdentity(
            expected_file_identity.storage_device_id, expected_file_identity.storage_file_number
        )
        for image_part_name, image_part_identity in zip(ZARR_IMAGE_FILENAMES, expected_file_identity.image_part_identities, strict=True):
            assert_directory_identity(media_file_path, image_directory_identity)
            delete_owned_file(media_file_path / image_part_name, image_part_identity)
        assert_directory_identity(media_file_path, image_directory_identity)
        media_file_path.rmdir()
    else:
        media_file_path.unlink()


def remove_partial_file(media_file_path: Path, opened_file_stat: os.stat_result) -> None:
    """An incomplete write has no final size or timestamp. Require its original handle identity.

    Args:
        media_file_path: Path to inspect without following links.
        opened_file_stat: Identity captured from the original handle.
    """
    try:
        current_file_stat = read_regular_file_stat(media_file_path, is_single_link_required=True)
    except FileNotFoundError:
        return
    verify_same_file(opened_file_stat, current_file_stat)
    media_file_path.unlink()


def verify_written_file(media_file_path: Path, opened_file_stat: os.stat_result, expected_file_bytes: int) -> MediaFileIdentity:
    """Confirm the final size and capture the timestamp after the writer closes.

    Windows finalizes modification time when the last writer closes.

    Args:
        media_file_path: Path to inspect without following links.
        opened_file_stat: Identity captured from the original handle.
        expected_file_bytes: Expected final length in bytes.
    """
    media_file_stat = read_regular_file_stat(media_file_path, is_single_link_required=True)
    verify_same_file(opened_file_stat, media_file_stat)
    if media_file_stat.st_size != expected_file_bytes:
        raise OSError("File size changed during write")
    return build_file_identity(media_file_stat)


def move_owned_file(
    source_file_path: Path,
    destination_file_path: Path,
    expected_file_identity: MediaFileIdentity,
    *,
    source_mismatch_message: str = _STAGED_FILE_MISMATCH,
) -> None:
    """Recheck ownership on each move attempt and verify the destination.

    Args:
        source_file_path: Authorized input to read or move.
        destination_file_path: Destination that must not be overwritten.
        expected_file_identity: Recorded identity to compare with the current entry.
        source_mismatch_message: Diagnostic for a source replaced before a move attempt.
    """

    def move_verified_file() -> None:
        """Move the original file without replacing a destination."""
        assert_file_identity(source_file_path, expected_file_identity, identity_mismatch_message=source_mismatch_message)
        rename_without_replacement(source_file_path, destination_file_path)

    retry_file_operation(move_verified_file)
    assert_file_identity(destination_file_path, expected_file_identity)
