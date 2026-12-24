"""Stage copies and converter output with exclusive creation and bounded writes."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from ...core.filesystem.paths import resolve_checked_path
from .identity import (
    CHUNK_SIZE,
    DirectoryIdentity,
    FileIdentity,
    assert_directory_identity,
    identity_from_stat,
    regular_file,
    remove_partial,
    unlink_owned_file,
    verify_open_identity,
    verify_source_after_read,
    written_identity,
)
from .paths import ManagedMediaFiles, key_parts, validate_asset_stage_parts


@dataclass(frozen=True, slots=True)
class StagedFile:
    relative_key: str
    size_bytes: int
    fingerprint: dict[str, int]


def _output_path(paths: ManagedMediaFiles, key: str) -> Path:
    # A fresh member is a single validated name under the already-created private stage.
    parts = key_parts(key)
    if len(parts) == 6 and parts[4].startswith("asset-"):
        return paths.asset_stage_path("/".join(parts[:5])) / parts[5]
    return paths.staging_path(key)


def write_image_payload(
    paths: ManagedMediaFiles,
    key: str,
    payload: bytes,
    *,
    stage_identity: DirectoryIdentity | None = None,
) -> StagedFile:
    """Write the immutable converter output directly into the private stage."""

    def write(stream: BinaryIO) -> None:
        stream.write(payload)

    return write_stage(paths, key, write, max_bytes=len(payload), stage_identity=stage_identity)


def write_stage(
    paths: ManagedMediaFiles,
    stage_key: str,
    writer: Callable[[BinaryIO], None],
    *,
    max_bytes: int,
    stage_identity: DirectoryIdentity | None = None,
) -> StagedFile:
    """Let a trusted converter write directly to an exclusive budgeted stage file."""
    if max_bytes <= 0:
        raise ValueError("A positive byte budget is required")
    if stage_identity is not None:
        parts = key_parts(stage_key)
        validate_asset_stage_parts(parts[:-1])
        target = paths.root.joinpath(*parts)
        # This also checks every ancestor immediately before exclusive creation.
        assert_directory_identity(target.parent, stage_identity)
    else:
        target = _output_path(paths, stage_key)
        if len(key_parts(stage_key)) == 5:
            paths.ensure_directory(target.parent)
    opened = None
    try:
        with target.open("xb") as stream:
            opened = os.fstat(stream.fileno())
            bounded = _BudgetedWriter(stream, max_bytes)
            writer(bounded)  # type: ignore[arg-type]
            stream.flush()
            os.fsync(stream.fileno())
            if os.fstat(stream.fileno()).st_size != bounded.size:
                raise OSError("Stage length differs from bytes written")
    except BaseException as exc:
        if opened is not None:
            try:
                remove_partial(target, opened)
            except (OSError, ValueError) as cleanup_error:
                exc.add_note(f"Stage cleanup failed: {type(cleanup_error).__name__}")
        raise
    identity = written_identity(target, opened, bounded.size)
    return StagedFile(stage_key, identity.size_bytes, identity.as_json())


def stage_copy(
    paths: ManagedMediaFiles,
    source: Path | BinaryIO,
    *,
    stage_key: str,
    max_bytes: int,
    expected_source: FileIdentity | None = None,
    stage_identity: DirectoryIdentity | None = None,
) -> StagedFile:
    """Copy a caller-authorized source into an exclusive root-internal stage file."""
    path = resolve_checked_path(source) if isinstance(source, Path) else None
    before = regular_file(path) if path is not None else None
    if expected_source is not None and (before is None or identity_from_stat(before) != expected_source):
        raise ValueError("Source changed after preview")

    def copy(output: BinaryIO) -> None:
        with path.open("rb") if path is not None else source as stream:
            if before is not None:
                verify_open_identity(before, os.fstat(stream.fileno()))
            while chunk := stream.read(CHUNK_SIZE):
                output.write(chunk)
            if path is not None and before is not None:
                verify_open_identity(before, os.fstat(stream.fileno()))
                verify_source_after_read(path, identity_from_stat(before))
                if output.tell() != before.st_size:
                    raise OSError("Incomplete source copy")

    return write_stage(paths, stage_key, copy, max_bytes=max_bytes, stage_identity=stage_identity)


def discard_staged(paths: ManagedMediaFiles, staged: StagedFile) -> None:
    """Remove only this operation's stage file, and only while its identity matches."""
    path = _output_path(paths, staged.relative_key)
    unlink_owned_file(path, FileIdentity(**staged.fingerprint))
    if len(key_parts(staged.relative_key)) == 5:
        paths.remove_empty_operation_directories(path.parent)


class _BudgetedWriter:
    """File-like wrapper enforcing the output size limit as bytes are written."""

    def __init__(self, stream: BinaryIO, max_bytes: int) -> None:
        self._stream = stream
        self._max_bytes = max_bytes
        self.size = 0

    def write(self, value: bytes | memoryview) -> int:
        size = value.nbytes if isinstance(value, memoryview) else len(value)
        projected = self._stream.tell() + size
        if projected > self._max_bytes:
            raise ValueError("Stage exceeds byte budget")
        written = self._stream.write(value)
        if written != size:
            raise OSError("Incomplete stage write")
        self.size = max(self.size, projected)
        return written

    def seek(self, offset: int, whence: int = 0) -> int:
        current = self._stream.tell()
        target = offset if whence == 0 else current + offset if whence == 1 else self._stream.seek(0, 2) + offset
        if target < 0 or target > self._max_bytes:
            raise ValueError("Stage exceeds byte budget")
        return self._stream.seek(offset, whence)

    def __getattr__(self, name: str):
        return getattr(self._stream, name)
