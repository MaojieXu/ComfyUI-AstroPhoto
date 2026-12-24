"""Capture and compare file identities and directory manifests."""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ...core.filesystem.operations import rename_without_replacement, retry_file_operation
from ...core.filesystem.paths import validate_storage_filename
from .paths import check_directory

CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True, slots=True)
class FileIdentity:
    size_bytes: int
    modified_ns: int
    device: int
    inode: int

    def as_json(self) -> dict[str, int]:
        return {
            "size_bytes": self.size_bytes,
            "modified_ns": self.modified_ns,
            "device": self.device,
            "inode": self.inode,
        }


@dataclass(frozen=True, slots=True)
class DirectoryIdentity:
    device: int
    inode: int


type FileManifest = tuple[tuple[str, FileIdentity], ...]


def directory_identity(path: Path) -> DirectoryIdentity:
    check_directory(path)
    info = path.lstat()
    if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Links and reparse points are unsupported")
    return DirectoryIdentity(info.st_dev, info.st_ino)


def assert_directory_identity(path: Path, expected: DirectoryIdentity) -> None:
    if directory_identity(path) != expected:
        raise ValueError("Asset directory identity changed")


def list_directory_entries(directory: Path, *, expected_identity: DirectoryIdentity | None = None) -> list[tuple[str, FileIdentity]]:
    if expected_identity is None:
        check_directory(directory)
    else:
        assert_directory_identity(directory, expected_identity)
    entries: list[tuple[str, FileIdentity]] = []
    for item in directory.iterdir():
        validate_storage_filename(item.name)
        entries.append((item.name, file_identity(item, single_link=True)))
    return sorted(entries, key=lambda entry: (entry[0].casefold(), entry[0]))


def verify_manifest(directory: Path, expected: Mapping[str, FileIdentity], *, expected_identity: DirectoryIdentity | None = None) -> None:
    if dict(list_directory_entries(directory, expected_identity=expected_identity)) != expected:
        raise ValueError("Asset directory contents changed")


def verify_same_file(before, after) -> None:
    if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
        raise ValueError("File was replaced during operation")


def file_identity(path: Path, *, single_link: bool) -> FileIdentity:
    return identity_from_stat(regular_file(path, single_link=single_link))


def identity_from_stat(info: os.stat_result) -> FileIdentity:
    return FileIdentity(info.st_size, info.st_mtime_ns, info.st_dev, info.st_ino)


def regular_file(path: Path, *, single_link: bool = False):
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
        or (single_link and info.st_nlink != 1)
    ):
        raise ValueError("Expected an owned regular file")
    return info


def verify_source_after_read(path: Path, expected: FileIdentity) -> None:
    # Full ancestry was checked at admission to this read. Detect direct parent redirection
    # even when the link still resolves to the original file.
    if path.parent.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Source directory was redirected")
    if file_identity(path, single_link=False) != expected:
        raise ValueError("Source changed during read")


def verify_open_identity(before, after) -> None:
    if identity_from_stat(before) != identity_from_stat(after):
        raise ValueError("File identity changed during operation")


def assert_identity(path: Path, expected: FileIdentity) -> None:
    actual = file_identity(path, single_link=True)
    if actual != expected:
        raise ValueError("Staged file identity changed")


def assert_path_matches(path: Path, opened) -> None:
    verify_open_identity(opened, regular_file(path, single_link=True))


def unlink_owned_file(path: Path, expected: FileIdentity, *, missing_ok: bool = False) -> None:
    try:
        assert_identity(path, expected)
    except FileNotFoundError:
        if missing_ok:
            return
        raise
    path.unlink()


def remove_partial(path: Path, opened: os.stat_result) -> None:
    """An incomplete write has no final size or timestamp. Require its original handle identity."""
    try:
        current = regular_file(path, single_link=True)
    except FileNotFoundError:
        return
    verify_same_file(opened, current)
    path.unlink()


def written_identity(path: Path, opened: os.stat_result, size: int) -> FileIdentity:
    # Windows finalizes modification time when the last writer closes.
    info = regular_file(path, single_link=True)
    verify_same_file(opened, info)
    if info.st_size != size:
        raise OSError("File size changed during write")
    return identity_from_stat(info)


def move_owned_file(source: Path, destination: Path, expected: FileIdentity) -> None:
    def move() -> None:
        assert_identity(source, expected)
        rename_without_replacement(source, destination)

    retry_file_operation(move)
    assert_identity(destination, expected)
