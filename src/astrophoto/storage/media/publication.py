"""Publish verified media files and complete asset directories without replacement."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ...core.filesystem.paths import resolve_checked_path, validate_storage_filename
from ...domain.assets import AssetMediaType
from .directories import remove_verified_stage_directory, rename_directory_verified
from .identity import (
    MediaDirectoryIdentity,
    MediaFileIdentity,
    MediaManifestSnapshot,
    assert_directory_identity,
    list_directory_entries,
    move_owned_file,
    read_media_directory_identity,
    read_regular_file_stat,
    verify_directory_manifest,
)
from .paths import ManagedMediaPaths, validate_media_directory, validate_operation_id, validate_operation_item_index
from .staging import StagedMediaFile


@dataclass(frozen=True, slots=True)
class PublishedMediaFile:
    """Record one managed media file published from an operation stage."""

    published_relative_key: str
    stored_media_filename: str
    published_size_bytes: int
    published_file_fingerprint: dict[str, int]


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
    source_stage_key: str
    asset_media_type: AssetMediaType
    media_asset_name: str
    published_file_entries: MediaManifestSnapshot
    published_directory_identity: MediaDirectoryIdentity


def publish_staged_file(
    managed_media_files: ManagedMediaPaths,
    staged_media_file: StagedMediaFile,
    *,
    asset_media_type: AssetMediaType,
    media_asset_name: str,
    stored_media_filename: str,
    should_create_asset_directory: bool = False,
) -> PublishedMediaFile:
    """Publish one verified stage file atomically without replacing existing files.

    Args:
        managed_media_files: Managed media paths for the verified storage root.
        staged_media_file: Operation-owned file stage to publish.
        asset_media_type: Media type of the target asset directory.
        media_asset_name: Registered target asset directory name.
        stored_media_filename: Validated filename in the target asset directory.
        should_create_asset_directory: Whether to create the missing asset directory.

    Returns:
        Record identifying the published managed file.
    """
    stage_source_path = managed_media_files.resolve_operation_stage_path(staged_media_file.storage_relative_key)
    asset_destination_directory = managed_media_files.resolve_asset_directory(asset_media_type, media_asset_name)
    asset_destination_path = asset_destination_directory / validate_storage_filename(stored_media_filename)
    if should_create_asset_directory:
        managed_media_files.ensure_media_directory(asset_destination_directory)
    else:
        validate_media_directory(asset_destination_directory)
    if asset_destination_path.exists():
        read_regular_file_stat(asset_destination_path, is_single_link_required=True)
        raise FileExistsError(asset_destination_path.name)
    final_file_identity = MediaFileIdentity.decode_file_identity(staged_media_file.staged_file_fingerprint)
    if final_file_identity.media_size_bytes != staged_media_file.media_size_bytes:
        raise ValueError("Staged size changed before publication")
    move_owned_file(stage_source_path, asset_destination_path, final_file_identity)
    return PublishedMediaFile(
        managed_media_files.build_storage_relative_key(asset_destination_path),
        asset_destination_path.name,
        final_file_identity.media_size_bytes,
        final_file_identity.encode_file_identity(),
    )


def create_asset_stage(
    managed_media_files: ManagedMediaPaths,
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
        managed_media_files: Managed media paths for the verified storage root.
        media_operation_id: Positive identifier owning the operation stage.
        asset_unit_index: Non-negative unit index within the operation.
        asset_media_type: Media type of the Asset being staged.
        media_asset_name: Validated Asset directory name.
        requested_stage_key: Optional preallocated operation stage key.
        is_parent_ready: Whether the operation staging parent already exists.

    Returns:
        Empty staged Asset directory with its persisted identity.
    """
    validate_storage_filename(media_asset_name)
    if requested_stage_key is not None:
        validate_operation_id(media_operation_id)
        validate_operation_item_index(asset_unit_index)
    resolved_stage_key = requested_stage_key or managed_media_files.allocate_asset_stage_key(media_operation_id, asset_unit_index)
    staged_directory_path = managed_media_files.resolve_asset_stage_path(resolved_stage_key)
    if staged_directory_path.parent.name != str(media_operation_id) or not staged_directory_path.name.startswith(
        f"asset-{asset_unit_index}-"
    ):
        raise ValueError("Asset stage belongs to another operation item")
    if not is_parent_ready:
        managed_media_files.ensure_media_directory(staged_directory_path.parent)
    staged_directory_path.mkdir()
    created_directory_identity = read_media_directory_identity(staged_directory_path)
    return StagedAssetDirectoryRecord(
        resolved_stage_key,
        asset_media_type,
        media_asset_name,
        (),
        created_directory_identity,
    )


def add_staged_file(
    managed_media_files: ManagedMediaPaths,
    asset_directory_stage: StagedAssetDirectoryRecord,
    staged_media_file: StagedMediaFile,
    stored_media_filename: str,
) -> StagedAssetDirectoryRecord:
    """Add one verified stage file to an unpublished Asset directory.

    Args:
        managed_media_files: Managed media paths for the verified storage root.
        asset_directory_stage: Operation-owned staged Asset directory receiving the file.
        staged_media_file: Verified operation stage file to move into the directory.
        stored_media_filename: Validated filename within the staged directory.

    Returns:
        Updated staged Asset directory manifest.
    """
    staged_directory_path = managed_media_files.resolve_asset_stage_path(asset_directory_stage.directory_stage_key)
    assert_directory_identity(staged_directory_path, asset_directory_stage.stage_directory_identity)
    # The complete directory manifest is checked before atomic publication.
    stage_source_path = managed_media_files.resolve_operation_stage_path(staged_media_file.storage_relative_key)
    moved_file_identity = MediaFileIdentity.decode_file_identity(staged_media_file.staged_file_fingerprint)
    staged_entry_path = resolve_checked_path(staged_directory_path / validate_storage_filename(stored_media_filename))
    if staged_entry_path.exists():
        read_regular_file_stat(staged_entry_path, is_single_link_required=True)
        raise FileExistsError(staged_entry_path.name)
    current_file_entries = dict(asset_directory_stage.staged_file_entries)
    if any(existing_media_filename.casefold() == staged_entry_path.name.casefold() for existing_media_filename in current_file_entries):
        raise FileExistsError(staged_entry_path.name)
    move_owned_file(stage_source_path, staged_entry_path, moved_file_identity)
    current_file_entries[staged_entry_path.name] = moved_file_identity
    return StagedAssetDirectoryRecord(
        asset_directory_stage.directory_stage_key,
        asset_directory_stage.asset_media_type,
        asset_directory_stage.media_asset_name,
        tuple(sorted(current_file_entries.items())),
        asset_directory_stage.stage_directory_identity,
    )


def publish_asset_stage(
    managed_media_files: ManagedMediaPaths,
    asset_directory_stage: StagedAssetDirectoryRecord,
    expected_file_entry_map: Mapping[str, MediaFileIdentity],
    *,
    is_parent_ready: bool = False,
) -> PublishedAssetDirectoryRecord:
    """Publish one complete verified Asset directory without overwriting another.

    Args:
        managed_media_files: Managed media paths for the verified storage root.
        asset_directory_stage: Complete operation-owned staged Asset directory.
        expected_file_entry_map: Expected filename-to-identity manifest for the directory.
        is_parent_ready: Whether the Asset parent directory already exists.

    Returns:
        Record identifying the published managed Asset directory.
    """
    stage_source_path = managed_media_files.resolve_asset_stage_path(asset_directory_stage.directory_stage_key)
    if dict(asset_directory_stage.staged_file_entries) != expected_file_entry_map:
        raise ValueError("Asset stage manifest changed")
    asset_destination_path = managed_media_files.resolve_asset_directory(
        asset_directory_stage.asset_media_type,
        asset_directory_stage.media_asset_name,
    )
    if not is_parent_ready:
        managed_media_files.ensure_media_directory(asset_destination_path.parent)
    if asset_destination_path.exists():
        validate_media_directory(asset_destination_path)
        raise FileExistsError(asset_destination_path.name)
    rename_directory_verified(
        stage_source_path,
        asset_destination_path,
        asset_directory_stage.stage_directory_identity,
        expected_file_entry_map,
    )
    return PublishedAssetDirectoryRecord(
        managed_media_files.build_storage_relative_key(asset_destination_path),
        asset_directory_stage.directory_stage_key,
        asset_directory_stage.asset_media_type,
        asset_directory_stage.media_asset_name,
        asset_directory_stage.staged_file_entries,
        asset_directory_stage.stage_directory_identity,
    )


def remove_asset_stage(
    managed_media_files: ManagedMediaPaths,
    asset_directory_stage: StagedAssetDirectoryRecord,
    expected_file_entry_map: Mapping[str, MediaFileIdentity],
) -> int:
    """Remove one complete unpublished Asset directory after exact verification.

    Args:
        managed_media_files: Managed media paths for the verified storage root.
        asset_directory_stage: Operation-owned staged Asset directory to remove.
        expected_file_entry_map: Exact filename-to-identity manifest for the directory.

    Returns:
        Total byte count released from the staged directory.
    """
    staged_directory_path = managed_media_files.resolve_asset_stage_path(asset_directory_stage.directory_stage_key)
    verify_directory_manifest(
        staged_directory_path,
        expected_file_entry_map,
        expected_directory_identity=asset_directory_stage.stage_directory_identity,
    )
    return remove_verified_stage_directory(managed_media_files, staged_directory_path, expected_file_entry_map)


def remove_interrupted_asset_stage(
    managed_media_files: ManagedMediaPaths,
    staged_asset_key: str,
    expected_file_entry_map: Mapping[str, MediaFileIdentity],
    *,
    expected_directory_identity: MediaDirectoryIdentity | None,
) -> int:
    """Remove only planned, identity-verified files from an interrupted Asset stage.

    Args:
        managed_media_files: Managed media paths for the verified storage root.
        staged_asset_key: Persisted operation-owned Asset directory stage key.
        expected_file_entry_map: Planned filename-to-identity manifest for the stage.
        expected_directory_identity: Persisted stage identity, or None when not recorded.

    Returns:
        Total byte count released from the staged directory.
    """
    staged_directory_path = managed_media_files.resolve_asset_stage_path(staged_asset_key)
    if expected_directory_identity is None:
        observed_directory_entries = list_directory_entries(staged_directory_path)
        if observed_directory_entries:
            raise ValueError("Unidentified Asset stage is not empty")
        staged_directory_path.rmdir()
        managed_media_files.remove_empty_parent_directories(staged_directory_path.parent, is_operation_stage=True)
        return 0
    observed_file_entries = dict(
        list_directory_entries(
            staged_directory_path,
            expected_directory_identity=expected_directory_identity,
        )
    )
    if not observed_file_entries.keys() <= expected_file_entry_map.keys() or any(
        observed_file_entries[stored_media_filename] != expected_file_entry_map[stored_media_filename]
        for stored_media_filename in observed_file_entries
    ):
        raise ValueError("Unpublished Asset stage contains an unknown file")
    return remove_verified_stage_directory(managed_media_files, staged_directory_path, observed_file_entries)
