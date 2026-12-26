"""Synchronous file primitives for caller-validated destinations."""

import json
import os
import shutil
import tempfile
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import BinaryIO, Final

from ..json_codec import decode_json_object
from . import local_filesystem_driver
from .paths import ensure_non_link_entry

FILE_RETRY_DELAYS_SECONDS: Final = (0.05, 0.1, 0.2, 0.4)
rename_without_replacement = local_filesystem_driver.rename_without_replacement


def retry_file_operation[T](file_retry_callback: Callable[[], T]) -> T:
    """Retry Windows sharing and lock violations only. The caller can check cancellation on each attempt.

    Args:
        file_retry_callback: Operation retried after transient Windows sharing or lock errors.
    """
    for retry_delay_seconds in FILE_RETRY_DELAYS_SECONDS:
        try:
            return file_retry_callback()
        except PermissionError as file_permission_error:
            if not local_filesystem_driver.is_transient_sharing_error(file_permission_error):
                raise
            time.sleep(retry_delay_seconds)
    return file_retry_callback()


def remove_directory_tree_without_links(directory_tree_root: Path) -> None:
    """Remove a local directory tree only when no entry is a link or reparse point.

    Args:
        directory_tree_root: Existing directory tree owned by the caller and checked before removal.
    """

    def raise_directory_scan_error(directory_scan_error: OSError) -> None:
        """Stop cleanup if a directory cannot be inspected.

        Args:
            directory_scan_error: Filesystem failure reported by the directory walker.
        """
        raise directory_scan_error

    for walked_directory_path, child_directory_names, child_file_names in os.walk(directory_tree_root, onerror=raise_directory_scan_error):
        for storage_entry_name in (*child_directory_names, *child_file_names):
            storage_entry_path = Path(walked_directory_path) / storage_entry_name
            ensure_non_link_entry(storage_entry_path.lstat())
    shutil.rmtree(directory_tree_root)


def write_atomic_bytes(destination_file_path: Path, encoded_file_bytes: bytes, *, should_replace_destination: bool = True) -> None:
    """Stage small payloads beside the destination. The caller owns the parent directory.

    Args:
        destination_file_path: Final path published after the temporary file is flushed and synced.
        encoded_file_bytes: Complete byte payload written to the temporary file.
        should_replace_destination: Whether publishing may replace an existing destination.
    """
    temporary_file_stream = tempfile.NamedTemporaryFile(dir=destination_file_path.parent, prefix=".ap-", delete=False)
    temporary_file_path = Path(temporary_file_stream.name)
    try:
        with temporary_file_stream:
            temporary_file_stream.write(encoded_file_bytes)
            temporary_file_stream.flush()
            os.fsync(temporary_file_stream.fileno())
        publish_file_callback = os.replace if should_replace_destination else rename_without_replacement
        retry_file_operation(lambda: publish_file_callback(temporary_file_path, destination_file_path))
    except BaseException as file_publish_error:
        try:
            temporary_file_path.unlink(missing_ok=True)
        except OSError as temporary_cleanup_error:
            file_publish_error.add_note(f"Temporary file cleanup failed: {temporary_cleanup_error}")
        raise


def _validate_file_byte_limit(maximum_document_bytes: int | None) -> None:
    """Reject negative byte budgets before any file operation.

    Args:
        maximum_document_bytes: Optional byte limit; negative values are invalid.
    """
    if maximum_document_bytes is not None and maximum_document_bytes < 0:
        raise ValueError("Negative byte limit")


def _read_bounded_bytes(source_file_stream: BinaryIO, maximum_document_bytes: int | None) -> bytes:
    """Read bytes while accounting for every chunk against one cumulative limit.

    Args:
        source_file_stream: Binary stream read incrementally until EOF or the limit is exceeded.
        maximum_document_bytes: Cumulative byte limit, or None to read the stream without a bound.
    """
    if maximum_document_bytes is None:
        return source_file_stream.read()
    document_byte_chunks: list[bytes] = []
    document_size_bytes = 0
    while True:
        document_chunk_bytes = source_file_stream.read(maximum_document_bytes - document_size_bytes + 1)
        if not document_chunk_bytes:
            return b"".join(document_byte_chunks)
        document_size_bytes += len(document_chunk_bytes)
        if document_size_bytes > maximum_document_bytes:
            raise ValueError("File exceeds byte limit")
        document_byte_chunks.append(document_chunk_bytes)


def read_bounded_file(source_file_path: Path, maximum_document_bytes: int | None) -> bytes:
    """Read a control file with a cumulative byte budget.

    Args:
        source_file_path: Checked local path to open.
        maximum_document_bytes: Maximum payload or None for an unrestricted document.
    """
    _validate_file_byte_limit(maximum_document_bytes)
    with source_file_path.open("rb") as source_file_stream:
        return _read_bounded_bytes(source_file_stream, maximum_document_bytes)


def read_json_document(source_file_path: Path, *, maximum_document_bytes: int | None = None) -> dict[str, object]:
    """Read JSON within the caller's cumulative byte budget.

    Args:
        source_file_path: Local file path containing one UTF-8 JSON object.
        maximum_document_bytes: Optional cumulative byte limit applied while reading the encoded file.
    """
    return decode_json_object(read_bounded_file(source_file_path, maximum_document_bytes))


def write_atomic_json(
    destination_file_path: Path,
    input_json_document: Mapping[str, object],
    *,
    should_replace_destination: bool = True,
    maximum_document_bytes: int | None = None,
) -> None:
    """Publish a complete JSON document through a temporary file.

    Args:
        destination_file_path: Final path published with atomic temporary-file replacement.
        input_json_document: Mapping serialized as one UTF-8 JSON object without non-finite numbers.
        should_replace_destination: Whether publishing may replace an existing destination.
        maximum_document_bytes: Optional byte limit checked against the encoded JSON payload.
    """
    _validate_file_byte_limit(maximum_document_bytes)
    if not isinstance(input_json_document, Mapping):
        raise ValueError("Expected a JSON object")
    encoded_file_bytes = json.dumps(dict(input_json_document), ensure_ascii=False, allow_nan=False).encode("utf-8")
    if maximum_document_bytes is not None and len(encoded_file_bytes) > maximum_document_bytes:
        raise ValueError("JSON exceeds byte limit")
    write_atomic_bytes(destination_file_path, encoded_file_bytes, should_replace_destination=should_replace_destination)
