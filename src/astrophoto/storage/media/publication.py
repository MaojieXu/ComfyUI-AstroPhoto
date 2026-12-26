"""Publish verified media files and complete asset directories without replacement."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ...core.filesystem.paths import validate_storage_filename
from ...domain.assets import AssetMediaType
from .directories import remove_complete_stage_directory, remove_remaining_stage_directory, rename_directory_verified
from .identity import (
    MediaDirectoryIdentity,
    MediaFileIdentity,
    MediaManifestSnapshot,
    assert_file_destination_available,
    move_owned_file,
    read_media_directory_identity,
)
from .paths import ManagedMediaPaths, validate_media_directory, validate_operation_id, validate_operation_item_index
from .staging import StagedMediaFile


@dataclass(frozen=True, slots=True)
class PublishedMediaFile:
    """Record one managed media file published from an operation stage."""

    published_relative_key: str
    stored_media_filename: str
    published_file_identity: MediaFileIdentity


@dataclass(frozen=True, slots=True)
class StagedAssetDirectoryRecord:
    """Describe an unpublished asset directory owned by one operation."""

    directory_stage_key: str
    asset_media_type: AssetMediaType
    media_asset_name: str
    staged_file_entries: MediaManifestSnapshot
    stage_directory_identity: MediaDirectoryIdentity


@dataclass(frozen=True, slots=True)
class PublishedAssetDirectoryRecord:
    """Record one managed asset directory published as a verified unit."""

    published_relative_key: str
    asset_media_type: AssetMediaType
    media_asset_name: str
    published_directory_identity: MediaDirectoryIdentity


def publish_staged_file(
    managed_media_paths: ManagedMediaPaths,
    staged_media_file: StagedMediaFile,
    *,
    asset_media_type: AssetMediaType,
    media_asset_name: str,
    stored_media_filename: str,
    should_create_asset_directory: bool = False,
) -> PublishedMediaFile:
    """Publish one verified stage file atomically without replacing existing files.

    Args:
        managed_media_paths: Library paths for both staging and publication.
        staged_media_file: Operation-owned file stage to publish.
        asset_media_type: Media type of the target asset directory.
        media_asset_name: Registered target asset directory name.
        stored_media_filename: Validated filename in the target asset directory.
        should_create_asset_directory: Whether to create the missing asset directory.

    Returns:
        Record identifying the published managed file.
    """
    staged_file_path = managed_media_paths.resolve_operation_stage_path(staged_media_file.storage_relative_key)
    asset_destination_dir = managed_media_paths.resolve_asset_directory(asset_media_type, media_asset_name)
    destination_file_path = asset_destination_dir / validate_storage_filename(stored_media_filename)
    if should_create_asset_directory:
        managed_media_paths.ensure_media_directory(asset_destination_dir)
    else:
        validate_media_directory(asset_destination_dir)
    assert_file_destination_available(destination_file_path)
    move_owned_file(staged_file_path, destination_file_path, staged_media_file.staged_file_identity)
    return PublishedMediaFile(
        managed_media_paths.build_storage_relative_key(destination_file_path),
        destination_file_path.name,
        staged_media_file.staged_file_identity,
    )


def create_asset_stage(
    managed_media_paths: ManagedMediaPaths,
    media_operation_id: int,
    asset_unit_index: int,
    asset_media_type: AssetMediaType,
    media_asset_name: str,
    *,
    requested_stage_key: str | None = None,
    is_parent_ready: bool = False,
) -> StagedAssetDirectoryRecord:
    """Create one exclusive operation-owned directory for an Asset unit.

    Args:
        managed_media_paths: Library paths that contain the private operation stage.
        media_operation_id: Positive identifier owning the operation stage.
        asset_unit_index: Non-negative unit index within the operation.
        asset_media_type: Media type of the Asset being staged.
        media_asset_name: Validated Asset directory name.
        requested_stage_key: Optional preallocated operation stage key.
        is_parent_ready: Whether the operation staging parent already exists.

    Returns:
        Empty asset stage and the directory identity the caller can persist.
    """
    validate_storage_filename(media_asset_name)
    if requested_stage_key is not None:
        validate_operation_id(media_operation_id)
        validate_operation_item_index(asset_unit_index)
    asset_stage_key = requested_stage_key or managed_media_paths.allocate_asset_stage_key(media_operation_id, asset_unit_index)
    staged_directory_path = managed_media_paths.resolve_asset_stage_path(asset_stage_key)
    if staged_directory_path.parent.name != str(media_operation_id) or not staged_directory_path.name.startswith(
        f"asset-{asset_unit_index}-"
    ):
        raise ValueError("Asset stage belongs to another operation item")
    if not is_parent_ready:
        managed_media_paths.ensure_media_directory(staged_directory_path.parent)
    staged_directory_path.mkdir()
    created_directory_identity = read_media_directory_identity(staged_directory_path)
    return StagedAssetDirectoryRecord(
        asset_stage_key,
        asset_media_type,
        media_asset_name,
        (),
        created_directory_identity,
    )


def publish_asset_stage(
    managed_media_paths: ManagedMediaPaths,
    asset_directory_stage: StagedAssetDirectoryRecord,
    expected_file_entry_map: Mapping[str, MediaFileIdentity],
    *,
    is_parent_ready: bool = False,
) -> PublishedAssetDirectoryRecord:
    """Publish one complete verified Asset directory without overwriting another.

    Args:
        managed_media_paths: Library paths for both staging and publication.
        asset_directory_stage: Complete operation-owned staged Asset directory.
        expected_file_entry_map: Expected filename-to-identity manifest for the directory.
        is_parent_ready: Whether the Asset parent directory already exists.

    Returns:
        Record identifying the published managed Asset directory.
    """
    staged_asset_dir = managed_media_paths.resolve_asset_stage_path(asset_directory_stage.directory_stage_key)
    if dict(asset_directory_stage.staged_file_entries) != expected_file_entry_map:
        raise ValueError("Asset stage manifest changed")
    destination_asset_dir = managed_media_paths.resolve_asset_directory(
        asset_directory_stage.asset_media_type,
        asset_directory_stage.media_asset_name,
    )
    if not is_parent_ready:
        managed_media_paths.ensure_media_directory(destination_asset_dir.parent)
    if destination_asset_dir.exists():
        validate_media_directory(destination_asset_dir)
        raise FileExistsError(destination_asset_dir.name)
    rename_directory_verified(
        staged_asset_dir,
        destination_asset_dir,
        asset_directory_stage.stage_directory_identity,
        expected_file_entry_map,
    )
    return PublishedAssetDirectoryRecord(
        managed_media_paths.build_storage_relative_key(destination_asset_dir),
        asset_directory_stage.asset_media_type,
        asset_directory_stage.media_asset_name,
        asset_directory_stage.stage_directory_identity,
    )


def remove_asset_stage(
    managed_media_paths: ManagedMediaPaths,
    asset_directory_stage: StagedAssetDirectoryRecord,
    expected_file_entry_map: Mapping[str, MediaFileIdentity],
) -> int:
    """Remove one complete unpublished Asset directory after exact verification.

    Args:
        managed_media_paths: Library paths that delimit cleanup of the private stage.
        asset_directory_stage: Operation-owned staged Asset directory to remove.
        expected_file_entry_map: Exact filename-to-identity manifest for the directory.

    Returns:
        Total byte count released from the staged directory.
    """
    staged_directory_path = managed_media_paths.resolve_asset_stage_path(asset_directory_stage.directory_stage_key)
    return remove_complete_stage_directory(
        managed_media_paths,
        staged_directory_path,
        expected_file_entry_map,
        expected_directory_identity=asset_directory_stage.stage_directory_identity,
    )


def remove_interrupted_asset_stage(
    managed_media_paths: ManagedMediaPaths,
    staged_asset_key: str,
    expected_file_entry_map: Mapping[str, MediaFileIdentity],
    *,
    expected_directory_identity: MediaDirectoryIdentity | None,
) -> int:
    """Remove only planned, identity-verified files from an interrupted Asset stage.

    Args:
        managed_media_paths: Library paths used to resolve the persisted operation stage.
        staged_asset_key: Persisted operation-owned Asset directory stage key.
        expected_file_entry_map: Planned filename-to-identity manifest for the stage.
        expected_directory_identity: Persisted stage identity, or None when not recorded.

    Returns:
        Total byte count released from the staged directory.
    """
    staged_directory_path = managed_media_paths.resolve_asset_stage_path(staged_asset_key)
    return remove_remaining_stage_directory(
        managed_media_paths,
        staged_directory_path,
        expected_file_entry_map if expected_directory_identity is not None else {},
        expected_directory_identity=expected_directory_identity,
        manifest_mismatch_message=(
            "Unpublished Asset stage contains an unknown file"
            if expected_directory_identity is not None
            else "Unidentified Asset stage is not empty"
        ),
    )
