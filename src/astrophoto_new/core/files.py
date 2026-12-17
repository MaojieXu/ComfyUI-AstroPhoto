"""Synchronous file primitives for caller-validated destinations."""

import json
import math
import os
import tempfile
import time
from collections.abc import Callable, Mapping
from pathlib import Path


def retry_file_operation[T](operation: Callable[[], T]) -> T:
    """Retry sharing and lock violations only. The caller can check cancellation on each attempt."""
    for delay in (0.05, 0.1, 0.2, 0.4):
        try:
            return operation()
        except PermissionError as exc:
            if getattr(exc, "winerror", None) not in (32, 33):
                raise
            time.sleep(delay)
    return operation()


def rename_noreplace(source: Path, destination: Path) -> None:
    """Publish a file or directory without a check-then-rename race."""
    if os.name != "nt":
        raise NotImplementedError("Non-replacing rename requires Windows")
    os.rename(source, destination)


def write_bytes_atomic(path: Path, content: bytes, *, replace: bool = True) -> None:
    """Stage small payloads beside the destination. The caller owns the parent directory."""
    stream = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".ap-", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        publish = os.replace if replace else rename_noreplace
        retry_file_operation(lambda: publish(temporary, path))
    except BaseException as exc:
        try:
            temporary.unlink(missing_ok=True)
        except OSError as cleanup:
            exc.add_note(f"Temporary file cleanup failed: {cleanup}")
        raise


def _finite_number(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Expected a finite JSON number")
    return number


def _check_limit(max_bytes: int | None) -> None:
    if max_bytes is not None and max_bytes < 0:
        raise ValueError("Negative byte limit")


def read_json(path: Path, *, max_bytes: int | None = None) -> dict[str, object]:
    _check_limit(max_bytes)
    with path.open("rb") as stream:
        content = stream.read() if max_bytes is None else stream.read(max_bytes + 1)
    if max_bytes is not None and len(content) > max_bytes:
        raise ValueError("JSON exceeds byte limit")
    result = json.loads(content.decode("utf-8"), parse_constant=_finite_number, parse_float=_finite_number)
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object")
    return result


def write_json_atomic(path: Path, data: Mapping[str, object], *, replace: bool = True, max_bytes: int | None = None) -> None:
    _check_limit(max_bytes)
    if not isinstance(data, Mapping):
        raise ValueError("Expected a JSON object")
    content = json.dumps(dict(data), ensure_ascii=False, allow_nan=False).encode("utf-8")
    if max_bytes is not None and len(content) > max_bytes:
        raise ValueError("JSON exceeds byte limit")
    write_bytes_atomic(path, content, replace=replace)
