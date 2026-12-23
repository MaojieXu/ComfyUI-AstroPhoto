"""Receive bounded browser uploads and clean up expired upload files."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from .identity import FileIdentity, regular_file, remove_partial, unlink_owned_file, verify_open_identity, written_identity
from .paths import ManagedMediaFiles, check_directory


@dataclass(frozen=True, slots=True)
class UploadFile:
    upload_id: str
    relative_key: str
    size_bytes: int
    fingerprint: dict[str, int]


def _upload_location(paths: ManagedMediaFiles, upload_id: str) -> Path:
    if not isinstance(upload_id, str):
        raise ValueError("Upload ID must be a UUID")
    canonical = str(uuid.UUID(upload_id))
    if canonical != upload_id.lower():
        raise ValueError("Upload ID must be a UUID")
    return paths.root_path("runtime", "staging", "uploads", canonical + ".upload")


def upload_path(paths: ManagedMediaFiles, upload_id: str) -> Path:
    path = _upload_location(paths, upload_id)
    paths.ensure_directory(path.parent)
    return path


def begin_upload(store: ManagedMediaFiles, upload_id: str, *, max_bytes: int) -> UploadWriter:
    if max_bytes <= 0:
        raise ValueError("A positive byte budget is required")
    path = upload_path(store, upload_id)
    stream = path.open("xb")
    opened = os.fstat(stream.fileno())
    return UploadWriter(store, upload_id.lower(), path, stream, opened, max_bytes)


def release_upload(paths: ManagedMediaFiles, upload_id: str, expected: FileIdentity) -> None:
    path = _upload_location(paths, upload_id)
    unlink_owned_file(path, expected, missing_ok=True)


def cleanup_expired_uploads(paths: ManagedMediaFiles, *, older_than: datetime) -> tuple[int, int]:
    """Remove only canonical, direct, regular upload files older than a UTC cutoff."""
    if older_than.tzinfo is None:
        raise ValueError("Upload cleanup cutoff must be timezone-aware")
    directory = paths.root_path("runtime", "staging", "uploads")
    if not directory.exists():
        return 0, 0
    check_directory(directory)
    cutoff_ns = int(older_than.astimezone(UTC).timestamp() * 1_000_000_000)
    removed_count = 0
    removed_bytes = 0
    for path in directory.iterdir():
        if path.suffix != ".upload":
            continue
        try:
            upload_id = str(uuid.UUID(path.stem))
            if upload_id != path.stem:
                continue
            before = regular_file(path, single_link=True)
            if before.st_mtime_ns >= cutoff_ns:
                continue
            current = regular_file(path, single_link=True)
            verify_open_identity(before, current)
            path.unlink()
        except (ValueError, OSError):
            # Leave changed or busy uploads in place without blocking startup recovery.
            continue
        removed_count += 1
        removed_bytes += before.st_size
    return removed_count, removed_bytes


class UploadWriter:
    """Exclusive bounded stream writer for one browser upload UUID."""

    def __init__(self, store: ManagedMediaFiles, upload_id: str, path: Path, stream: BinaryIO, opened, max_bytes: int) -> None:
        self._paths = store
        self.upload_id = upload_id
        self._path = path
        self._stream = stream
        self._opened = opened
        self._max_bytes = max_bytes
        self._size_bytes = 0
        self._finished = False

    def write(self, chunk: bytes) -> None:
        if self._finished or self._stream.closed:
            raise ValueError("Upload is already finished")
        if not isinstance(chunk, bytes):
            raise TypeError("Upload chunks must be bytes")
        if self._size_bytes + len(chunk) > self._max_bytes:
            raise ValueError("Upload exceeds byte budget")
        if self._stream.write(chunk) != len(chunk):
            raise OSError("Incomplete upload write")
        self._size_bytes += len(chunk)

    def finish(self, *, durable: bool = True) -> UploadFile:
        if self._finished or self._stream.closed:
            raise ValueError("Upload is already finished")
        if self._size_bytes == 0:
            self.abort()
            raise ValueError("Upload is empty")
        try:
            self._stream.flush()
            if durable:
                os.fsync(self._stream.fileno())
            self._stream.close()
        except BaseException as exc:
            try:
                self.abort()
            except (OSError, ValueError) as cleanup_error:
                exc.add_note(f"Upload cleanup failed: {type(cleanup_error).__name__}")
            raise
        self._finished = True
        identity = written_identity(self._path, self._opened, self._size_bytes)
        return UploadFile(
            self.upload_id,
            self._paths.relative_key(self._path),
            identity.size_bytes,
            identity.as_json(),
        )

    def abort(self) -> None:
        if self._finished:
            return
        try:
            self._stream.close()
        finally:
            remove_partial(self._path, self._opened)
            self._finished = True
