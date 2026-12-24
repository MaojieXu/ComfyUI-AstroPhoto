"""Inspect sources and managed assets, read files and verify exports."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from ...core.filesystem.paths import resolve_checked_path, validate_storage_filename
from ...domain.assets import AssetMediaType
from .identity import (
    CHUNK_SIZE,
    FileIdentity,
    assert_path_matches,
    file_identity,
    identity_from_stat,
    list_directory_entries,
    move_owned_file,
    regular_file,
    remove_partial,
    unlink_owned_file,
    verify_open_identity,
    written_identity,
)
from .paths import ManagedMediaFiles, check_directory, within


@dataclass(frozen=True, slots=True)
class CopiedOutFile:
    filename: str
    size_bytes: int
    identity: FileIdentity


def source_fingerprint(source: Path) -> FileIdentity:
    """Read cheap identity metadata only. This does not authorize the external path."""
    return file_identity(resolve_checked_path(source), single_link=False)


def fingerprint_authorized_source(source: Path, *, single_link: bool = False) -> FileIdentity:
    """Read identity metadata after the caller validated source path ancestry."""
    return file_identity(source, single_link=single_link)


@contextmanager
def open_source(source: Path, expected: FileIdentity) -> Iterator[BinaryIO]:
    """Open a caller-authorized source and reject replacement or metadata changes."""
    with _open_verified(resolve_checked_path(source), expected, single_link=False) as stream:
        yield stream


@contextmanager
def _open_verified(path: Path, expected: FileIdentity, *, single_link: bool) -> Iterator[BinaryIO]:
    if file_identity(path, single_link=single_link) != expected:
        raise ValueError("Source fingerprint changed")
    with path.open("rb") as stream:
        if identity_from_stat(os.fstat(stream.fileno())) != expected:
            raise ValueError("Source changed during open")
        yield stream
        if (
            identity_from_stat(os.fstat(stream.fileno())) != expected
            or file_identity(resolve_checked_path(path), single_link=single_link) != expected
        ):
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
    return list_directory_entries(directory)


def inspect_asset_entries(paths: ManagedMediaFiles, media_type: AssetMediaType, name: str) -> list[tuple[str, FileIdentity]] | None:
    """Return immediate entries, or None when a safe parent contains no Asset directory."""
    directory = paths.asset_directory(media_type, name)
    check_directory(directory.parent)
    resolve_checked_path(directory)
    try:
        directory.lstat()
    except FileNotFoundError:
        return None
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
    destination_directory = resolve_checked_path(destination_directory)
    check_directory(destination_directory)
    if within(destination_directory, paths.root):
        raise ValueError("Export destination must be outside managed storage")
    target = resolve_checked_path(destination_directory / validate_storage_filename(output_name))
    if target.exists():
        regular_file(target, single_link=True)
        raise FileExistsError(target.name)

    temporary = target.with_name(f".ap-export-{uuid.uuid4().hex}.tmp")
    written = 0
    opened = None
    try:
        with _open_verified(source, expected_identity, single_link=True) as input_stream, temporary.open("xb") as output_stream:
            opened = os.fstat(output_stream.fileno())
            while chunk := input_stream.read(CHUNK_SIZE):
                written += len(chunk)
                if written > expected_identity.size_bytes:
                    raise ValueError("Managed file grew during export")
                if output_stream.write(chunk) != len(chunk):
                    raise OSError("Incomplete export write")
            if written != expected_identity.size_bytes:
                raise ValueError("Incomplete export copy")
            output_stream.flush()
            os.fsync(output_stream.fileno())
    except BaseException as exc:
        if opened is not None:
            try:
                remove_partial(temporary, opened)
            except (OSError, ValueError) as cleanup_error:
                exc.add_note(f"Export cleanup failed: {type(cleanup_error).__name__}")
        raise

    identity = written_identity(temporary, opened, written)
    try:
        move_owned_file(temporary, target, identity)
    except BaseException as exc:
        try:
            unlink_owned_file(temporary, identity, missing_ok=True)
        except (OSError, ValueError) as cleanup_error:
            exc.add_note(f"Export cleanup failed: {type(cleanup_error).__name__}")
        raise
    return CopiedOutFile(target.name, written, identity)


def verify_export_directory(
    paths: ManagedMediaFiles,
    destination_directory: Path,
    asset_name: str,
    expected_entries: Mapping[str, FileIdentity],
) -> int | None:
    """Verify one previously exported Asset directory without changing it."""
    destination_directory = resolve_checked_path(destination_directory)
    check_directory(destination_directory)
    if within(destination_directory, paths.root):
        raise ValueError("Export destination must be outside managed storage")
    exported = resolve_checked_path(destination_directory / validate_storage_filename(asset_name))
    try:
        exported.lstat()
    except FileNotFoundError:
        return None
    actual = dict(list_directory_entries(exported))
    if actual != expected_entries:
        return None
    return sum(item.size_bytes for item in actual.values())
