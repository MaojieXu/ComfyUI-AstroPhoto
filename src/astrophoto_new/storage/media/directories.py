"""Manage exclusive directory creation, verified moves and case-only renames."""

from __future__ import annotations

import os
import uuid
from collections.abc import Mapping
from pathlib import Path

from ...core.files import rename_noreplace, retry_file_operation
from ...domain.assets import AssetMediaType
from .identity import DirectoryIdentity, FileIdentity, assert_directory_identity, directory_identity, verify_manifest
from .paths import ManagedMediaFiles, check_directory


def rename_directory_verified(
    source: Path,
    destination: Path,
    identity: DirectoryIdentity,
    expected_entries: Mapping[str, FileIdentity],
) -> None:
    def move(current: Path, target: Path) -> None:
        assert_directory_identity(current, identity)
        verify_manifest(current, expected_entries)
        rename_noreplace(current, target)

    retry_file_operation(lambda: move(source, destination))
    try:
        assert_directory_identity(destination, identity)
        verify_manifest(destination, expected_entries)
    except BaseException as exc:
        try:
            if source.exists():
                raise FileExistsError(source.name)
            retry_file_operation(lambda: move(destination, source))
        except Exception as recovery:
            exc.add_note(f"Directory move recovery failed: {type(recovery).__name__}")
        raise


def create_asset_directory(paths: ManagedMediaFiles, media_type: AssetMediaType, name: str) -> Path:
    """Create a new asset directory exclusively after its name was preflighted."""
    directory = paths.asset_directory(media_type, name)
    paths.ensure_directory(directory.parent)
    directory.mkdir()
    check_directory(directory)
    return directory


def remove_empty_asset_directory(paths: ManagedMediaFiles, media_type: AssetMediaType, name: str) -> None:
    """Remove only an empty Asset directory owned by a failed publication."""
    directory = paths.asset_directory(media_type, name)
    try:
        check_directory(directory)
        directory.rmdir()
    except FileNotFoundError:
        return


def asset_directory_identity(paths: ManagedMediaFiles, media_type: AssetMediaType, name: str) -> DirectoryIdentity:
    """Require the registered spelling even when Windows resolves a case alias."""
    path = paths.asset_directory(media_type, name)
    if name not in os.listdir(path.parent):
        raise FileNotFoundError(name)
    return directory_identity(path)


def rename_asset_directory(
    paths: ManagedMediaFiles,
    media_type: AssetMediaType,
    old_name: str,
    new_name: str,
    *,
    expected_entries: Mapping[str, FileIdentity],
    expected_identity: DirectoryIdentity | None = None,
    temporary_name: str | None = None,
) -> tuple[str, str]:
    source = paths.asset_directory(media_type, old_name)
    target = paths.asset_directory(media_type, new_name)
    identity = asset_directory_identity(paths, media_type, old_name)
    if expected_identity is not None and identity != expected_identity:
        raise ValueError("Asset directory changed before rename")
    verify_manifest(source, expected_entries)
    if target.exists():
        if old_name == new_name:
            return paths.relative_key(source), paths.relative_key(source)
        if old_name.casefold() != new_name.casefold() or directory_identity(target) != identity:
            raise FileExistsError(target.name)
        # Reuse the persisted sibling for both the forward move and interrupted rollback.
        temporary = paths.asset_directory(media_type, temporary_name or f".ap-rename-{uuid.uuid4().hex}")
        assert_directory_identity(source, identity)
        rename_noreplace(source, temporary)
        try:
            assert_directory_identity(temporary, identity)
            verify_manifest(temporary, expected_entries)
            rename_noreplace(temporary, target)
        except BaseException as exc:
            try:
                assert_directory_identity(temporary, identity)
                verify_manifest(temporary, expected_entries)
                rename_noreplace(temporary, source)
            except Exception as recovery:
                exc.add_note(f"Case-only directory rename recovery failed ({type(recovery).__name__})")
            raise
    else:
        assert_directory_identity(source, identity)
        rename_noreplace(source, target)
    assert_directory_identity(target, identity)
    verify_manifest(target, expected_entries)
    return paths.relative_key(source), paths.relative_key(target)
