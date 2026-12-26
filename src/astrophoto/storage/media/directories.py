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
    list_directory_entries,
    read_media_directory_identity,
    verify_directory_manifest,
)
from .paths import ManagedMediaPaths


def _move_matching_directory_once(
    source_asset_dir: Path,
    destination_asset_dir: Path,
    expected_directory_identity: MediaDirectoryIdentity,
    expected_files_by_name: Mapping[str, MediaFileIdentity],
) -> None:
    """Move a matching directory without overwriting the destination or retrying.

    Args:
        source_asset_dir: Directory to recheck immediately before the move.
        destination_asset_dir: Unoccupied destination for this step.
        expected_directory_identity: Directory recorded before publication or removal.
        expected_files_by_name: Exact manifest required for forward and recovery moves.
    """
    verify_directory_manifest(source_asset_dir, expected_files_by_name, expected_directory_identity=expected_directory_identity)
    rename_without_replacement(source_asset_dir, destination_asset_dir)


def rename_directory_verified(
    source_asset_dir: Path,
    destination_asset_dir: Path,
    expected_directory_identity: MediaDirectoryIdentity,
    expected_files_by_name: Mapping[str, MediaFileIdentity],
) -> None:
    """Recheck each move attempt and attempt rollback if the destination fails verification.

    Args:
        source_asset_dir: Registered directory or operation-owned stage to move.
        destination_asset_dir: Exclusive asset-directory destination of the move.
        expected_directory_identity: Recorded directory identity to preserve across the move.
        expected_files_by_name: Registered identities indexed by exact filename.
    """

    retry_file_operation(
        lambda: _move_matching_directory_once(source_asset_dir, destination_asset_dir, expected_directory_identity, expected_files_by_name)
    )
    try:
        verify_directory_manifest(
            destination_asset_dir,
            expected_files_by_name,
            expected_directory_identity=expected_directory_identity,
        )
    except BaseException as operation_failure_error:
        try:
            if source_asset_dir.exists():
                raise FileExistsError(source_asset_dir.name)
            retry_file_operation(
                lambda: _move_matching_directory_once(
                    destination_asset_dir, source_asset_dir, expected_directory_identity, expected_files_by_name
                )
            )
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
    registered_asset_dir = managed_media_paths.resolve_asset_directory(asset_media_type, asset_directory_name)
    if asset_directory_name not in os.listdir(registered_asset_dir.parent):
        raise FileNotFoundError(asset_directory_name)
    return read_media_directory_identity(registered_asset_dir)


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

    Returns:
        Original and resulting storage keys, identical for an unchanged name.
    """
    source_asset_dir = managed_media_paths.resolve_asset_directory(asset_media_type, previous_directory_name)
    destination_asset_dir = managed_media_paths.resolve_asset_directory(asset_media_type, requested_directory_name)
    observed_directory_identity = read_asset_directory_identity(managed_media_paths, asset_media_type, previous_directory_name)
    if expected_directory_identity is not None and observed_directory_identity != expected_directory_identity:
        raise ValueError("Asset directory changed before rename")
    verify_directory_manifest(source_asset_dir, expected_files_by_name)
    if destination_asset_dir.exists():
        if previous_directory_name == requested_directory_name:
            unchanged_asset_key = managed_media_paths.build_storage_relative_key(source_asset_dir)
            return unchanged_asset_key, unchanged_asset_key
        if (
            previous_directory_name.casefold() != requested_directory_name.casefold()
            or read_media_directory_identity(destination_asset_dir) != observed_directory_identity
        ):
            raise FileExistsError(destination_asset_dir.name)
        # Reuse the persisted sibling for both the forward move and interrupted rollback.
        temporary_asset_dir = managed_media_paths.resolve_asset_directory(
            asset_media_type, temporary_directory_name or f".ap-rename-{uuid.uuid4().hex}"
        )
        assert_directory_identity(source_asset_dir, observed_directory_identity)
        rename_without_replacement(source_asset_dir, temporary_asset_dir)
        try:
            _move_matching_directory_once(temporary_asset_dir, destination_asset_dir, observed_directory_identity, expected_files_by_name)
        except BaseException as operation_failure_error:
            try:
                _move_matching_directory_once(temporary_asset_dir, source_asset_dir, observed_directory_identity, expected_files_by_name)
            except Exception as move_recovery_error:
                operation_failure_error.add_note(f"Case-only directory rename recovery failed ({type(move_recovery_error).__name__})")
            raise
    else:
        assert_directory_identity(source_asset_dir, observed_directory_identity)
        rename_without_replacement(source_asset_dir, destination_asset_dir)
    verify_directory_manifest(destination_asset_dir, expected_files_by_name, expected_directory_identity=observed_directory_identity)
    return managed_media_paths.build_storage_relative_key(source_asset_dir), managed_media_paths.build_storage_relative_key(
        destination_asset_dir
    )


def remove_complete_stage_directory(
    managed_media_paths: ManagedMediaPaths,
    staged_asset_path: Path,
    expected_files_by_name: Mapping[str, MediaFileIdentity],
    expected_directory_identity: MediaDirectoryIdentity,
) -> int:
    """Require the entire original manifest before starting a purge.

    Args:
        managed_media_paths: Library that owns the operation stage.
        staged_asset_path: Directory resolved from a validated asset stage key.
        expected_files_by_name: Complete set of files recorded before cleanup.
        expected_directory_identity: Identity captured before the directory move or write.

    Returns:
        Number of bytes removed from the complete stage.
    """
    verify_directory_manifest(staged_asset_path, expected_files_by_name, expected_directory_identity=expected_directory_identity)
    return _remove_verified_stage_directory(managed_media_paths, staged_asset_path, expected_files_by_name, expected_directory_identity)


def remove_remaining_stage_directory(
    managed_media_paths: ManagedMediaPaths,
    staged_asset_path: Path,
    allowed_files_by_name: Mapping[str, MediaFileIdentity],
    *,
    expected_directory_identity: MediaDirectoryIdentity | None,
    manifest_mismatch_message: str,
) -> int:
    """Finish interrupted cleanup only if every remaining file still belongs to the operation.

    Args:
        managed_media_paths: Library that owns the operation stage.
        staged_asset_path: Directory resolved from a persisted stage key.
        allowed_files_by_name: Recorded identities, empty when only an empty stage may be discarded.
        expected_directory_identity: Directory coordinates when recorded by the operation.
        manifest_mismatch_message: Operation-specific diagnostic for an unknown or changed file.

    Returns:
        Number of bytes removed in this cleanup attempt.
    """
    remaining_files_by_name = dict(list_directory_entries(staged_asset_path, expected_directory_identity=expected_directory_identity))
    if any(
        allowed_files_by_name.get(stored_media_filename) != remaining_file_identity
        for stored_media_filename, remaining_file_identity in remaining_files_by_name.items()
    ):
        raise ValueError(manifest_mismatch_message)
    return _remove_verified_stage_directory(managed_media_paths, staged_asset_path, remaining_files_by_name, expected_directory_identity)


def _remove_verified_stage_directory(
    managed_media_paths: ManagedMediaPaths,
    staged_asset_path: Path,
    verified_files_by_name: Mapping[str, MediaFileIdentity],
    expected_directory_identity: MediaDirectoryIdentity | None,
) -> int:
    """Remove a verified stage, rechecking each file before unlinking it.

    Args:
        managed_media_paths: Library that owns the operation staging area.
        staged_asset_path: Directory resolved from a validated asset stage key.
        expected_directory_identity: Original directory when recorded before publication or removal.
        verified_files_by_name: Exact manifest or verified remaining subset approved by the caller.

    Returns:
        Number of bytes released after the stage directory has been removed.
    """
    released_media_bytes = 0
    for staged_file_name, expected_file_identity in verified_files_by_name.items():
        staged_file_path = resolve_checked_path(staged_asset_path / validate_storage_filename(staged_file_name))
        delete_owned_file(staged_file_path, expected_file_identity)
        released_media_bytes += expected_file_identity.media_size_bytes
    if expected_directory_identity is not None:
        assert_directory_identity(staged_asset_path, expected_directory_identity)
    staged_asset_path.rmdir()
    managed_media_paths.remove_empty_parent_directories(staged_asset_path.parent, is_operation_stage=True)
    return released_media_bytes
