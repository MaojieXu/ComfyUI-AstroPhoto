"""Stage, restore or purge registered assets and individual media files."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ...domain.assets import AssetMediaType
from .directories import remove_complete_stage_directory, remove_remaining_stage_directory, rename_directory_verified
from .identity import (
    MediaDirectoryIdentity,
    MediaFileIdentity,
    MediaManifestSnapshot,
    assert_file_destination_available,
    delete_owned_file,
    move_owned_file,
    read_media_directory_identity,
    read_media_file_identity,
)
from .paths import OPERATION_STAGE_RELATIVE_PATH, ManagedMediaPaths, validate_media_directory, validate_operation_id


@dataclass(frozen=True, slots=True)
class StagedFileDeletionRecord:
    """Record one verified managed media file moved into deletion staging."""

    original_relative_key: str
    deletion_stage_key: str
    expected_file_identity: MediaFileIdentity


@dataclass(frozen=True, slots=True)
class StagedAssetRemovalRecord:
    """Record one verified Asset directory moved into removal staging."""

    removal_stage_key: str
    asset_media_type: AssetMediaType
    media_asset_name: str
    expected_file_entries: MediaManifestSnapshot
    removal_directory_identity: MediaDirectoryIdentity


def stage_asset_removal(
    managed_media_paths: ManagedMediaPaths,
    asset_media_type: AssetMediaType,
    media_asset_name: str,
    media_operation_id: int,
    expected_file_entry_map: Mapping[str, MediaFileIdentity],
    *,
    requested_stage_key: str | None = None,
    expected_directory_identity: MediaDirectoryIdentity | None = None,
) -> StagedAssetRemovalRecord:
    """Move one verified Asset directory into operation-owned removal staging.

    Args:
        managed_media_paths: Paths bound to the library that owns the asset.
        asset_media_type: Media type of the Asset directory to remove.
        media_asset_name: Registered directory name for the target Asset.
        media_operation_id: Positive identifier owning the removal operation.
        expected_file_entry_map: Exact filename-to-identity manifest for the directory.
        requested_stage_key: Optional preallocated removal stage key.
        expected_directory_identity: Optional identity required before moving the directory.

    Returns:
        Record identifying the staged Asset removal for later restore or purge.
    """
    original_asset_path = managed_media_paths.resolve_asset_directory(asset_media_type, media_asset_name)
    observed_directory_identity = read_media_directory_identity(original_asset_path)
    if expected_directory_identity is not None and observed_directory_identity != expected_directory_identity:
        raise ValueError("Asset directory identity changed before removal")
    if requested_stage_key is not None:
        validate_operation_id(media_operation_id)
    removal_stage_key = requested_stage_key or managed_media_paths.allocate_removal_stage_key(media_operation_id)
    staged_asset_path = managed_media_paths.resolve_asset_stage_path(removal_stage_key)
    if staged_asset_path.parent.name != str(media_operation_id) or not staged_asset_path.name.startswith("remove-asset-"):
        raise ValueError("Asset removal stage belongs to another operation")
    managed_media_paths.ensure_media_directory(staged_asset_path.parent)
    rename_directory_verified(
        original_asset_path,
        staged_asset_path,
        observed_directory_identity,
        expected_file_entry_map,
    )
    return StagedAssetRemovalRecord(
        removal_stage_key,
        asset_media_type,
        media_asset_name,
        tuple(sorted(expected_file_entry_map.items())),
        observed_directory_identity,
    )


def recover_asset_removal(
    managed_media_paths: ManagedMediaPaths,
    staged_asset_key: str,
    asset_media_type: AssetMediaType,
    media_asset_name: str,
    expected_file_entry_map: Mapping[str, MediaFileIdentity],
    *,
    expected_directory_identity: MediaDirectoryIdentity,
    should_restore_directory: bool,
) -> int:
    """Restore a complete Asset directory or clean up its verified remaining subset.

    Args:
        managed_media_paths: Library paths used to resolve the persisted recovery intent.
        staged_asset_key: Persisted operation-owned Asset directory stage key.
        asset_media_type: Media type of the target Asset directory.
        media_asset_name: Registered directory name for the target Asset.
        expected_file_entry_map: Recorded filename-to-identity manifest for the stage.
        expected_directory_identity: Identity captured before the original directory move.
        should_restore_directory: Whether to restore the complete directory instead of cleaning it.

    Returns:
        Zero after a complete restore, or the byte count removed during cleanup.
    """
    staged_asset_path = managed_media_paths.resolve_asset_stage_path(staged_asset_key)
    if should_restore_directory:
        _restore_staged_asset_directory(
            managed_media_paths,
            staged_asset_path,
            asset_media_type,
            media_asset_name,
            expected_file_entry_map,
            expected_directory_identity,
        )
        return 0

    return remove_remaining_stage_directory(
        managed_media_paths,
        staged_asset_path,
        expected_file_entry_map,
        expected_directory_identity=expected_directory_identity,
        manifest_mismatch_message="Asset cleanup manifest changed",
    )


def has_asset_directory_stage(managed_media_paths: ManagedMediaPaths, staged_asset_key: str) -> bool:
    """Check a persisted operation-owned Asset directory stage without following links.

    Args:
        managed_media_paths: Library paths used to resolve the persisted staging key.
        staged_asset_key: Persisted operation-owned Asset directory stage key.

    Returns:
        True when the stage exists as a verified Asset directory.
    """
    staged_asset_path = managed_media_paths.resolve_asset_stage_path(staged_asset_key)
    try:
        # Directory validation alone reports both a missing stage and an existing file as non-directories.
        staged_asset_path.lstat()
        read_media_directory_identity(staged_asset_path)
    except FileNotFoundError:
        return False
    return True


def restore_asset_removal(
    managed_media_paths: ManagedMediaPaths,
    asset_removal_record: StagedAssetRemovalRecord,
) -> None:
    """Restore one complete staged Asset directory without replacing another.

    Args:
        managed_media_paths: Library paths for the staging area and original destination.
        asset_removal_record: Recorded staged Asset removal to restore.
    """
    staged_asset_path = managed_media_paths.resolve_asset_stage_path(asset_removal_record.removal_stage_key)
    _restore_staged_asset_directory(
        managed_media_paths,
        staged_asset_path,
        asset_removal_record.asset_media_type,
        asset_removal_record.media_asset_name,
        dict(asset_removal_record.expected_file_entries),
        asset_removal_record.removal_directory_identity,
    )


def remove_staged_asset(
    managed_media_paths: ManagedMediaPaths,
    asset_removal_record: StagedAssetRemovalRecord,
) -> int:
    """Remove one complete staged Asset directory after exact manifest verification.

    Args:
        managed_media_paths: Library paths that delimit cleanup of empty staging directories.
        asset_removal_record: Recorded staged Asset removal to purge.

    Returns:
        Total byte count released from the staged directory.
    """
    staged_asset_path = managed_media_paths.resolve_asset_stage_path(asset_removal_record.removal_stage_key)
    return remove_complete_stage_directory(
        managed_media_paths,
        staged_asset_path,
        dict(asset_removal_record.expected_file_entries),
        expected_directory_identity=asset_removal_record.removal_directory_identity,
    )


def stage_file_deletion(
    managed_media_paths: ManagedMediaPaths,
    original_relative_key: str,
    media_operation_id: int,
    expected_file_identity: MediaFileIdentity,
    *,
    requested_stage_key: str | None = None,
) -> StagedFileDeletionRecord:
    """Move one confirmed managed file into the operation's private staging area.

    Args:
        managed_media_paths: Paths bound to the library that owns the original file.
        original_relative_key: Root-relative key of the managed file to delete.
        media_operation_id: Positive identifier owning the deletion operation.
        expected_file_identity: File identity that must still match before deletion.
        requested_stage_key: Optional preallocated file deletion stage key.

    Returns:
        Record identifying the staged file deletion for later restore or purge.
    """
    validate_operation_id(media_operation_id)
    original_file_path = managed_media_paths.resolve_managed_file_path(original_relative_key)
    deletion_stage_key = (
        requested_stage_key or (OPERATION_STAGE_RELATIVE_PATH / str(media_operation_id) / f"delete-{uuid.uuid4().hex}.part").as_posix()
    )
    staged_file_path = managed_media_paths.resolve_operation_stage_path(deletion_stage_key)
    if staged_file_path.parent.name != str(media_operation_id) or not staged_file_path.name.endswith(".part"):
        raise ValueError("File deletion stage belongs to another operation")
    managed_media_paths.ensure_media_directory(staged_file_path.parent)

    move_owned_file(
        original_file_path,
        staged_file_path,
        expected_file_identity,
        source_mismatch_message="Managed file identity changed before delete",
    )
    return StagedFileDeletionRecord(
        original_relative_key,
        deletion_stage_key,
        expected_file_identity,
    )


def restore_staged_file(
    managed_media_paths: ManagedMediaPaths,
    staged_file_key: str,
    original_relative_key: str,
    expected_file_identity: MediaFileIdentity,
) -> None:
    """Restore one staged managed file without replacing an existing file.

    Args:
        managed_media_paths: Library paths for the staged file and original destination.
        staged_file_key: Operation-owned file stage key to restore.
        original_relative_key: Root-relative key for the original managed file.
        expected_file_identity: File identity required for the staged file.
    """
    staged_file_path = managed_media_paths.resolve_operation_stage_path(staged_file_key)
    original_file_path = managed_media_paths.resolve_managed_file_path(original_relative_key)
    assert_file_destination_available(original_file_path)
    managed_media_paths.ensure_media_directory(original_file_path.parent)
    move_owned_file(staged_file_path, original_file_path, expected_file_identity)


def remove_staged_file(
    managed_media_paths: ManagedMediaPaths,
    staged_file_key: str,
    original_relative_key: str,
    expected_file_identity: MediaFileIdentity,
) -> int:
    """Purge the staged file and prune empty directories at its original location.

    Args:
        managed_media_paths: Library paths that delimit cleanup at the original location.
        staged_file_key: Operation-owned file stage key to purge.
        original_relative_key: Root-relative key of the deleted managed file.
        expected_file_identity: File identity required before unlinking the stage.

    Returns:
        Byte count removed from the operation stage.
    """
    staged_file_path = managed_media_paths.resolve_operation_stage_path(staged_file_key)
    delete_owned_file(staged_file_path, expected_file_identity)
    original_file_path = managed_media_paths.resolve_managed_file_path(original_relative_key)
    managed_media_paths.remove_empty_parent_directories(original_file_path.parent, is_operation_stage=False)
    return expected_file_identity.media_size_bytes


def has_staged_file(managed_media_paths: ManagedMediaPaths, staged_file_key: str) -> bool:
    """Check a persisted operation-owned file stage without following links.

    Args:
        managed_media_paths: Library paths used to resolve the persisted staging key.
        staged_file_key: Operation-owned staging file key to inspect.

    Returns:
        True when the stage exists as an owned regular file.
    """
    staged_file_path = managed_media_paths.resolve_operation_stage_path(staged_file_key)
    try:
        read_media_file_identity(staged_file_path, is_single_link_required=True)
    except FileNotFoundError:
        return False
    return True


def _restore_staged_asset_directory(
    managed_media_paths: ManagedMediaPaths,
    staged_asset_path: Path,
    asset_media_type: AssetMediaType,
    media_asset_name: str,
    expected_file_entry_map: Mapping[str, MediaFileIdentity],
    expected_directory_identity: MediaDirectoryIdentity,
) -> None:
    """Restore a complete staged Asset directory to its original managed location.

    Args:
        managed_media_paths: Library paths used to reconstruct the registered destination.
        staged_asset_path: Verified operation-owned directory to restore.
        asset_media_type: Media type of the target Asset directory.
        media_asset_name: Registered directory name for the target Asset.
        expected_file_entry_map: Exact filename-to-identity manifest for the directory.
        expected_directory_identity: Directory identity required throughout the move.
    """
    original_asset_path = managed_media_paths.resolve_asset_directory(asset_media_type, media_asset_name)
    if original_asset_path.exists():
        validate_media_directory(original_asset_path)
        raise FileExistsError(original_asset_path.name)
    managed_media_paths.ensure_media_directory(original_asset_path.parent)
    rename_directory_verified(
        staged_asset_path,
        original_asset_path,
        expected_directory_identity,
        expected_file_entry_map,
    )
