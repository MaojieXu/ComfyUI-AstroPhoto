import math
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest

from astrophoto_new.core import files


def test_file_read_rejects_numeric_overflow(tmp_path):
    path = tmp_path / "state.json"
    path.write_bytes(b'{"value":1e999}')
    with pytest.raises(ValueError):
        files.read_json(path)


@pytest.mark.parametrize("number", [math.nan, math.inf, -math.inf])
def test_invalid_numbers_never_reach_publication(tmp_path, number):
    with pytest.raises(ValueError):
        files.write_json_atomic(tmp_path / "state.json", {"values": [number]})
    assert not list(tmp_path.iterdir())


def test_json_limits_count_encoded_bytes_and_preserve_previous_value(tmp_path):
    path = tmp_path / "state.json"
    data = {"frames": [{"name": "星云.fit", "gain": 1.25}]}
    files.write_json_atomic(path, data)
    size = path.stat().st_size
    assert size > len(path.read_text(encoding="utf-8"))
    files.write_json_atomic(path, data, max_bytes=size)
    assert files.read_json(path, max_bytes=size) == data
    with pytest.raises(ValueError):
        files.read_json(path, max_bytes=size - 1)
    with pytest.raises(ValueError):
        files.write_json_atomic(path, data, max_bytes=size - 1)
    assert files.read_json(path) == data


def test_json_read_stops_after_first_excess_byte(tmp_path, monkeypatch):
    class BudgetedStream(BytesIO):
        def read(self, size=-1):
            assert 0 < size <= 9
            return super().read(size)

    monkeypatch.setattr(Path, "open", lambda path, mode: BudgetedStream(b'{"value": 123456789}'))
    with pytest.raises(ValueError, match="exceeds byte limit"):
        files.read_json(tmp_path / "oversized.json", max_bytes=8)


def test_negative_json_limit_is_rejected_before_io(tmp_path):
    path = tmp_path / "missing.json"
    with pytest.raises(ValueError, match="Negative byte limit"):
        files.read_json(path, max_bytes=-1)
    with pytest.raises(ValueError, match="Negative byte limit"):
        files.write_json_atomic(path, {}, max_bytes=-1)
    assert not path.exists()


def windows_error(code: int) -> PermissionError:
    error = PermissionError("Access denied")
    error.winerror = code
    return error


def test_retry_returns_result_after_transient_locks(monkeypatch):
    monkeypatch.setattr(files.time, "sleep", Mock())
    operation = Mock(side_effect=[windows_error(32), windows_error(33), 42])
    assert files.retry_file_operation(operation) == 42


def test_retry_is_bounded_and_propagates_last_failure(monkeypatch):
    elapsed = 0.0
    failures = []

    def advance(delay):
        nonlocal elapsed
        elapsed += delay

    def operation():
        # A test watchdog, independent of the production retry schedule.
        if elapsed > 10 or len(failures) >= 100:
            pytest.fail("Retry did not terminate")
        failures.append(windows_error(32))
        raise failures[-1]

    monkeypatch.setattr(files.time, "sleep", advance)
    with pytest.raises(PermissionError) as caught:
        files.retry_file_operation(operation)
    assert len(failures) > 1
    assert elapsed > 0
    assert caught.value is failures[-1]


@pytest.mark.parametrize("error", [windows_error(5), FileNotFoundError(), FileExistsError()])
def test_permanent_errors_are_not_retried(error):
    operation = Mock(side_effect=error)
    with pytest.raises(type(error)):
        files.retry_file_operation(operation)
    operation.assert_called_once()


def test_cancellation_stops_retry(monkeypatch):
    monkeypatch.setattr(files.time, "sleep", Mock())
    operation = Mock(side_effect=[windows_error(32), InterruptedError(), 42])
    with pytest.raises(InterruptedError):
        files.retry_file_operation(operation)
