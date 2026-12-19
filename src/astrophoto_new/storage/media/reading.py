"""Inspect sources and managed assets, read files and verify exports."""

from __future__ import annotations

import hashlib
import os
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from ...core.files import rename_noreplace, retry_file_operation
from ...core.paths import checked_path, validate_filename
from ...domain.assets import AssetMediaType
from .identity import (
    CHUNK_SIZE,
    FileIdentity,
    SourceFingerprint,
    assert_path_matches,
    file_identity,
    list_directory_entries,
    regular_file,
    unlink_owned_file,
    verify_open_identity,
    verify_source_identity,
)
from .paths import ManagedMediaFiles, check_directory, within


@dataclass(frozen=True, slots=True)
class CopiedOutFile:
    filename: str
    size_bytes: int
    sha256: str
    identity: FileIdentity


def source_fingerprint(source: Path) -> SourceFingerprint:
    """Read cheap identity metadata only. This does not authorize the external path."""
    path = checked_path(source)
    info = regular_file(path)
    return SourceFingerprint(info.st_size, info.st_mtime_ns, info.st_dev, info.st_ino)


@contextmanager
def open_source(source: Path, expected: SourceFingerprint) -> Iterator[BinaryIO]:
    """Open a caller-authorized source and reject replacement or metadata changes."""
    path = checked_path(source)
    before = source_fingerprint(path)
    if before != expected:
        raise ValueError("Source fingerprint changed")
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        verify_source_identity(expected, opened)
        yield stream
        after = source_fingerprint(path)
        current = os.fstat(stream.fileno())
        verify_source_identity(expected, current)
        if after != expected:
            raise ValueError("Source changed during read")


def presence(paths: ManagedMediaFiles, media_type: AssetMediaType, name: str, filename: str):
    try:
        regular_file(paths.managed_path(paths.asset_relative_key(media_type, name, filename)), single_link=True)
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError):
        return "unavailable"
    return "unchecked"


def inspect(paths: ManagedMediaFiles, relative_key: str) -> FileIdentity:
    return file_identity(paths.managed_path(relative_key), single_link=True)


def list_asset_entries(paths: ManagedMediaFiles, media_type: AssetMediaType, name: str) -> list[tuple[str, FileIdentity]]:
    """List immediate regular files only, rejecting links and unregistered directories."""
    directory = paths.asset_directory(media_type, name)
    check_directory(directory)
    return list_directory_entries(directory)


def inspect_asset_entries(paths: ManagedMediaFiles, media_type: AssetMediaType, name: str) -> list[tuple[str, FileIdentity]] | None:
    """Return immediate entries, or None when a safe parent contains no Asset directory."""
    directory = paths.asset_directory(media_type, name)
    check_directory(directory.parent)
    checked_path(directory)
    try:
        directory.lstat()
    except FileNotFoundError:
        return None
    check_directory(directory)
    return list_directory_entries(directory)


@contextmanager
def open_read(paths: ManagedMediaFiles, relative_key: str) -> Iterator[BinaryIO]:
    path = paths.managed_path(relative_key)
    before = regular_file(path, single_link=True)
    with path.open("rb") as stream:
        verify_open_identity(before, os.fstat(stream.fileno()))
        assert_path_matches(path, before)
        yield stream


def copy_out(
    paths: ManagedMediaFiles,
    relative_key: str,
    destination_directory: Path,
    output_name: str,
    expected_identity: FileIdentity,
) -> CopiedOutFile:
    """Copy an entire managed file to a runtime-authorized existing directory."""
    source = paths.managed_path(relative_key)
    source_identity = file_identity(source, single_link=True)
    if source_identity != expected_identity:
        raise ValueError("Managed file identity changed")
    destination_directory = checked_path(destination_directory)
    check_directory(destination_directory)
    if within(destination_directory, paths.root):
        raise ValueError("Export destination must be outside managed storage")
    target = checked_path(destination_directory / validate_filename(output_name))
    if target.exists():
        regular_file(target, single_link=True)
        raise FileExistsError(target.name)

    temporary = target.with_name(f".ap-export-{uuid.uuid4().hex}.tmp")
    digest = hashlib.sha256()
    written = 0
    created = False
    try:
        with open_read(paths, relative_key) as input_stream, temporary.open("xb") as output_stream:
            created = True
            while chunk := input_stream.read(CHUNK_SIZE):
                written += len(chunk)
                if written > expected_identity.size_bytes:
                    raise ValueError("Managed file grew during export")
                digest.update(chunk)
                output_stream.write(chunk)
            output_stream.flush()
            os.fsync(output_stream.fileno())
        actual_digest = digest.hexdigest()
        if written != expected_identity.size_bytes or actual_digest != expected_identity.sha256:
            raise ValueError("Export copy failed integrity verification")
        retry_file_operation(lambda: rename_noreplace(temporary, target))
    except BaseException as exc:
        if created:
            try:
                unlink_owned_file(temporary, missing_ok=True)
            except OSError as cleanup_error:
                exc.add_note(f"Export cleanup failed: {type(cleanup_error).__name__}")
        raise

    identity = file_identity(target, single_link=True)
    if identity.size_bytes != expected_identity.size_bytes or identity.sha256 != expected_identity.sha256:
        raise ValueError("Export destination changed after publication")
    return CopiedOutFile(target.name, identity.size_bytes, identity.sha256, identity)


def verify_export_directory(
    paths: ManagedMediaFiles,
    destination_directory: Path,
    asset_name: str,
    expected_entries: Mapping[str, FileIdentity],
) -> int | None:
    """Verify one previously exported Asset directory without changing it."""
    destination_directory = checked_path(destination_directory)
    check_directory(destination_directory)
    if within(destination_directory, paths.root):
        raise ValueError("Export destination must be outside managed storage")
    exported = checked_path(destination_directory / validate_filename(asset_name))
    try:
        exported.lstat()
    except FileNotFoundError:
        return None
    check_directory(exported)
    actual = dict(list_directory_entries(exported))
    if actual.keys() != expected_entries.keys():
        return None
    verified_bytes = 0
    for name, expected in expected_entries.items():
        candidate = actual[name]
        if candidate.size_bytes != expected.size_bytes or candidate.sha256 != expected.sha256:
            return None
        verified_bytes += candidate.size_bytes
    return verified_bytes
