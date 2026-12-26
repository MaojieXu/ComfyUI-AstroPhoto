"""Inspect sources and managed assets, read files and verify exports."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Literal

from ...core.filesystem.paths import resolve_checked_path, validate_storage_filename
from ...domain.assets import AssetMediaType
from .identity import (
    MEDIA_COPY_CHUNK_BYTES,
    MediaFileIdentity,
    assert_file_destination_available,
    assert_path_matches,
    build_file_identity,
    delete_owned_file,
    list_directory_entries,
    move_owned_file,
    read_media_file_identity,
    remove_partial_file,
    verify_open_identity,
    verify_written_file,
)
from .paths import ManagedMediaPaths, validate_media_directory


@dataclass(frozen=True, slots=True)
class ExportedMediaFile:
    """Identify a completed file copy before publication of its enclosing export directory."""

    export_file_name: str
    exported_file_identity: MediaFileIdentity


def read_source_fingerprint(source_file_path: Path) -> MediaFileIdentity:
    """Read cheap identity metadata only. This does not authorize the external path.

    Args:
        source_file_path: External path whose ancestry and regular-file status must be checked.
    """
    return read_media_file_identity(resolve_checked_path(source_file_path), is_single_link_required=False)


def read_authorized_source_identity(source_file_path: Path, *, is_single_link_required: bool = False) -> MediaFileIdentity:
    """Read identity metadata after the caller validated source path ancestry.

    Args:
        source_file_path: Entry beneath a source directory already checked by the caller.
        is_single_link_required: Whether the file must have exactly one link.
    """
    return read_media_file_identity(source_file_path, is_single_link_required=is_single_link_required)


@contextmanager
def open_verified_source(source_file_path: Path, expected_file_identity: MediaFileIdentity) -> Iterator[BinaryIO]:
    """Open a caller-authorized source and reject replacement or metadata changes.

    Args:
        source_file_path: Source selected by the caller and rechecked before opening.
        expected_file_identity: Recorded identity to compare with the current entry.
    """
    with _open_verified_stream(
        resolve_checked_path(source_file_path), expected_file_identity, is_single_link_required=False
    ) as media_file_stream:
        yield media_file_stream


@contextmanager
def _open_verified_stream(
    media_file_path: Path, expected_file_identity: MediaFileIdentity, *, is_single_link_required: bool
) -> Iterator[BinaryIO]:
    """Compare path and handle identity before and after a successful read.

    Args:
        media_file_path: Path to inspect without following links.
        expected_file_identity: Recorded identity to compare with the current entry.
        is_single_link_required: Whether the file must have exactly one link.
    """
    if read_media_file_identity(media_file_path, is_single_link_required=is_single_link_required) != expected_file_identity:
        raise ValueError("Source fingerprint changed")
    with media_file_path.open("rb") as media_file_stream:
        if build_file_identity(os.fstat(media_file_stream.fileno())) != expected_file_identity:
            raise ValueError("Source changed during open")
        yield media_file_stream
        if (
            build_file_identity(os.fstat(media_file_stream.fileno())) != expected_file_identity
            or read_media_file_identity(resolve_checked_path(media_file_path), is_single_link_required=is_single_link_required)
            != expected_file_identity
        ):
            raise ValueError("Source changed during read")


def inspect_file_presence(
    managed_media_paths: ManagedMediaPaths, asset_media_type: AssetMediaType, asset_directory_name: str, asset_file_name: str
) -> Literal["missing", "unavailable", "unchecked"]:
    """Classify availability without certifying that the file contents match the record.

    Args:
        managed_media_paths: Checked paths for the active library.
        asset_media_type: Category that determines the managed parent.
        asset_directory_name: Exact spelling of the registered asset directory.
        asset_file_name: Registered name of one member.
    """
    try:
        read_media_file_identity(
            managed_media_paths.resolve_managed_file_path(
                managed_media_paths.build_asset_relative_key(asset_media_type, asset_directory_name, asset_file_name)
            ),
            is_single_link_required=True,
        )
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError):
        return "unavailable"
    return "unchecked"


def read_managed_file_identity(managed_media_paths: ManagedMediaPaths, storage_relative_key: str) -> MediaFileIdentity:
    """Inspect a registered media file without reading pixels.

    Args:
        managed_media_paths: Checked paths for the active library.
        storage_relative_key: Slash-separated path relative to the library.
    """
    return read_media_file_identity(managed_media_paths.resolve_managed_file_path(storage_relative_key), is_single_link_required=True)


def list_asset_entries(
    managed_media_paths: ManagedMediaPaths, asset_media_type: AssetMediaType, asset_directory_name: str
) -> list[tuple[str, MediaFileIdentity]]:
    """List regular files and complete image arrays, rejecting links and unknown directories.

    Args:
        managed_media_paths: Checked paths for the active library.
        asset_media_type: Category that determines the managed parent.
        asset_directory_name: Exact spelling of the registered asset directory.
    """
    media_directory_path = managed_media_paths.resolve_asset_directory(asset_media_type, asset_directory_name)
    return list_directory_entries(media_directory_path)


def inspect_asset_entries(
    managed_media_paths: ManagedMediaPaths, asset_media_type: AssetMediaType, asset_directory_name: str
) -> list[tuple[str, MediaFileIdentity]] | None:
    """Return immediate entries, or None when a safe parent contains no Asset directory.

    Args:
        managed_media_paths: Checked paths for the active library.
        asset_media_type: Category that determines the managed parent.
        asset_directory_name: Exact spelling of the registered asset directory.
    """
    media_directory_path = managed_media_paths.resolve_asset_directory(asset_media_type, asset_directory_name)
    validate_media_directory(media_directory_path.parent)
    resolve_checked_path(media_directory_path)
    try:
        media_directory_path.lstat()
    except FileNotFoundError:
        return None
    return list_directory_entries(media_directory_path)


@contextmanager
def open_managed_file(managed_media_paths: ManagedMediaPaths, storage_relative_key: str) -> Iterator[BinaryIO]:
    """Yield a read handle after checking that its path and identity still agree.

    Args:
        managed_media_paths: Checked paths for the active library.
        storage_relative_key: Slash-separated path relative to the library.
    """
    media_file_path = managed_media_paths.resolve_managed_file_path(storage_relative_key)
    initial_file_identity = read_media_file_identity(media_file_path, is_single_link_required=True)
    with media_file_path.open("rb") as media_file_stream:
        verify_open_identity(initial_file_identity, os.fstat(media_file_stream.fileno()))
        assert_path_matches(media_file_path, initial_file_identity)
        yield media_file_stream


def _resolve_export_entry(managed_media_paths: ManagedMediaPaths, export_destination_dir: Path, export_entry_name: str) -> Path:
    """Resolve a single export file or directory outside the managed library.

    Args:
        managed_media_paths: Library excluded from export destinations.
        export_destination_dir: Authorized parent directory to recheck now.
        export_entry_name: Single child name from the export request or persisted receipt.
    """
    validated_export_dir, _ = validate_media_directory(export_destination_dir)
    if validated_export_dir.is_relative_to(managed_media_paths.library_storage_root):
        raise ValueError("Export destination must be outside managed storage")
    return resolve_checked_path(validated_export_dir / validate_storage_filename(export_entry_name))


def copy_managed_file(
    managed_media_paths: ManagedMediaPaths,
    storage_relative_key: str,
    export_destination_dir: Path,
    export_file_name: str,
    expected_file_identity: MediaFileIdentity,
) -> ExportedMediaFile:
    """Copy an entire managed file to a runtime-authorized existing directory.

    Args:
        managed_media_paths: Checked paths for the active library.
        storage_relative_key: Slash-separated path relative to the library.
        export_destination_dir: Existing authorized directory outside the library.
        export_file_name: File name to create without replacing existing content.
        expected_file_identity: Recorded identity to compare with the current entry.
    """
    source_file_path = managed_media_paths.resolve_managed_file_path(storage_relative_key)
    destination_file_path = _resolve_export_entry(managed_media_paths, export_destination_dir, export_file_name)
    assert_file_destination_available(destination_file_path)

    if expected_file_identity.image_part_identities:
        from .staging import write_image_directory

        exported_file_identity = write_image_directory(destination_file_path, source_file_path, expected_file_identity)
        return ExportedMediaFile(destination_file_path.name, exported_file_identity)

    temporary_file_path = destination_file_path.with_name(f".ap-export-{uuid.uuid4().hex}.tmp")
    copied_file_bytes = 0
    opened_output_stat = None
    try:
        with (
            _open_verified_stream(source_file_path, expected_file_identity, is_single_link_required=True) as source_input_stream,
            temporary_file_path.open("xb") as export_output_stream,
        ):
            opened_output_stat = os.fstat(export_output_stream.fileno())
            while source_chunk_bytes := source_input_stream.read(MEDIA_COPY_CHUNK_BYTES):
                copied_file_bytes += len(source_chunk_bytes)
                if copied_file_bytes > expected_file_identity.media_size_bytes:
                    raise ValueError("Managed file grew during export")
                if export_output_stream.write(source_chunk_bytes) != len(source_chunk_bytes):
                    raise OSError("Incomplete export write")
            if copied_file_bytes != expected_file_identity.media_size_bytes:
                raise ValueError("Incomplete export copy")
            export_output_stream.flush()
            os.fsync(export_output_stream.fileno())
    except BaseException as operation_failure_error:
        if opened_output_stat is not None:
            try:
                remove_partial_file(temporary_file_path, opened_output_stat)
            except (OSError, ValueError) as partial_cleanup_error:
                operation_failure_error.add_note(f"Export cleanup failed: {type(partial_cleanup_error).__name__}")
        raise

    exported_file_identity = verify_written_file(temporary_file_path, opened_output_stat, copied_file_bytes)
    try:
        move_owned_file(temporary_file_path, destination_file_path, exported_file_identity)
    except BaseException as operation_failure_error:
        try:
            delete_owned_file(temporary_file_path, exported_file_identity, is_absence_allowed=True)
        except (OSError, ValueError) as partial_cleanup_error:
            operation_failure_error.add_note(f"Export cleanup failed: {type(partial_cleanup_error).__name__}")
        raise
    return ExportedMediaFile(destination_file_path.name, exported_file_identity)


def verify_export_directory(
    managed_media_paths: ManagedMediaPaths,
    export_destination_dir: Path,
    export_asset_name: str,
    expected_files_by_name: Mapping[str, MediaFileIdentity],
) -> int | None:
    """Verify one previously exported Asset directory without changing it.

    Args:
        managed_media_paths: Checked paths for the active library.
        export_destination_dir: Existing authorized directory outside the library.
        export_asset_name: Asset subdirectory whose full manifest must match.
        expected_files_by_name: Identities of the exported copies indexed by exact filename.
    """
    exported_asset_dir = _resolve_export_entry(managed_media_paths, export_destination_dir, export_asset_name)
    try:
        exported_asset_dir.lstat()
    except FileNotFoundError:
        return None
    exported_files_by_name = dict(list_directory_entries(exported_asset_dir))
    if exported_files_by_name != expected_files_by_name:
        return None
    return sum(exported_file_identity.media_size_bytes for exported_file_identity in exported_files_by_name.values())
