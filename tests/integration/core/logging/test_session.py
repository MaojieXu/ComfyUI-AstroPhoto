"""Verify runtime session logging writes, failure handling, and retention."""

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
from tests.support.logging import read_session_snapshot

from astrophoto.core.config import RuntimeAppSettings, RuntimeLoggingSettings
from astrophoto.core.config.system import RuntimeSystemSettings
from astrophoto.core.filesystem import local_filesystem_driver
from astrophoto.core.logging import RuntimeLogHandler, configure_runtime_logging, get_module_logger, setup


def read_session_entries(runtime_log_handler: RuntimeLogHandler) -> list[dict[str, object]]:
    """Decode complete JSON log records from the current session snapshot."""
    return [json.loads(encoded_log_line) for encoded_log_line in read_session_snapshot(runtime_log_handler)[1].decode("utf-8").splitlines()]


def test_idempotent_setup_is_local_and_releases_handle(runtime_app_settings):
    root_python_logger = logging.getLogger()
    original_logging_state = (
        root_python_logger.level,
        root_python_logger.handlers.copy(),
        structlog.get_config().copy(),
    )
    runtime_module_logger = get_module_logger(__name__)
    application_runtime_id = str(uuid4())
    runtime_log_session = configure_runtime_logging(runtime_app_settings, application_runtime_id.upper().replace("-", ""))
    try:
        assert runtime_log_session.application_runtime_id == application_runtime_id
        assert configure_runtime_logging(runtime_app_settings, application_runtime_id) is runtime_log_session
        assert not logging.getLogger("astrophoto.session").propagate
        runtime_module_logger.debug("hidden.debug")
        runtime_module_logger.info("backend.started")
        (rendered_log_record,) = read_session_entries(runtime_log_session)
        assert rendered_log_record["event_name"] == "backend.started"
        assert rendered_log_record["attributes"]["runtime_id"] == application_runtime_id
        assert read_session_snapshot(runtime_log_session)[0] == runtime_log_session.session_log_path.name
        assert list(runtime_app_settings.library_root_path.iterdir()) == [runtime_app_settings.library_root_path / "logs"]
        assert runtime_log_session.is_session_available
    finally:
        runtime_log_session.close()
    assert not runtime_log_session.is_session_available
    preserved_log_bytes = runtime_log_session.session_log_path.read_bytes()
    runtime_module_logger.warning("after.close")
    assert runtime_log_session.session_log_path.read_bytes() == preserved_log_bytes
    runtime_log_session.session_log_path.unlink()
    assert (
        root_python_logger.level,
        root_python_logger.handlers,
        structlog.get_config(),
    ) == original_logging_state


def test_concurrent_writes_and_snapshots_have_complete_lines(runtime_log_session):
    concurrent_module_logger = get_module_logger("test.concurrent")

    def write_log_entry(concurrent_write_index):
        """Append one concurrent log event and periodically inspect complete snapshots.

        Args:
            concurrent_write_index: Worker-specific count recorded in the emitted log event.
        """
        concurrent_module_logger.info("asset.imported", file_count=concurrent_write_index)
        if concurrent_write_index % 10 == 0:
            assert read_session_entries(runtime_log_session)

    with ThreadPoolExecutor(max_workers=6) as concurrent_executor_pool:
        list(concurrent_executor_pool.map(write_log_entry, range(60)))
    assert sorted(
        rendered_log_record["attributes"]["file_count"] for rendered_log_record in read_session_entries(runtime_log_session)
    ) == list(range(60))


def test_invalid_events_fall_back_without_suppressing_valid_writes(runtime_log_session, capsys):
    isolated_module_logger = get_module_logger("test")
    isolated_module_logger.error("invalid\nmessage")
    isolated_module_logger.error("invalid name")
    isolated_module_logger.info("frontend.error", source="frontend")
    fallback_console_output = capsys.readouterr().err
    assert fallback_console_output.count("stage=render_event event=invalid exception=ValueError") == 2
    assert "message" not in fallback_console_output
    (rendered_log_record,) = read_session_entries(runtime_log_session)
    assert rendered_log_record["event_name"] == "frontend.error"
    assert rendered_log_record["source"] == "frontend"


def test_logger_exception_does_not_export_the_exception_or_stack(runtime_log_session):
    try:
        raise ValueError("private-token")
    except ValueError as private_token_error:
        get_module_logger("test").exception("storage.failed", error=private_token_error)
    (rendered_log_record,) = read_session_entries(runtime_log_session)
    assert rendered_log_record["severity_text"] == "ERROR"
    assert "private-token" not in str(rendered_log_record) and "Traceback" not in str(rendered_log_record)


def test_unwritable_directory_uses_filtered_console_fallback(runtime_app_settings, capsys):
    runtime_app_settings.library_root_path.write_bytes(b"occupied")
    unavailable_log_handler = configure_runtime_logging(runtime_app_settings, str(uuid4()))
    unavailable_module_logger = get_module_logger("test")
    try:
        assert not unavailable_log_handler.is_session_available
        unavailable_module_logger.info("frontend.error", source="frontend", token="private-token")
        fallback_console_output = capsys.readouterr().err
        assert "frontend.error" in fallback_console_output and "private-token" not in fallback_console_output
        unavailable_module_logger.error("storage.failed", error=ValueError("private-path"))
        logger_console_error = capsys.readouterr().err
        assert "storage.failed" in logger_console_error
        assert "private-" not in logger_console_error
        with pytest.raises(OSError):
            read_session_snapshot(unavailable_log_handler)
    finally:
        unavailable_log_handler.close()


@pytest.mark.parametrize("injected_failure_mode", ["partial", "short", "flush"])
def test_io_failure_retires_the_stream_permanently(runtime_log_session, capsys, injected_failure_mode):
    runtime_module_logger = get_module_logger("test")
    runtime_module_logger.info("host.started")
    assert read_session_entries(runtime_log_session)[0]["event_name"] == "host.started"
    original_session_stream = runtime_log_session._session_log_stream
    wrapped_session_stream = Mock(wraps=original_session_stream)

    def write_partial_payload(encoded_log_payload):
        """Write a short prefix and then return or raise according to the injected fault.

        Args:
            encoded_log_payload: Encoded session log bytes supplied to the failing writer.
        """
        written_byte_count = original_session_stream.write(encoded_log_payload[:7])
        if injected_failure_mode == "short":
            return written_byte_count
        raise OSError("sensitive text")

    if injected_failure_mode == "flush":
        wrapped_session_stream.flush.side_effect = OSError("sensitive text")
    else:
        wrapped_session_stream.write.side_effect = write_partial_payload
    runtime_log_session._session_log_stream = wrapped_session_stream
    runtime_module_logger.error("frontend.error", token="private-token")
    retirement_console_text = capsys.readouterr().err
    assert "frontend.error" in retirement_console_text
    assert ("stage=flush_session" if injected_failure_mode == "flush" else "stage=write_session") in retirement_console_text
    assert "sensitive text" not in retirement_console_text and "private-token" not in retirement_console_text
    assert original_session_stream.closed and not runtime_log_session.is_session_available
    bytes_after_failure = runtime_log_session.session_log_path.read_bytes()
    runtime_module_logger.warning("storage.failed", token="private-token")
    runtime_module_logger.info("storage.ready")
    assert not runtime_log_session.is_session_available
    assert runtime_log_session.session_log_path.read_bytes() == bytes_after_failure
    with pytest.raises(OSError):
        read_session_snapshot(runtime_log_session)
    later_console_text = capsys.readouterr().err
    assert "storage.failed" in later_console_text and "storage.ready" in later_console_text
    assert "sensitive text" not in later_console_text and "private-token" not in later_console_text


def test_failed_reconfiguration_preserves_previous_session(runtime_log_session, runtime_app_settings, tmp_path):
    with pytest.raises(ValueError):
        configure_runtime_logging(runtime_app_settings, "invalid")
    occupied_home_path = tmp_path / "occupied"
    occupied_home_path.touch()
    with pytest.raises(OSError):
        configure_runtime_logging(
            runtime_app_settings.model_copy(update={"library_root_path": occupied_home_path}),
            str(uuid4()),
        )
    get_module_logger("test").info("previous.active")
    assert read_session_entries(runtime_log_session)[0]["event_name"] == "previous.active"


def test_existing_logger_follows_replacement_session(runtime_log_session, runtime_app_settings):
    existing_module_logger = get_module_logger("test")
    existing_module_logger.info("first.event")
    previous_session_bytes = runtime_log_session.session_log_path.read_bytes()
    replacement_log_handler = configure_runtime_logging(runtime_app_settings, str(uuid4()))
    try:
        existing_module_logger.info("second.event")
        assert not runtime_log_session.is_session_available and runtime_log_session.session_log_path.read_bytes() == previous_session_bytes
        (rendered_log_record,) = read_session_entries(replacement_log_handler)
        assert rendered_log_record["event_name"] == "second.event"
        assert rendered_log_record["attributes"]["runtime_id"] == replacement_log_handler.application_runtime_id
    finally:
        replacement_log_handler.close()


def test_inflight_event_falls_back_once_with_original_runtime(runtime_log_session, runtime_app_settings, monkeypatch, capsys):
    render_completed_event, render_resume_event = Event(), Event()
    original_render_function = setup.render_log_event
    inflight_module_logger = get_module_logger("test.concurrent")

    def render_with_pause(*render_call_parameters):
        """Render one event before waiting for the replacement session to install.

        Args:
            *render_call_parameters: Positional arguments forwarded to the original renderer.
        """
        rendered_event_line = original_render_function(*render_call_parameters)
        render_completed_event.set()
        if not render_resume_event.wait(timeout=10):
            raise TimeoutError("Session was not replaced")
        return rendered_event_line

    monkeypatch.setattr(setup, "render_log_event", render_with_pause)
    replacement_log_handler = None
    try:
        with ThreadPoolExecutor(max_workers=1) as single_worker_executor:
            inflight_worker_future = single_worker_executor.submit(
                inflight_module_logger.info,
                "operation.queued",
                operation_id="inflight",
                token="secret-token",
            )
            try:
                assert render_completed_event.wait(timeout=10)
                replacement_log_handler = configure_runtime_logging(runtime_app_settings, str(uuid4()))
            finally:
                render_resume_event.set()
            inflight_worker_future.result(timeout=10)
        fallback_console_output = capsys.readouterr().err
        assert fallback_console_output.count("operation.queued") == 1
        assert (
            runtime_log_session.application_runtime_id in fallback_console_output
            and replacement_log_handler.application_runtime_id not in fallback_console_output
        )
        assert "secret-token" not in fallback_console_output
        assert not runtime_log_session.session_log_path.read_bytes() and not read_session_entries(replacement_log_handler)
    finally:
        if replacement_log_handler is not None:
            replacement_log_handler.close()


def test_rotation_counts_the_previous_session_among_ten_closed_files(runtime_app_settings, runtime_log_session, monkeypatch):
    closed_session_paths = [
        runtime_log_session.session_log_path.parent / f"astrophoto-20010101T0000{session_file_index:02}Z-{uuid4()}.jsonl"
        for session_file_index in range(10)
    ]
    for closed_session_path in closed_session_paths:
        closed_session_path.touch()
    replaced_log_path = runtime_log_session.session_log_path.parent / f"astrophoto-20000101T000000Z-{uuid4()}.jsonl"
    replaced_log_path.touch()
    probe_closed_log = local_filesystem_driver.probe_exclusive_file

    def probe_then_replace_log(candidate_log_path):
        """Replace an expired log after the exclusive probe releases its handle.

        Args:
            candidate_log_path: Session file selected during the retention scan.
        """
        probe_closed_log(candidate_log_path)
        if candidate_log_path == replaced_log_path:
            external_log_path = candidate_log_path.with_suffix(".tmp")
            external_log_path.write_bytes(b"external")
            external_log_path.replace(candidate_log_path)

    monkeypatch.setattr(local_filesystem_driver, "probe_exclusive_file", probe_then_replace_log)
    replacement_log_handler = configure_runtime_logging(runtime_app_settings, str(uuid4()))
    try:
        assert not runtime_log_session.is_session_available and replacement_log_handler.is_session_available
        assert set(runtime_log_session.session_log_path.parent.iterdir()) == {
            runtime_log_session.session_log_path,
            replacement_log_handler.session_log_path,
            replaced_log_path,
            *closed_session_paths[1:],
        }
        assert replaced_log_path.read_bytes() == b"external"
    finally:
        replacement_log_handler.close()


def test_retention_reports_unexpected_failures_once(runtime_app_settings, monkeypatch, capsys):
    runtime_log_directory = runtime_app_settings.library_root_path / "logs"
    runtime_log_directory.mkdir(parents=True)
    blocked_session_paths = {runtime_log_directory / f"astrophoto-20200101T000000Z-{uuid4()}.jsonl" for _ in range(2)}
    for blocked_session_path in blocked_session_paths:
        blocked_session_path.touch()
    original_lstat_function = Path.lstat

    def read_path_metadata(inspected_log_path):
        """Raise a permission failure for blocked paths and delegate other lookups.

        Args:
            inspected_log_path: Session path queried by retention while scanning closed logs.
        """
        if inspected_log_path in blocked_session_paths:
            raise PermissionError("private directory")
        return original_lstat_function(inspected_log_path)

    monkeypatch.setattr(Path, "lstat", read_path_metadata)
    configured_log_handler = configure_runtime_logging(runtime_app_settings, str(uuid4()))
    try:
        assert configured_log_handler.is_session_available
        pruning_console_text = capsys.readouterr().err
        assert pruning_console_text.count("stage=prune_sessions") == 1
        assert "failures=2" in pruning_console_text and "private directory" not in pruning_console_text
    finally:
        configured_log_handler.close()


def test_pruning_preserves_history_when_exclusive_handles_are_unsupported(tmp_path, monkeypatch, capsys):
    """Keep old logs when the platform cannot prove no writer holds them."""
    runtime_log_directory = tmp_path / "logs"
    runtime_log_directory.mkdir()
    historical_session_log_path = runtime_log_directory / f"astrophoto-20000101T000000Z-{uuid4()}.jsonl"
    historical_session_log_path.write_bytes(b"history")
    monkeypatch.setattr(local_filesystem_driver, "is_windows_platform", lambda: False)

    runtime_app_settings = RuntimeAppSettings(
        library_root_path=tmp_path, runtime_system_settings=RuntimeSystemSettings(logging=RuntimeLoggingSettings(retained_sessions=0))
    )
    runtime_log_handler = configure_runtime_logging(runtime_app_settings, str(uuid4()))
    try:
        assert runtime_log_handler.is_session_available
        get_module_logger("test").info("host.started")
        assert read_session_entries(runtime_log_handler)[0]["event_name"] == "host.started"
        assert historical_session_log_path.read_bytes() == b"history"
        pruning_console_text = capsys.readouterr().err
        assert pruning_console_text.count("stage=prune_sessions") == 1
        assert "exception=NotImplementedError" in pruning_console_text
    finally:
        runtime_log_handler.close()


@pytest.mark.parametrize("retained_session_count", [10, 2, 0])
def test_retention_skips_active_and_foreign_entries(tmp_path, retained_session_count):
    runtime_log_directory = tmp_path / "logs"
    runtime_log_directory.mkdir()
    runtime_app_settings = RuntimeAppSettings(library_root_path=tmp_path)
    active_log_handler = configure_runtime_logging(runtime_app_settings, str(uuid4()))
    try:
        foreign_file_path = runtime_log_directory / "user.jsonl"
        foreign_file_path.write_bytes(b"private")
        unexpected_log_directory = runtime_log_directory / f"astrophoto-20200101T000000Z-{uuid4()}.jsonl"
        unexpected_log_directory.mkdir()
        hard_link_path = runtime_log_directory / f"astrophoto-20200101T000001Z-{uuid4()}.jsonl"
        os.link(foreign_file_path, hard_link_path)
        closed_session_paths = []
        for session_file_index in reversed(range(13)):
            closed_session_path = runtime_log_directory / f"astrophoto-20010101T0000{session_file_index:02}Z-{uuid4()}.jsonl"
            closed_session_path.write_bytes(b"{}\n")
            closed_session_paths.insert(0, closed_session_path)
        session_retention_policy = (
            RuntimeLoggingSettings(retained_sessions=retained_session_count) if retained_session_count != 10 else RuntimeLoggingSettings()
        )
        current_log_handler = RuntimeLogHandler(
            runtime_log_directory,
            uuid4(),
            session_log_settings=session_retention_policy,
        )
        try:
            assert current_log_handler.is_session_available and current_log_handler.session_log_path.exists()
            get_module_logger("test.retention").info("host.startup")
            assert read_session_entries(active_log_handler)[0]["event_name"] == "host.startup"
            assert active_log_handler.session_log_path.exists()
            assert [
                retained_closed_path for retained_closed_path in closed_session_paths if retained_closed_path.exists()
            ] == closed_session_paths[len(closed_session_paths) - retained_session_count :]
            assert foreign_file_path.read_bytes() == hard_link_path.read_bytes() == b"private"
            assert unexpected_log_directory.is_dir()
        finally:
            current_log_handler.close()
    finally:
        active_log_handler.close()
