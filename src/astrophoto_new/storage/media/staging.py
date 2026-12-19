"""Stage copies and converter output with exclusive creation and bounded writes."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from ...core.paths import checked_path
from .identity import CHUNK_SIZE, FileIdentity, file_identity, regular_file, unlink_owned_file, verify_open_identity
from .paths import ManagedMediaFiles


@dataclass(frozen=True, slots=True)
class StagedFile:
    relative_key: str
    size_bytes: int
    sha256: str
    fingerprint: dict[str, int | str]


def write_stage(
    paths: ManagedMediaFiles,
    stage_key: str,
    writer: Callable[[BinaryIO], None],
    *,
    max_bytes: int,
) -> StagedFile:
    """Let a trusted converter write directly to an exclusive budgeted stage file."""
    if max_bytes <= 0:
        raise ValueError("A positive byte budget is required")
    destination = paths.staging_path(stage_key)
    paths.ensure_directory(destination.parent)
    created = False
    try:
        with destination.open("xb") as stream:
            created = True
            bounded = _BudgetedWriter(stream, max_bytes)
            writer(bounded)  # type: ignore[arg-type]
            bounded.flush()
            os.fsync(stream.fileno())
        identity = file_identity(destination, single_link=True)
        if identity.size_bytes > max_bytes:
            raise ValueError("Stage exceeds byte budget")
        return StagedFile(stage_key, identity.size_bytes, identity.sha256, identity.as_json())
    except BaseException as exc:
        if created:
            try:
                unlink_owned_file(destination, missing_ok=True)
            except OSError as cleanup_error:
                exc.add_note(f"Stage cleanup failed: {type(cleanup_error).__name__}")
        raise


def stage_copy(
    paths: ManagedMediaFiles,
    source: Path | BinaryIO,
    *,
    stage_key: str,
    max_bytes: int,
) -> StagedFile:
    """Copy a caller-authorized source into an exclusive root-internal stage file."""
    if max_bytes <= 0:
        raise ValueError("A positive byte budget is required")
    destination = paths.staging_path(stage_key)
    paths.ensure_directory(destination.parent)
    source_path = checked_path(source) if isinstance(source, Path) else None
    source_before = regular_file(source_path) if source_path is not None else None
    output_size = 0
    digest = hashlib.sha256()
    created = False
    try:
        with source_path.open("rb") if source_path is not None else source as input_stream:
            if source_path is not None:
                verify_open_identity(source_before, os.fstat(input_stream.fileno()))
            with destination.open("xb") as output_stream:
                created = True
                while chunk := input_stream.read(CHUNK_SIZE):
                    output_size += len(chunk)
                    if output_size > max_bytes:
                        raise ValueError("Source exceeds byte budget")
                    digest.update(chunk)
                    output_stream.write(chunk)
                output_stream.flush()
                os.fsync(output_stream.fileno())
            if source_path is not None:
                source_after = regular_file(source_path)
                verify_open_identity(source_before, os.fstat(input_stream.fileno()))
                verify_open_identity(source_before, source_after)
    except BaseException as exc:
        if created:
            try:
                unlink_owned_file(destination, missing_ok=True)
            except OSError as cleanup_error:
                exc.add_note(f"Stage cleanup failed: {type(cleanup_error).__name__}")
        raise

    info = regular_file(destination, single_link=True)
    if info.st_size != output_size:
        raise OSError("Staged file size changed during write")
    identity = FileIdentity(output_size, digest.hexdigest(), info.st_mtime_ns, info.st_dev, info.st_ino)
    return StagedFile(stage_key, output_size, identity.sha256, identity.as_json())


def discard_staged(paths: ManagedMediaFiles, staged: StagedFile) -> None:
    """Remove only this operation's stage file, and only while its identity matches."""
    path = paths.staging_path(staged.relative_key)
    identity = file_identity(path, single_link=True)
    if identity.size_bytes != staged.size_bytes or identity.sha256 != staged.sha256 or identity.as_json() != staged.fingerprint:
        raise ValueError("Staged file identity changed before cleanup")
    unlink_owned_file(path)
    paths.remove_empty_operation_directories(path.parent)


class _BudgetedWriter:
    """File-like wrapper enforcing the output size limit as bytes are written."""

    def __init__(self, stream: BinaryIO, max_bytes: int) -> None:
        self._stream = stream
        self._max_bytes = max_bytes

    def write(self, value: bytes) -> int:
        projected = self._stream.tell() + len(value)
        if projected > self._max_bytes:
            raise ValueError("Stage exceeds byte budget")
        return self._stream.write(value)

    def seek(self, offset: int, whence: int = 0) -> int:
        current = self._stream.tell()
        target = offset if whence == 0 else current + offset if whence == 1 else self._stream.seek(0, 2) + offset
        if target < 0 or target > self._max_bytes:
            raise ValueError("Stage exceeds byte budget")
        return self._stream.seek(offset, whence)

    def __getattr__(self, name: str):
        return getattr(self._stream, name)
