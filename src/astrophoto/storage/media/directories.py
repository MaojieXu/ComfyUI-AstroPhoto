"""Manage exclusive directory creation, verified moves and case-only renames."""

from __future__ import annotations

import os
import uuid
from collections.abc import Mapping
from pathlib import Path

from ...core.filesystem.operations import rename_without_replacement, retry_file_operation
from ...core.filesystem.paths import resolve_checked_path, validate_storage_filename
from ...domain.assets import AssetMediaType
from .identity import (
    MediaDirectoryIdentity,
    MediaFileIdentity,
    assert_directory_identity,
    delete_owned_file,
    read_media_directory_identity,
    verify_directory_manifest,
)
from .paths import ManagedMediaPaths


def rename_directory_verified(
    source_asset_dir: Path,
    destination_asset_directory_path: Path,
    asset_directory_identity_record: MediaDirectoryIdentity,
    expected_files_by_name: Mapping[str, MediaFileIdentity],
) -> None:
    """Validate the manifest on each move attempt and try to restore a failed publication.

    Args:
        source_asset_dir: Authorized input to read or move.
        destination_asset_directory_path: Exclusive asset-directory destination of the move.
        asset_directory_identity_record: Recorded directory identity to preserve across the move.
        expected_files_by_name: Registered identities indexed by exact filename.
    """

    def move_verified_directory(current_asset_dir: Path, destination_asset_dir: Path) -> None:
        """Move a verified directory without overwriting a competing entry.

        Args:
            current_asset_dir: Directory to verify before moving.
            destination_asset_dir: Destination that must not be overwritten.
        """
        verify_directory_manifest(current_asset_dir, expected_files_by_name, expected_directory_identity=asset_directory_identity_record)
        rename_without_replacement(current_asset_dir, destination_asset_dir)

    retry_file_operation(lambda: move_verified_directory(source_asset_dir, destination_asset_directory_path))
    try:
        verify_directory_manifest(
            destination_asset_directory_path,
            expected_files_by_name,
            expected_directory_identity=asset_directory_identity_record,
        )
    except BaseException as operation_failure_error:
        try:
            if source_asset_dir.exists():
                raise FileExistsError(source_asset_dir.name)
            retry_file_operation(lambda: move_verified_directory(destination_asset_directory_path, source_asset_dir))
        except Exception as move_recovery_error:
            operation_failure_error.add_note(f"Directory move recovery failed: {type(move_recovery_error).__name__}")
        raise


def read_asset_directory_identity(
    managed_media_paths: ManagedMediaPaths, asset_media_type: AssetMediaType, asset_directory_name: str
) -> MediaDirectoryIdentity:
    """Require the registered spelling even when Windows resolves a case alias.

    Args:
        managed_media_paths: Checked paths for the active library.
        asset_media_type: Category that determines the managed parent.
        asset_directory_name: Exact spelling of the registered asset directory.
    """
    media_file_path = managed_media_paths.resolve_asset_directory(asset_media_type, asset_directory_name)
    if asset_directory_name not in os.listdir(media_file_path.parent):
        raise FileNotFoundError(asset_directory_name)
    return read_media_directory_identity(media_file_path)


def rename_asset_directory(
    managed_media_paths: ManagedMediaPaths,
    asset_media_type: AssetMediaType,
    previous_directory_name: str,
    requested_directory_name: str,
    *,
    expected_files_by_name: Mapping[str, MediaFileIdentity],
    expected_directory_identity: MediaDirectoryIdentity | None = None,
    temporary_directory_name: str | None = None,
) -> tuple[str, str]:
    """Rename a registered asset, staging case-only changes for recovery.

    Args:
        managed_media_paths: Checked paths for the active library.
        asset_media_type: Category that determines the managed parent.
        previous_directory_name: Exact name registered before the rename.
        requested_directory_name: Requested spelling after the rename.
        expected_files_by_name: Registered identities indexed by exact filename.
        expected_directory_identity: Previously recorded directory coordinates.
        temporary_directory_name: Reserved sibling used for case-only changes.
    """
    source_asset_dir = managed_media_paths.resolve_asset_directory(asset_media_type, previous_directory_name)
    destination_asset_dir = managed_media_paths.resolve_asset_directory(asset_media_type, requested_directory_name)
    asset_directory_identity_record = read_asset_directory_identity(managed_media_paths, asset_media_type, previous_directory_name)
    if expected_directory_identity is not None and asset_directory_identity_record != expected_directory_identity:
        raise ValueError("Asset directory changed before rename")
    verify_directory_manifest(source_asset_dir, expected_files_by_name)
    if destination_asset_dir.exists():
        if previous_directory_name == requested_directory_name:
            return managed_media_paths.build_storage_relative_key(source_asset_dir), managed_media_paths.build_storage_relative_key(
                source_asset_dir
            )
        if (
            previous_directory_name.casefold() != requested_directory_name.casefold()
            or read_media_directory_identity(destination_asset_dir) != asset_directory_identity_record
        ):
            raise FileExistsError(destination_asset_dir.name)
        # Reuse the persisted sibling for both the forward move and interrupted rollback.
        rename_temporary_dir = managed_media_paths.resolve_asset_directory(
            asset_media_type, temporary_directory_name or f".ap-rename-{uuid.uuid4().hex}"
        )
        assert_directory_identity(source_asset_dir, asset_directory_identity_record)
        rename_without_replacement(source_asset_dir, rename_temporary_dir)
        try:
            verify_directory_manifest(
                rename_temporary_dir, expected_files_by_name, expected_directory_identity=asset_directory_identity_record
            )
            rename_without_replacement(rename_temporary_dir, destination_asset_dir)
        except BaseException as operation_failure_error:
            try:
                verify_directory_manifest(
                    rename_temporary_dir, expected_files_by_name, expected_directory_identity=asset_directory_identity_record
                )
                rename_without_replacement(rename_temporary_dir, source_asset_dir)
            except Exception as move_recovery_error:
                operation_failure_error.add_note(f"Case-only directory rename recovery failed ({type(move_recovery_error).__name__})")
            raise
    else:
        assert_directory_identity(source_asset_dir, asset_directory_identity_record)
        rename_without_replacement(source_asset_dir, destination_asset_dir)
    verify_directory_manifest(destination_asset_dir, expected_files_by_name, expected_directory_identity=asset_directory_identity_record)
    return managed_media_paths.build_storage_relative_key(source_asset_dir), managed_media_paths.build_storage_relative_key(
        destination_asset_dir
    )


def remove_verified_stage_directory(
    managed_media_paths: ManagedMediaPaths, staged_asset_path: Path, verified_files_by_name: Mapping[str, MediaFileIdentity]
) -> int:
    """Remove a verified stage, rechecking each file before unlinking it.

    Args:
        managed_media_paths: Library that owns the operation staging area.
        staged_asset_path: Directory resolved from a validated asset stage key.
        verified_files_by_name: Exact manifest or verified remaining subset approved by the caller.

    Returns:
        Number of bytes released after the stage directory has been removed.
    """
    released_media_bytes = 0
    for staged_file_name, expected_file_identity in verified_files_by_name.items():
        staged_file_path = resolve_checked_path(staged_asset_path / validate_storage_filename(staged_file_name))
        delete_owned_file(staged_file_path, expected_file_identity)
        released_media_bytes += expected_file_identity.media_size_bytes
    staged_asset_path.rmdir()
    managed_media_paths.remove_empty_parent_directories(staged_asset_path.parent, is_operation_stage=True)
    return released_media_bytes
