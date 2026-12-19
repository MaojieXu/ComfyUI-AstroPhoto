"""Publish verified files and whole asset directories without overwriting existing entries."""

from __future__ import annotations

from dataclasses import dataclass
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
from .paths import ManagedMediaFiles, check_directory, key_parts, validate_index, validate_operation_id
from .staging import StagedFile


@dataclass(frozen=True, slots=True)
class PublishedFile:
    relative_key: str
    stored_filename: str
    size_bytes: int
    sha256: str
    fingerprint: dict[str, int | str]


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
    destination = paths.asset_directory(media_type, asset_name) / validate_filename(stored_filename)
    if create_asset_directory:
        paths.ensure_directory(destination.parent)
    else:
        check_directory(destination.parent)
    if destination.exists():
        regular_file(destination, single_link=True)
        raise FileExistsError(destination.name)
    source_identity = file_identity(source, single_link=True)
    if source_identity.size_bytes != staged.size_bytes or source_identity.sha256 != staged.sha256:
        raise ValueError("Staged content changed before publication")
    retry_file_operation(lambda: rename_noreplace(source, destination))
    final_identity = file_identity(destination, single_link=True)
    if final_identity.size_bytes != staged.size_bytes or final_identity.sha256 != staged.sha256:
        raise OSError("Published file differs from staged content")
    return PublishedFile(
        paths.relative_key(destination),
        destination.name,
        final_identity.size_bytes,
        final_identity.sha256,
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
) -> AssetDirectoryStage:
    validate_operation_id(operation_id)
    validate_index(unit_index)
    validate_filename(asset_name)
    parent = paths.root_path("runtime", "staging", "operations", str(operation_id))
    paths.ensure_directory(parent)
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
    assert_identity(source, FileIdentity(**staged.fingerprint))
    target = checked_path(directory / validate_filename(stored_filename))
    if target.exists():
        regular_file(target, single_link=True)
        raise FileExistsError(target.name)
    retry_file_operation(lambda: rename_noreplace(source, target))
    identity = file_identity(target, single_link=True)
    entries = dict(stage.entries)
    if any(name.casefold() == target.name.casefold() for name in entries):
        # Restore into the original operation stage if the newly chosen name raced.
        retry_file_operation(lambda: rename_noreplace(target, source))
        raise FileExistsError(target.name)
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
    assert_directory_identity(directory, stage.directory_identity)
    verify_manifest(directory, expected_entries)
    manifest = tuple(sorted(expected_entries.items()))
    if dict(stage.entries) != dict(manifest):
        raise ValueError("Asset stage manifest changed")
    return AssetDirectoryStage(stage.stage_key, stage.media_type, stage.asset_name, manifest, stage.directory_identity)


def publish_asset_stage(
    paths: ManagedMediaFiles,
    stage: AssetDirectoryStage,
    expected_entries: Mapping[str, FileIdentity],
) -> PublishedAssetDirectory:
    verified = verify_asset_stage(paths, stage, expected_entries)
    source = paths.asset_stage_path(verified.stage_key)
    destination = paths.asset_directory(verified.media_type, verified.asset_name)
    paths.ensure_directory(destination.parent)
    if destination.exists():
        check_directory(destination)
        raise FileExistsError(destination.name)
    rename_directory_verified(source, destination, verified.directory_identity, expected_entries)
    return PublishedAssetDirectory(
        paths.relative_key(destination),
        verified.stage_key,
        verified.media_type,
        verified.asset_name,
        verified.entries,
        verified.directory_identity,
    )


def discard_asset_stage(
    paths: ManagedMediaFiles,
    stage: AssetDirectoryStage,
    expected_entries: Mapping[str, FileIdentity],
) -> int:
    """Remove an unpublished operation-owned directory only after exact manifest verification."""
    directory = paths.asset_stage_path(stage.stage_key)
    assert_directory_identity(directory, stage.directory_identity)
    verify_manifest(directory, expected_entries)
    total = 0
    for name, identity in expected_entries.items():
        path = checked_path(directory / validate_filename(name))
        assert_identity(path, identity)
        total += identity.size_bytes
        unlink_owned_file(path)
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
        path = checked_path(directory / validate_filename(name))
        assert_identity(path, identity)
        total += identity.size_bytes
        unlink_owned_file(path)
    directory.rmdir()
    paths.remove_empty_operation_directories(directory.parent)
    return total


def restore_published_asset(paths: ManagedMediaFiles, published: PublishedAssetDirectory) -> None:
    source = paths.asset_directory(published.media_type, published.asset_name)
    assert_directory_identity(source, published.directory_identity)
    verify_manifest(source, dict(published.entries))
    destination = paths.asset_stage_path(published.stage_key)
    if destination.exists():
        check_directory(destination)
        raise FileExistsError(destination.name)
    paths.ensure_directory(destination.parent)
    rename_directory_verified(source, destination, published.directory_identity, dict(published.entries))
