"""Capture and compare file identities and directory manifests."""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from ...core.paths import validate_filename
from .paths import check_directory

CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True, slots=True)
class FileIdentity:
    size_bytes: int
    sha256: str
    modified_ns: int
    device: int
    inode: int

    def as_json(self) -> dict[str, int | str]:
        return {
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "modified_ns": self.modified_ns,
            "device": self.device,
            "inode": self.inode,
        }


@dataclass(frozen=True, slots=True)
class SourceFingerprint:
    size_bytes: int
    modified_ns: int
    device: int
    inode: int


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


def list_directory_entries(directory: Path) -> list[tuple[str, FileIdentity]]:
    check_directory(directory)
    entries: list[tuple[str, FileIdentity]] = []
    for item in directory.iterdir():
        validate_filename(item.name)
        entries.append((item.name, file_identity(item, single_link=True)))
    return sorted(entries, key=lambda entry: (entry[0].casefold(), entry[0]))


def verify_manifest(directory: Path, expected: Mapping[str, FileIdentity]) -> None:
    actual = dict(list_directory_entries(directory))
    if set(actual) != set(expected) or any(actual[name] != expected[name] for name in expected):
        raise ValueError("Asset directory contents changed")


def verify_same_file(before, after) -> None:
    if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
        raise ValueError("File was replaced during operation")


def file_identity(path: Path, *, single_link: bool) -> FileIdentity:
    regular_file(path, single_link=single_link)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        regular_file(path, single_link=single_link)
        verify_open_identity(regular_file(path, single_link=single_link), opened)
        while chunk := stream.read(CHUNK_SIZE):
            digest.update(chunk)
    final = regular_file(path, single_link=single_link)
    verify_open_identity(opened, final)
    return FileIdentity(final.st_size, digest.hexdigest(), final.st_mtime_ns, final.st_dev, final.st_ino)


def regular_file(path: Path, *, single_link: bool = False):
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
        or (single_link and info.st_nlink != 1)
    ):
        raise ValueError("Expected an owned regular file")
    return info


def verify_open_identity(before, after) -> None:
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
    ):
        raise ValueError("File identity changed during operation")


def verify_source_identity(expected: SourceFingerprint, actual) -> None:
    if (expected.size_bytes, expected.modified_ns, expected.device, expected.inode) != (
        actual.st_size,
        actual.st_mtime_ns,
        actual.st_dev,
        actual.st_ino,
    ):
        raise ValueError("Source fingerprint changed during read")


def assert_identity(path: Path, expected: FileIdentity) -> None:
    actual = file_identity(path, single_link=True)
    if actual != expected:
        raise ValueError("Staged file identity changed")


def assert_path_matches(path: Path, opened) -> None:
    verify_open_identity(opened, regular_file(path, single_link=True))


def unlink_owned_file(path: Path, *, missing_ok: bool = False) -> None:
    try:
        regular_file(path, single_link=True)
    except FileNotFoundError:
        if missing_ok:
            return
        raise
    path.unlink()
