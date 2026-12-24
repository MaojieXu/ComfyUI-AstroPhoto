"""Publish verified files and whole asset directories without overwriting existing entries."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ...core.filesystem.paths import resolve_checked_path, validate_storage_filename
from ...domain.assets import AssetMediaType
from .directories import rename_directory_verified
from .identity import (
    DirectoryIdentity,
    FileIdentity,
    FileManifest,
    assert_directory_identity,
    directory_identity,
    list_directory_entries,
    move_owned_file,
    regular_file,
    unlink_owned_file,
    verify_manifest,
)
from .paths import ManagedMediaFiles, check_directory, key_parts, validate_index, validate_operation_id
from .staging import StagedFile


@dataclass(frozen=True, slots=True)
class PublishedFile:
    relative_key: str
    stored_filename: str
    size_bytes: int
    fingerprint: dict[str, int]


@dataclass(frozen=True, slots=True)
class AssetDirectoryStage:
    stage_key: str
    media_type: AssetMediaType
    asset_name: str
    entries: FileManifest
    directory_identity: DirectoryIdentity


@dataclass(frozen=True, slots=True)
class PublishedAssetDirectory:
    relative_key: str
    stage_key: str
    media_type: AssetMediaType
    asset_name: str
    entries: FileManifest
    directory_identity: DirectoryIdentity


def publish(
    paths: ManagedMediaFiles,
    staged: StagedFile,
    *,
    media_type: AssetMediaType,
    asset_name: str,
    stored_filename: str,
    create_asset_directory: bool = False,
) -> PublishedFile:
    """Atomically publish a verified stage file without replacing an existing asset."""
    source = paths.staging_path(staged.relative_key)
    destination = paths.asset_directory(media_type, asset_name) / validate_storage_filename(stored_filename)
    if create_asset_directory:
        paths.ensure_directory(destination.parent)
    else:
        check_directory(destination.parent)
    if destination.exists():
        regular_file(destination, single_link=True)
        raise FileExistsError(destination.name)
    final_identity = FileIdentity(**staged.fingerprint)
    if final_identity.size_bytes != staged.size_bytes:
        raise ValueError("Staged size changed before publication")
    move_owned_file(source, destination, final_identity)
    return PublishedFile(
        paths.relative_key(destination),
        destination.name,
        final_identity.size_bytes,
        final_identity.as_json(),
    )


def create_asset_stage(
    paths: ManagedMediaFiles,
    operation_id: int,
    unit_index: int,
    media_type: AssetMediaType,
    asset_name: str,
    *,
    stage_key: str | None = None,
    parent_ready: bool = False,
) -> AssetDirectoryStage:
    validate_operation_id(operation_id)
    validate_index(unit_index)
    validate_storage_filename(asset_name)
    if not parent_ready:
        paths.ensure_directory(paths.root_path("runtime", "staging", "operations", str(operation_id)))
    stage_key = stage_key or paths.new_asset_stage_key(operation_id, unit_index)
    parts = key_parts(stage_key)
    if (
        len(parts) != 5
        or parts[:3] != ("runtime", "staging", "operations")
        or parts[3] != str(operation_id)
        or not parts[4].startswith(f"asset-{unit_index}-")
    ):
        raise ValueError("Asset stage belongs to another operation item")
    directory = paths.asset_stage_path(stage_key)
    directory.mkdir()
    identity = directory_identity(directory)
    return AssetDirectoryStage(stage_key, media_type, asset_name, (), identity)


def add_staged_file(
    paths: ManagedMediaFiles,
    stage: AssetDirectoryStage,
    staged: StagedFile,
    stored_filename: str,
) -> AssetDirectoryStage:
    directory = paths.asset_stage_path(stage.stage_key)
    assert_directory_identity(directory, stage.directory_identity)
    # The complete directory manifest is checked before atomic publication.
    source = paths.staging_path(staged.relative_key)
    identity = FileIdentity(**staged.fingerprint)
    target = resolve_checked_path(directory / validate_storage_filename(stored_filename))
    if target.exists():
        regular_file(target, single_link=True)
        raise FileExistsError(target.name)
    entries = dict(stage.entries)
    if any(name.casefold() == target.name.casefold() for name in entries):
        raise FileExistsError(target.name)
    move_owned_file(source, target, identity)
    entries[target.name] = identity
    return AssetDirectoryStage(
        stage.stage_key, stage.media_type, stage.asset_name, tuple(sorted(entries.items())), stage.directory_identity
    )


def verify_asset_stage(
    paths: ManagedMediaFiles,
    stage: AssetDirectoryStage,
    expected_entries: Mapping[str, FileIdentity],
) -> AssetDirectoryStage:
    directory = paths.asset_stage_path(stage.stage_key)
    verify_manifest(directory, expected_entries, expected_identity=stage.directory_identity)
    manifest = tuple(sorted(expected_entries.items()))
    if dict(stage.entries) != dict(manifest):
        raise ValueError("Asset stage manifest changed")
    return AssetDirectoryStage(stage.stage_key, stage.media_type, stage.asset_name, manifest, stage.directory_identity)


def publish_asset_stage(
    paths: ManagedMediaFiles,
    stage: AssetDirectoryStage,
    expected_entries: Mapping[str, FileIdentity],
    *,
    parent_ready: bool = False,
) -> PublishedAssetDirectory:
    source = paths.asset_stage_path(stage.stage_key)
    if dict(stage.entries) != expected_entries:
        raise ValueError("Asset stage manifest changed")
    destination = paths.asset_directory(stage.media_type, stage.asset_name)
    if not parent_ready:
        paths.ensure_directory(destination.parent)
    if destination.exists():
        check_directory(destination)
        raise FileExistsError(destination.name)
    rename_directory_verified(source, destination, stage.directory_identity, expected_entries)
    return PublishedAssetDirectory(
        paths.relative_key(destination),
        stage.stage_key,
        stage.media_type,
        stage.asset_name,
        stage.entries,
        stage.directory_identity,
    )


def discard_asset_stage(
    paths: ManagedMediaFiles,
    stage: AssetDirectoryStage,
    expected_entries: Mapping[str, FileIdentity],
) -> int:
    """Remove an unpublished operation-owned directory only after exact manifest verification."""
    directory = paths.asset_stage_path(stage.stage_key)
    verify_manifest(directory, expected_entries, expected_identity=stage.directory_identity)
    total = 0
    for name, identity in expected_entries.items():
        path = resolve_checked_path(directory / validate_storage_filename(name))
        total += identity.size_bytes
        unlink_owned_file(path, identity)
    directory.rmdir()
    paths.remove_empty_operation_directories(directory.parent)
    return total


def discard_interrupted_asset_stage(
    paths: ManagedMediaFiles,
    stage_key: str,
    expected_entries: Mapping[str, FileIdentity],
    *,
    directory_identity: DirectoryIdentity | None,
) -> int:
    """Remove only planned, identity-verified files in an unpublished operation stage."""
    directory = paths.asset_stage_path(stage_key)
    if directory_identity is None:
        check_directory(directory)
        actual = list_directory_entries(directory)
        if actual:
            raise ValueError("Unidentified Asset stage is not empty")
        directory.rmdir()
        paths.remove_empty_operation_directories(directory.parent)
        return 0
    assert_directory_identity(directory, directory_identity)
    actual = dict(list_directory_entries(directory))
    if not actual.keys() <= expected_entries.keys() or any(actual[name] != expected_entries[name] for name in actual):
        raise ValueError("Unpublished Asset stage contains an unknown file")
    total = 0
    for name, identity in actual.items():
        path = resolve_checked_path(directory / validate_storage_filename(name))
        total += identity.size_bytes
        unlink_owned_file(path, identity)
    directory.rmdir()
    paths.remove_empty_operation_directories(directory.parent)
    return total


def restore_published_asset(paths: ManagedMediaFiles, published: PublishedAssetDirectory) -> None:
    source = paths.asset_directory(published.media_type, published.asset_name)
    destination = paths.asset_stage_path(published.stage_key)
    if destination.exists():
        check_directory(destination)
        raise FileExistsError(destination.name)
    paths.ensure_directory(destination.parent)
    rename_directory_verified(source, destination, published.directory_identity, dict(published.entries))
