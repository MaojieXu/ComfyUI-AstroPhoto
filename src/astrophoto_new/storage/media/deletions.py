"""Stage, restore or purge registered assets and individual files."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from ...core.files import rename_noreplace, retry_file_operation
from ...core.paths import checked_path, validate_filename
from ...domain.assets import AssetMediaType
from .directories import rename_directory_verified
from .identity import (
    DirectoryIdentity,
    FileIdentity,
    FileManifest,
    assert_directory_identity,
    assert_identity,
    directory_identity,
    file_identity,
    list_directory_entries,
    regular_file,
    unlink_owned_file,
    verify_manifest,
)
from .paths import ManagedMediaFiles, check_directory, key_parts, validate_operation_id


@dataclass(frozen=True, slots=True)
class StagedDeletion:
    original_key: str
    staged_key: str
    identity: FileIdentity


@dataclass(frozen=True, slots=True)
class StagedAssetRemoval:
    original_key: str
    staged_key: str
    media_type: AssetMediaType
    asset_name: str
    entries: FileManifest
    directory_identity: DirectoryIdentity


def stage_asset_removal(
    paths: ManagedMediaFiles,
    media_type: AssetMediaType,
    asset_name: str,
    operation_id: int,
    expected_entries: Mapping[str, FileIdentity],
    *,
    staged_key: str | None = None,
    expected_directory_identity: DirectoryIdentity | None = None,
) -> StagedAssetRemoval:
    validate_operation_id(operation_id)
    original = paths.asset_directory(media_type, asset_name)
    verify_manifest(original, expected_entries)
    identity = directory_identity(original)
    if expected_directory_identity is not None and identity != expected_directory_identity:
        raise ValueError("Asset directory identity changed before removal")
    stage_key = staged_key or paths.new_asset_removal_stage_key(operation_id)
    parts = key_parts(stage_key)
    if int(parts[3]) != operation_id or not parts[4].startswith("remove-asset-"):
        raise ValueError("Asset removal stage belongs to another operation")
    staged = paths.asset_stage_path(stage_key)
    paths.ensure_directory(staged.parent)
    rename_directory_verified(original, staged, identity, expected_entries)
    return StagedAssetRemoval(
        paths.relative_key(original),
        stage_key,
        media_type,
        asset_name,
        tuple(sorted(expected_entries.items())),
        identity,
    )


def recover_asset_removal(
    paths: ManagedMediaFiles,
    staged_key: str,
    media_type: AssetMediaType,
    asset_name: str,
    expected_entries: Mapping[str, FileIdentity],
    *,
    restore: bool,
) -> int:
    """Restore or purge only a persisted removal stage with the exact recorded manifest."""
    staged = paths.asset_stage_path(staged_key)
    identity = directory_identity(staged)
    if restore:
        verify_manifest(staged, expected_entries)
    else:
        remaining = dict(list_directory_entries(staged))
        if any(expected_entries.get(name) != value for name, value in remaining.items()):
            raise ValueError("Asset cleanup manifest changed")
        expected_entries = remaining
    original = paths.asset_directory(media_type, asset_name)
    if restore:
        if original.exists():
            check_directory(original)
            raise FileExistsError(original.name)
        paths.ensure_directory(original.parent)
        rename_directory_verified(staged, original, identity, expected_entries)
        return 0

    total = 0
    for name, expected in expected_entries.items():
        path = checked_path(staged / validate_filename(name))
        assert_identity(path, expected)
        total += expected.size_bytes
        unlink_owned_file(path)
    staged.rmdir()
    paths.remove_empty_operation_directories(staged.parent)
    return total


def asset_directory_stage_exists(paths: ManagedMediaFiles, staged_key: str) -> bool:
    """Check a persisted operation-owned Asset directory stage without following links."""
    staged = paths.asset_stage_path(staged_key)
    try:
        staged.lstat()
    except FileNotFoundError:
        return False
    try:
        directory_identity(staged)
    except FileNotFoundError:
        return False
    return True


def restore_asset_removal(paths: ManagedMediaFiles, removal: StagedAssetRemoval) -> None:
    staged = paths.asset_stage_path(removal.staged_key)
    assert_directory_identity(staged, removal.directory_identity)
    verify_manifest(staged, dict(removal.entries))
    original = paths.asset_directory(removal.media_type, removal.asset_name)
    if original.exists():
        check_directory(original)
        raise FileExistsError(original.name)
    paths.ensure_directory(original.parent)
    rename_directory_verified(staged, original, removal.directory_identity, dict(removal.entries))


def purge_asset_removal(paths: ManagedMediaFiles, removal: StagedAssetRemoval) -> int:
    staged = paths.asset_stage_path(removal.staged_key)
    assert_directory_identity(staged, removal.directory_identity)
    verify_manifest(staged, dict(removal.entries))
    total = 0
    for name, identity in removal.entries:
        path = checked_path(staged / validate_filename(name))
        assert_identity(path, identity)
        total += identity.size_bytes
        unlink_owned_file(path)
    staged.rmdir()
    paths.remove_empty_operation_directories(staged.parent)
    return total


def stage_delete(
    paths: ManagedMediaFiles,
    relative_key: str,
    operation_id: int,
    expected_identity: FileIdentity,
    *,
    staged_key: str | None = None,
) -> StagedDeletion:
    """Move one confirmed managed file into this operation's private staging area."""
    validate_operation_id(operation_id)
    original = paths.managed_path(relative_key)
    stage_key = (
        staged_key or (Path("runtime") / "staging" / "operations" / str(operation_id) / f"delete-{uuid.uuid4().hex}.part").as_posix()
    )
    parts = key_parts(stage_key)
    if int(parts[3]) != operation_id or not parts[4].endswith(".part"):
        raise ValueError("File deletion stage belongs to another operation")
    staged = paths.staging_path(stage_key)
    paths.ensure_directory(staged.parent)

    def move_confirmed_file() -> None:
        # A sharing violation gives another process time to replace the original.
        if file_identity(original, single_link=True) != expected_identity:
            raise ValueError("Managed file identity changed before delete")
        rename_noreplace(original, staged)

    retry_file_operation(move_confirmed_file)
    assert_identity(staged, expected_identity)
    return StagedDeletion(relative_key, stage_key, expected_identity)


def recover_file_deletion(
    paths: ManagedMediaFiles,
    staged_key: str,
    relative_key: str,
    expected_identity: FileIdentity,
    *,
    restore: bool,
) -> int:
    """Restore or purge only a persisted deletion stage with the recorded file identity."""
    staged = paths.staging_path(staged_key)
    assert_identity(staged, expected_identity)
    original = paths.managed_path(relative_key)
    if restore:
        if original.exists():
            regular_file(original, single_link=True)
            raise FileExistsError(original.name)
        paths.ensure_directory(original.parent)
        retry_file_operation(lambda: rename_noreplace(staged, original))
        return 0
    unlink_owned_file(staged)
    paths.remove_empty_asset_directories(original.parent)
    return expected_identity.size_bytes


def staged_file_exists(paths: ManagedMediaFiles, staged_key: str) -> bool:
    """Check a persisted operation-owned file stage without following links."""
    staged = paths.staging_path(staged_key)
    try:
        file_identity(staged, single_link=True)
    except FileNotFoundError:
        return False
    return True


def restore_delete(paths: ManagedMediaFiles, deletion: StagedDeletion) -> None:
    staged = paths.staging_path(deletion.staged_key)
    assert_identity(staged, deletion.identity)
    original = paths.managed_path(deletion.original_key)
    if original.exists():
        regular_file(original, single_link=True)
        raise FileExistsError(original.name)
    paths.ensure_directory(original.parent)
    retry_file_operation(lambda: rename_noreplace(staged, original))


def purge_delete(paths: ManagedMediaFiles, deletion: StagedDeletion) -> int:
    staged = paths.staging_path(deletion.staged_key)
    assert_identity(staged, deletion.identity)
    size = deletion.identity.size_bytes
    unlink_owned_file(staged)
    paths.remove_empty_asset_directories(paths.managed_path(deletion.original_key).parent)
    return size
