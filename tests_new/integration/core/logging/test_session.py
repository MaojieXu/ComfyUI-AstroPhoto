import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import Mock
from uuid import uuid4

import pytest
import structlog

from astrophoto_new.core.config import LoggingSettings
from astrophoto_new.core.logging import SessionLog, configure_logging, get_logger, setup


def entries(log: SessionLog) -> list[dict[str, object]]:
    return [json.loads(line) for line in log.snapshot()[1].decode("utf-8").splitlines()]


def test_idempotent_setup_is_local_and_releases_handle(settings):
    root = logging.getLogger()
    original = (root.level, root.handlers.copy(), structlog.get_config().copy())
    logger = get_logger(__name__)
    runtime_id = str(uuid4())
    session = configure_logging(settings, runtime_id)
    try:
        assert configure_logging(settings, runtime_id.upper().replace("-", "")) is session
        assert not logging.getLogger("astrophoto.session").propagate
        logger.debug("hidden.debug")
        logger.info("backend.started")
        (row,) = entries(session)
        assert row["event_name"] == "backend.started"
        assert row["attributes"]["runtime_id"] == runtime_id
        assert session.snapshot()[0] == session.path.name
        assert list(settings.data_home.iterdir()) == [settings.data_home / "logs"]
        assert session.available
    finally:
        session.close()
    assert not session.available
    before = session.path.read_bytes()
    logger.warning("after.close")
    assert session.path.read_bytes() == before
    session.path.unlink()
    assert (root.level, root.handlers, structlog.get_config()) == original


def test_concurrent_writes_and_snapshots_have_complete_lines(session):
    logger = get_logger("test.concurrent")

    def write(index):
        logger.info("asset.imported", file_count=index)
        if index % 10 == 0:
            assert entries(session)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(write, range(60)))
    assert sorted(row["attributes"]["file_count"] for row in entries(session)) == list(range(60))


def test_invalid_event_is_isolated_and_diagnostic_receipts_confirm_writes(session):
    logger = get_logger("test")
    logger.error("invalid\nmessage")
    assert not session.record("invalid name")
    assert session.record("frontend.error", source="frontend")
    (row,) = entries(session)
    assert row["source"] == "frontend"


def test_logger_exception_does_not_export_the_exception_or_stack(session):
    try:
        raise ValueError("private-token")
    except ValueError as exc:
        get_logger("test").exception("storage.failed", error=exc)
    (row,) = entries(session)
    assert row["severity_text"] == "ERROR"
    assert "private-token" not in str(row) and "Traceback" not in str(row)


def test_unwritable_directory_uses_filtered_console_fallback(settings, capsys):
    settings.data_home.write_bytes(b"occupied")
    log = configure_logging(settings, str(uuid4()))
    try:
        assert not log.available
        assert not log.record("frontend.error", token="private-token")
        first = capsys.readouterr().err
        assert "frontend.error" in first and "private-token" not in first
        get_logger("test").error("storage.failed", error=ValueError("private-path"))
        warning = capsys.readouterr().err
        assert "storage.failed" in warning
        assert "private-" not in warning
        with pytest.raises(OSError):
            log.snapshot()
    finally:
        log.close()


@pytest.mark.parametrize("fault", ["partial", "short", "flush"])
def test_io_failure_retires_the_stream_permanently(session, capsys, fault):
    assert session.record("host.started")
    stream = session._stream
    broken = Mock(wraps=stream)

    def partial_write(data):
        size = stream.write(data[:7])
        if fault == "short":
            return size
        raise OSError("sensitive text")

    if fault == "flush":
        broken.flush.side_effect = OSError("sensitive text")
    else:
        broken.write.side_effect = partial_write
    session._stream = broken
    assert not session.record("frontend.error", token="private-token")
    first = capsys.readouterr().err
    assert "frontend.error" in first
    assert ("stage=flush_session" if fault == "flush" else "stage=write_session") in first
    assert "sensitive text" not in first and "private-token" not in first
    assert stream.closed and not session.available
    at_failure = session.path.read_bytes()
    get_logger("test").warning("storage.failed", token="private-token")
    assert not session.record("storage.ready")
    assert session.path.read_bytes() == at_failure
    with pytest.raises(OSError):
        session.snapshot()
    warning = capsys.readouterr().err
    assert "storage.failed" in warning and "storage.ready" in warning
    assert "sensitive text" not in warning and "private-token" not in warning


def test_failed_reconfiguration_preserves_previous_session(session, settings, tmp_path):
    with pytest.raises(ValueError):
        configure_logging(settings, "invalid")
    blocked = tmp_path / "occupied"
    blocked.touch()
    with pytest.raises(OSError):
        configure_logging(settings.model_copy(update={"data_home": blocked}), str(uuid4()))
    get_logger("test").info("previous.active")
    assert entries(session)[0]["event_name"] == "previous.active"


def test_existing_logger_follows_replacement_session(session, settings):
    logger = get_logger("test")
    logger.info("first.event")
    before = session.path.read_bytes()
    replacement = configure_logging(settings, str(uuid4()))
    try:
        logger.info("second.event")
        assert not session.available and session.path.read_bytes() == before
        (row,) = entries(replacement)
        assert row["event_name"] == "second.event"
        assert row["attributes"]["runtime_id"] == replacement.runtime_id
    finally:
        replacement.close()


def test_inflight_event_falls_back_once_with_original_runtime(session, settings, monkeypatch, capsys):
    rendered, resume = Event(), Event()
    original = setup.render_event
    logger = get_logger("test.concurrent")

    def pause_after_render(*args):
        line = original(*args)
        rendered.set()
        if not resume.wait(timeout=10):
            raise TimeoutError("Session was not replaced")
        return line

    monkeypatch.setattr(setup, "render_event", pause_after_render)
    replacement = None
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(logger.info, "operation.queued", operation_id="inflight", token="secret-token")
            try:
                assert rendered.wait(timeout=10)
                replacement = configure_logging(settings, str(uuid4()))
            finally:
                resume.set()
            future.result(timeout=10)
        output = capsys.readouterr().err
        assert output.count("operation.queued") == 1
        assert session.runtime_id in output and replacement.runtime_id not in output
        assert "secret-token" not in output
        assert not session.path.read_bytes() and not entries(replacement)
    finally:
        if replacement is not None:
            replacement.close()


def test_rotation_counts_the_previous_session_among_ten_closed_files(settings, session):
    history = [session.path.parent / f"astrophoto-20010101T0000{i:02}Z-{uuid4()}.jsonl" for i in range(10)]
    for path in history:
        path.touch()
    replacement = configure_logging(settings, str(uuid4()))
    try:
        assert not session.available and replacement.available
        assert set(session.path.parent.iterdir()) == {session.path, replacement.path, *history[1:]}
    finally:
        replacement.close()


def test_retention_reports_unexpected_failures_once(settings, monkeypatch, capsys):
    directory = settings.data_home / "logs"
    directory.mkdir(parents=True)
    blocked = {directory / f"astrophoto-20200101T000000Z-{uuid4()}.jsonl" for _ in range(2)}
    for path in blocked:
        path.touch()
    original = Path.lstat

    def inspect(path):
        if path in blocked:
            raise PermissionError("private directory")
        return original(path)

    monkeypatch.setattr(Path, "lstat", inspect)
    log = configure_logging(settings, str(uuid4()))
    try:
        assert log.available
        warning = capsys.readouterr().err
        assert warning.count("stage=prune_sessions") == 1
        assert "failures=2" in warning and "private directory" not in warning
    finally:
        log.close()


@pytest.mark.parametrize("keep", [10, 2, 0])
def test_retention_skips_active_and_foreign_entries(tmp_path, keep):
    directory = tmp_path / "logs"
    directory.mkdir()
    active = SessionLog(directory, str(uuid4()))
    other = directory / "user.jsonl"
    other.write_bytes(b"private")
    subdir = directory / f"astrophoto-20200101T000000Z-{uuid4()}.jsonl"
    subdir.mkdir()
    link = directory / f"astrophoto-20200101T000001Z-{uuid4()}.jsonl"
    os.link(other, link)
    closed = []
    for index in reversed(range(13)):
        path = directory / f"astrophoto-20010101T0000{index:02}Z-{uuid4()}.jsonl"
        path.write_bytes(b"{}\n")
        closed.insert(0, path)
    policy = LoggingSettings(retained_sessions=keep) if keep != 10 else LoggingSettings()
    current = SessionLog(directory, str(uuid4()), settings=policy)
    try:
        assert current.available and current.path.exists()
        assert active.record("host.startup") and active.path.exists()
        assert [path for path in closed if path.exists()] == closed[len(closed) - keep :]
        assert other.read_bytes() == link.read_bytes() == b"private"
        assert subdir.is_dir()
    finally:
        current.close()
        active.close()
