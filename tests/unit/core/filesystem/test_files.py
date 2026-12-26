"""Verify bounded file reads, atomic writes and retry behavior."""

import math
from io import BytesIO
from pathlib import Path
from typing import override
from unittest.mock import Mock

import pytest

from astrophoto.core.filesystem import local_filesystem_driver
from astrophoto.core.filesystem import operations as local_filesystem_operations


class ChunkedBytesStream(BytesIO):
    """Deliver configured chunks while recording requested and consumed byte counts."""

    def __init__(self, configured_chunk_payloads: tuple[bytes, ...]) -> None:
        """Initialize remaining chunks and observable read counters.

        Args:
            configured_chunk_payloads: Byte chunks delivered by successive reads.
        """
        super().__init__()
        self.remaining_chunk_payloads = list(configured_chunk_payloads)
        self.requested_read_byte_counts: list[int] = []
        self.consumed_byte_count = 0

    @override
    def read(self, requested_byte_count: int = -1) -> bytes:
        """Return at most the requested byte count from the current chunk, even on a short read.

        Args:
            requested_byte_count: Maximum bytes requested from the next chunk.
        """
        self.requested_read_byte_counts.append(requested_byte_count)
        if not self.remaining_chunk_payloads or requested_byte_count == 0:
            return b""
        current_chunk_bytes = self.remaining_chunk_payloads[0]
        requested_limit_bytes = len(current_chunk_bytes) if requested_byte_count < 0 else requested_byte_count
        if len(current_chunk_bytes) <= requested_limit_bytes:
            returned_chunk_bytes = current_chunk_bytes
            self.remaining_chunk_payloads.pop(0)
        else:
            returned_chunk_bytes = current_chunk_bytes[:requested_limit_bytes]
            self.remaining_chunk_payloads[0] = current_chunk_bytes[requested_limit_bytes:]
        self.consumed_byte_count += len(returned_chunk_bytes)
        return returned_chunk_bytes


def test_unreadable_directory_aborts_cleanup_before_deletion(tmp_path, monkeypatch):
    protected_directory_path = tmp_path / "unreadable"
    protected_directory_path.mkdir()
    original_file_path = tmp_path / "keep"
    original_file_path.write_bytes(b"original")
    original_directory_scan = local_filesystem_operations.os.scandir

    def scan_readable_directory(requested_directory_path):
        """Deny traversal of one nested directory.

        Args:
            requested_directory_path: Entry selected by the filesystem walker.
        """
        if Path(requested_directory_path) == protected_directory_path:
            raise PermissionError("Access denied")
        return original_directory_scan(requested_directory_path)

    with monkeypatch.context() as scan_permission_patch:
        scan_permission_patch.setattr(local_filesystem_operations.os, "scandir", scan_readable_directory)
        with pytest.raises(PermissionError, match="Access denied"):
            local_filesystem_operations.remove_directory_tree_without_links(tmp_path)
    assert protected_directory_path.is_dir()
    assert original_file_path.read_bytes() == b"original"


def test_file_read_rejects_numeric_overflow(tmp_path):
    state_document_path = tmp_path / "state.json"
    state_document_path.write_bytes(b'{"value":1e999}')
    with pytest.raises(ValueError):
        local_filesystem_operations.read_json_document(state_document_path)


@pytest.mark.parametrize("invalid_json_number", [math.nan, math.inf, -math.inf])
def test_invalid_numbers_never_reach_publication(tmp_path, invalid_json_number):
    with pytest.raises(ValueError):
        local_filesystem_operations.write_atomic_json(tmp_path / "state.json", {"values": [invalid_json_number]})
    assert not list(tmp_path.iterdir())


def test_json_limits_count_encoded_bytes_and_preserve_previous_value(tmp_path):
    state_document_path = tmp_path / "state.json"
    state_payload_mapping = {"frames": [{"name": "星云.fit", "gain": 1.25}]}
    local_filesystem_operations.write_atomic_json(state_document_path, state_payload_mapping)
    encoded_document_size_bytes = state_document_path.stat().st_size
    assert encoded_document_size_bytes > len(state_document_path.read_text(encoding="utf-8"))
    local_filesystem_operations.write_atomic_json(
        state_document_path,
        state_payload_mapping,
        maximum_document_bytes=encoded_document_size_bytes,
    )
    assert (
        local_filesystem_operations.read_json_document(
            state_document_path,
            maximum_document_bytes=encoded_document_size_bytes,
        )
        == state_payload_mapping
    )
    with pytest.raises(ValueError):
        local_filesystem_operations.read_json_document(
            state_document_path,
            maximum_document_bytes=encoded_document_size_bytes - 1,
        )
    with pytest.raises(ValueError):
        local_filesystem_operations.write_atomic_json(
            state_document_path,
            state_payload_mapping,
            maximum_document_bytes=encoded_document_size_bytes - 1,
        )
    assert local_filesystem_operations.read_json_document(state_document_path) == state_payload_mapping


def test_json_read_enforces_cumulative_budget_across_short_reads(tmp_path, monkeypatch):
    """Stop immediately when short reads cumulatively exceed the byte budget."""
    chunked_binary_stream = ChunkedBytesStream((b'{"a"', b": 12", b"345}"))
    monkeypatch.setattr(
        Path,
        "open",
        lambda opened_document_path, requested_access_mode: chunked_binary_stream,
    )
    with pytest.raises(ValueError, match="exceeds byte limit"):
        local_filesystem_operations.read_json_document(tmp_path / "oversized.json", maximum_document_bytes=8)
    assert chunked_binary_stream.requested_read_byte_counts == [9, 5, 1]
    assert chunked_binary_stream.consumed_byte_count == 9


def test_json_read_assembles_short_reads_within_budget(tmp_path, monkeypatch):
    """Assemble partial reads until EOF while staying inside the byte budget."""
    chunked_binary_stream = ChunkedBytesStream((b'{"a"', b": 1", b"}"))
    monkeypatch.setattr(
        Path,
        "open",
        lambda opened_document_path, requested_access_mode: chunked_binary_stream,
    )
    assert local_filesystem_operations.read_json_document(tmp_path / "short.json", maximum_document_bytes=8) == {"a": 1}
    assert chunked_binary_stream.requested_read_byte_counts == [9, 5, 2, 1]
    assert chunked_binary_stream.consumed_byte_count == 8


def test_negative_json_limit_is_rejected_before_io(tmp_path):
    missing_document_path = tmp_path / "missing.json"
    with pytest.raises(ValueError, match="Negative byte limit"):
        local_filesystem_operations.read_json_document(missing_document_path, maximum_document_bytes=-1)
    with pytest.raises(ValueError, match="Negative byte limit"):
        local_filesystem_operations.write_atomic_json(missing_document_path, {}, maximum_document_bytes=-1)
    assert not missing_document_path.exists()


def build_windows_permission_error(windows_error_code: int) -> PermissionError:
    """Create a Windows-style operating system failure for retry tests.

    Args:
        windows_error_code: Native Windows error number attached to the failure.
    """
    windows_permission_failure = PermissionError("Access denied")
    windows_permission_failure.winerror = windows_error_code
    return windows_permission_failure


@pytest.fixture
def windows_sharing_platform(monkeypatch):
    """Enable native Windows sharing-error classification for retry tests."""
    monkeypatch.setattr(local_filesystem_driver, "is_windows_platform", lambda: True)


def test_retry_returns_result_after_transient_locks(windows_sharing_platform, monkeypatch):
    monkeypatch.setattr(local_filesystem_operations.time, "sleep", Mock())
    retried_file_operation = Mock(
        side_effect=[
            build_windows_permission_error(32),
            build_windows_permission_error(33),
            42,
        ]
    )
    assert local_filesystem_operations.retry_file_operation(retried_file_operation) == 42


def test_retry_is_bounded_and_propagates_last_failure(windows_sharing_platform, monkeypatch):
    elapsed_retry_seconds = 0.0
    recorded_retry_failures = []

    def record_retry_elapsed_seconds(retry_delay_seconds):
        """Advance the test clock without sleeping.

        Args:
            retry_delay_seconds: Scheduled retry delay added to the synthetic clock.
        """
        nonlocal elapsed_retry_seconds
        elapsed_retry_seconds += retry_delay_seconds

    def run_bounded_retry_operation():
        """Fail each attempt with a distinguishable exception."""
        # A test watchdog, independent of the production retry schedule.
        if elapsed_retry_seconds > 10 or len(recorded_retry_failures) >= 100:
            pytest.fail("Retry did not terminate")
        recorded_retry_failures.append(build_windows_permission_error(32))
        raise recorded_retry_failures[-1]

    monkeypatch.setattr(
        local_filesystem_operations.time,
        "sleep",
        record_retry_elapsed_seconds,
    )
    with pytest.raises(PermissionError) as captured_permission_error:
        local_filesystem_operations.retry_file_operation(run_bounded_retry_operation)
    assert len(recorded_retry_failures) > 1
    assert elapsed_retry_seconds > 0
    assert captured_permission_error.value is recorded_retry_failures[-1]


@pytest.mark.parametrize(
    "permanent_operation_error",
    [
        build_windows_permission_error(5),
        FileNotFoundError(),
        FileExistsError(),
    ],
)
def test_permanent_errors_are_not_retried(windows_sharing_platform, permanent_operation_error):
    failing_file_operation = Mock(side_effect=permanent_operation_error)
    with pytest.raises(type(permanent_operation_error)):
        local_filesystem_operations.retry_file_operation(failing_file_operation)
    failing_file_operation.assert_called_once()


def test_cancellation_stops_retry(windows_sharing_platform, monkeypatch):
    monkeypatch.setattr(local_filesystem_operations.time, "sleep", Mock())
    interrupted_file_operation = Mock(
        side_effect=[
            build_windows_permission_error(32),
            InterruptedError(),
            42,
        ]
    )
    with pytest.raises(InterruptedError):
        local_filesystem_operations.retry_file_operation(interrupted_file_operation)
