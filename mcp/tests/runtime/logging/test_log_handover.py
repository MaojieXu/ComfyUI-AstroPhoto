"""Handover of MCP log events from the pre-ready buffer to the opened data root."""

import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Thread

import pytest
from filelock import Timeout

from astrophoto_mcp.runtime import runlog
from astrophoto_mcp.runtime.runlog import RunLog

MCP_SRC = Path(__file__).resolve().parents[3] / "src"


@contextmanager
def running(log):
    """Run one log writer thread without the lifespan start and finish events."""
    thread = Thread(target=log.write, name="test-mcp-log", daemon=True)
    thread.start()
    try:
        yield
    finally:
        log.stopping.set()
        thread.join(5)
        assert not thread.is_alive()


def wait_for(predicate, timeout=10.0):
    """Poll until the predicate holds; fail instead of sleeping a fixed delay."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    pytest.fail("condition was not reached before the timeout")


def written_events(root):
    """Return the events of every closed MCP log file under one data root."""
    files = sorted((root / "runtime" / "logs" / "mcp").glob("*.jsonl"))
    assert files
    return [json.loads(line) for path in files for line in path.read_text("utf-8").splitlines()]


def log_text(root):
    """Return the text of every closed or active MCP log file under one data root."""
    directory = root / "runtime" / "logs" / "mcp"
    return "".join(path.read_text("utf-8") for pattern in ("*.jsonl", "*.jsonl.active")
                   for path in directory.glob(pattern))


def start_child(tmp_path, script, *arguments):
    """Run a real child interpreter that imports this package from the repository."""
    source = tmp_path / "child.py"
    source.write_text(script, encoding="utf-8")
    return subprocess.Popen(
        [sys.executable, str(source), *(str(argument) for argument in arguments)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        env=dict(os.environ, PYTHONPATH=str(MCP_SRC)),
    )


def test_buffered_events_do_not_create_the_data_root(tmp_path):
    root = tmp_path / ".astrophoto"
    log = RunLog(root, root_provider=lambda: None)
    with running(log):
        for index in range(5):
            log.record("mcp.tool", "buffered", "finished", call_id=f"pre-{index}")
        wait_for(lambda: len(log.buffer) == 5)
        assert not root.exists()
    assert not root.exists() and list(tmp_path.iterdir()) == []
    # Records that never reached a ready root stay in memory and are lost on exit.
    assert len(log.buffer) == 5


def test_handover_writes_buffered_events_before_later_ones(tmp_path):
    root = tmp_path / ".astrophoto"
    root.mkdir()
    opened = []
    log = RunLog(root, root_provider=lambda: root if opened else None)
    with running(log):
        for index in range(12):
            log.record("mcp.tool", "buffered", "finished", call_id=f"pre-{index}")
        wait_for(lambda: len(log.buffer) == 12)
        assert not (root / "runtime").exists()
        opened.append(True)
        for index in range(3):
            log.record("mcp.tool", "ready", "finished", call_id=f"post-{index}")
        wait_for(lambda: not log.buffer and log.queue.empty())
    events = written_events(root)
    assert [event["call_id"] for event in events] == [f"pre-{index}" for index in range(12)] + [
        f"post-{index}" for index in range(3)]
    assert not list((root / "runtime" / "logs" / "mcp").glob("*.active"))


def test_handover_keeps_buffered_events_and_retries_after_a_failed_write(tmp_path, monkeypatch):
    root = tmp_path / ".astrophoto"
    root.mkdir()
    attempts, append = [], runlog.LogFiles.append

    def flaky_append(self, data):
        attempts.append(data)
        if len(attempts) == 1:
            raise Timeout("log retention lock is held by another writer")
        append(self, data)

    monkeypatch.setattr(runlog.LogFiles, "append", flaky_append)
    opened = []
    log = RunLog(root, root_provider=lambda: root if opened else None)
    with running(log):
        log.record("mcp.tool", "buffered", "finished", call_id="pre-0")
        wait_for(lambda: len(log.buffer) == 1)
        opened.append(True)
        wait_for(lambda: len(attempts) == 2 and not log.buffer)
    events = written_events(root)
    assert [event["call_id"] for event in events] == ["pre-0"]
    assert len(attempts) == 2


def test_shutdown_stops_retrying_when_handover_keeps_failing(tmp_path, monkeypatch):
    root = tmp_path / ".astrophoto"
    root.mkdir()
    attempts = []

    def failing_append(self, data):
        attempts.append(data)
        raise Timeout("log retention lock is held by another writer")

    monkeypatch.setattr(runlog.LogFiles, "append", failing_append)
    log = RunLog(root, root_provider=lambda: root)
    thread = Thread(target=log.write, name="test-mcp-log", daemon=True)
    thread.start()
    try:
        log.record("mcp.tool", "buffered", "finished", call_id="pre-0")
        wait_for(lambda: attempts)
    finally:
        log.stopping.set()
        thread.join(5)
    assert not thread.is_alive()
    stopped_attempts = len(attempts)
    time.sleep(0.05)
    assert len(attempts) == stopped_attempts


def test_buffer_overflow_discards_the_oldest_events_and_reports_the_count(tmp_path, monkeypatch):
    root = tmp_path / ".astrophoto"
    root.mkdir()
    monkeypatch.setattr(runlog, "MAX_BUFFERED_RECORDS", 4)
    warnings = []
    monkeypatch.setattr(RunLog, "diagnose", lambda self, message: warnings.append(message))
    opened = []
    log = RunLog(root, root_provider=lambda: root if opened else None)
    with running(log):
        for index in range(10):
            log.record("mcp.tool", "buffered", "finished", call_id=f"pre-{index}")
        wait_for(lambda: len(log.buffer) == 4 and log.buffered_dropped == 6)
        opened.append(True)
        wait_for(lambda: not log.buffer and log.queue.empty())
    assert warnings == ["log buffer is full before the data root is ready; the oldest events were discarded"]
    events = written_events(root)
    assert events[0]["event"] == "events.dropped"
    assert events[0]["outcome"] == "partial" and events[0]["dropped"] == 6
    assert [event["call_id"] for event in events[1:]] == [f"pre-{index}" for index in range(6, 10)]


def test_buffer_byte_limit_discards_the_oldest_events(tmp_path, monkeypatch):
    root = tmp_path / ".astrophoto"
    root.mkdir()
    monkeypatch.setattr(runlog, "MAX_BUFFERED_BYTES", 512)
    opened = []
    log = RunLog(root, root_provider=lambda: root if opened else None)
    with running(log):
        for index in range(10):
            log.record("mcp.tool", "buffered", "finished", call_id=f"pre-{index}", padding="x" * 100)
        wait_for(lambda: log.buffered_dropped > 0 and len(log.buffer) < 10)
        assert log.buffer_bytes <= 512
        opened.append(True)
        wait_for(lambda: not log.buffer and log.queue.empty())
    events = written_events(root)
    remaining = [event["call_id"] for event in events[1:]]
    assert events[0]["event"] == "events.dropped"
    assert events[0]["dropped"] + len(remaining) == 10
    assert remaining == [f"pre-{index}" for index in range(10 - len(remaining), 10)]


def test_events_are_buffered_again_after_the_root_closes_and_written_on_reopen(tmp_path):
    root = tmp_path / ".astrophoto"
    root.mkdir()
    state, polls = [], []

    def provider():
        root_value = root if state else None
        polls.append(root_value)
        return root_value

    log = RunLog(root, root_provider=provider)
    with running(log):
        state.append(True)
        log.record("mcp.tool", "first", "finished", call_id="one")
        wait_for(lambda: '"call_id":"one"' in log_text(root))
        state.clear()
        seen = len(polls)
        wait_for(lambda: len(polls) > seen and polls[-1] is None)
        log.record("mcp.tool", "second", "finished", call_id="two")
        wait_for(lambda: len(log.buffer) == 1)
        state.append(True)
        log.record("mcp.tool", "third", "finished", call_id="three")
        wait_for(lambda: not log.buffer and log.queue.empty())
    assert [event["call_id"] for event in written_events(root)] == ["one", "two", "three"]


CHILD_BUFFERS = """
import sys, time
from pathlib import Path
from threading import Thread
from astrophoto_mcp.runtime.runlog import RunLog

log = RunLog(Path(sys.argv[1]), root_provider=lambda: None)
Thread(target=log.write, daemon=True).start()
for index in range(5):
    log.record("mcp.tool", "buffered", "finished", call_id=f"pre-{index}")
deadline = time.monotonic() + 10
while len(log.buffer) != 5 and time.monotonic() < deadline:
    time.sleep(0.01)
print("buffered", flush=True)
sys.stdin.read()
"""


def test_killed_process_loses_buffered_events_without_creating_the_data_root(tmp_path):
    root = tmp_path / "user" / ".astrophoto"
    process = start_child(tmp_path, CHILD_BUFFERS, root)
    try:
        assert process.stdout.readline().strip() == "buffered"
        assert not (tmp_path / "user").exists()
        process.kill()
        process.communicate(timeout=20)
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=20)
    assert process.returncode not in (0, None)
    assert not (tmp_path / "user").exists()


CHILD_HANDOVER = """
import sys, time
from pathlib import Path
from threading import Thread
from astrophoto_mcp.runtime.runlog import RunLog

root, opened = Path(sys.argv[1]), Path(sys.argv[2])
log = RunLog(root, root_provider=lambda: root if opened.exists() else None)
thread = Thread(target=log.write, daemon=True)
thread.start()
for index in range(4):
    log.record("mcp.tool", "buffered", "finished", call_id=f"pre-{index}")
deadline = time.monotonic() + 10
while len(log.buffer) != 4 and time.monotonic() < deadline:
    time.sleep(0.01)
print("buffered", flush=True)
deadline = time.monotonic() + 10
while (log.buffer or not log.queue.empty()) and time.monotonic() < deadline:
    time.sleep(0.01)
print("flushed", flush=True)
log.stopping.set()
thread.join(5)
sys.exit(0 if not thread.is_alive() else 3)
"""


def test_handover_writes_from_a_separate_process_once_the_root_is_opened(tmp_path):
    root = tmp_path / "user" / ".astrophoto"
    opened = tmp_path / "opened"
    process = start_child(tmp_path, CHILD_HANDOVER, root, opened)
    try:
        assert process.stdout.readline().strip() == "buffered"
        assert not (tmp_path / "user").exists()
        root.mkdir(parents=True)
        opened.write_text("1", encoding="utf-8")
        assert process.stdout.readline().strip() == "flushed"
        process.communicate(timeout=20)
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=20)
    assert process.returncode == 0, process.stderr.read() if process.stderr else ""
    assert [event["call_id"] for event in written_events(root)] == [f"pre-{index}" for index in range(4)]
