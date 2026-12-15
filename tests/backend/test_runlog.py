"""Session JSONL writing and diagnostic event contracts."""

import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from astrophoto.core.errors import FailureEvidence, StorageError
from astrophoto.system.log_events import Correlation, EventFields, LogEventError, build_event
from astrophoto.system.runlog import RunLog, context
from astrophoto.system.startup_log import StartupLog

ENTRY_FIELDS = {"timestamp", "severity_text", "source", "event_name", "body", "attributes"}


@pytest.fixture
def session(tmp_path):
    log = StartupLog(tmp_path / "pending", "test")
    writer = RunLog()
    writer.start(log)
    yield writer, log
    writer.close()


def events(log):
    return [json.loads(line) for line in log.snapshot()[1].splitlines()]


def test_concurrent_events_and_move_keep_one_complete_session(session, tmp_path):
    writer, log = session
    assert writer.record("backend.started", "finished", outcome="succeeded", source="host.lifecycle") is True
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(writer.record, "node.execute", "started", source="host.node",
                               prompt_id=f"prompt-{i}") for i in range(40)]
        log.move_to(tmp_path / "data" / "runtime" / "logs")
        assert all(future.result() is True for future in futures)
    entries = events(log)
    assert len(entries) == 41
    assert entries[0]["body"] == "AstroPhoto backend initialized"
    executed = [entry for entry in entries if entry["event_name"] == "node.execute"]
    assert len({entry["attributes"]["prompt_id"] for entry in executed}) == 40
    assert all(entry["body"] == "Node execute: started" for entry in executed)
    assert not (tmp_path / "pending").exists()


def test_background_failures_coalesce_and_record_recovery(session):
    writer, log = session
    error = StorageError("STORAGE_BUSY", diagnostic=FailureEvidence("preparing_database", "request_deadline_exceeded"))
    assert writer.record_background("storage.open", "root", "host.lifecycle", error) is True
    assert writer.record_background("storage.open", "root", "host.lifecycle", error) is False
    assert writer.record_background("storage.open", "root", "host.lifecycle", None) is True
    assert writer.record_background("storage.open", "root", "host.lifecycle", None) is False
    failure, recovery = events(log)
    assert failure["event_name"] == "storage.open"
    assert failure["attributes"]["occurrences"] == 1
    assert recovery["event_name"] == "background.recovered"
    assert recovery["body"].startswith("storage.open recovered")
    attributes = recovery["attributes"]
    assert attributes["operation"] == "storage.open"
    assert attributes["previous_error_code"] == "STORAGE_BUSY"
    assert attributes["previous_reason_code"] == "request_deadline_exceeded"
    assert attributes["occurrences"] == 2


def test_storage_poll_recovery_links_first_failure_and_reports_current_status(session):
    writer, log = session
    first_request, recovery_request = str(uuid4()), str(uuid4())
    error = StorageError("STORAGE_NOT_OPEN", diagnostic=FailureEvidence("require_storage", "storage_not_open"))
    with context(writer, Correlation(writer.runtime_id, request_id=first_request)):
        assert writer.record_background("http.poll", "/library/assets", "host.api", error,
                                        attrs={"route": "/library/assets", "http_status": 503}) is True
    with context(writer, Correlation(writer.runtime_id, request_id=recovery_request)):
        assert writer.record_background("http.poll", "/library/assets", "host.api", None,
                                        attrs={"http_status": 200}) is True
    failure, recovery = events(log)
    assert failure["severity_text"] == "WARN"
    assert failure["attributes"]["http_status"] == 503
    assert recovery["attributes"]["http_status"] == 200
    assert recovery["attributes"]["first_request_id"] == first_request
    assert recovery["attributes"]["request_id"] == recovery_request


@pytest.mark.parametrize(("duration_ms", "severity"), [(9999, "INFO"), (10000, "WARN")])
def test_host_startup_warns_at_ten_seconds(session, duration_ms, severity):
    writer, log = session
    assert writer.record("host.startup", "finished", outcome="succeeded",
                         source="host.lifecycle", duration_ms=duration_ms)
    entry, = events(log)
    assert entry["severity_text"] == severity
    assert entry["attributes"]["duration_ms"] == duration_ms


def test_event_registry_rejects_unregistered_shapes():
    correlation = Correlation("00000000-0000-0000-0000-000000000000")
    with pytest.raises(LogEventError):
        build_event("node.execute", correlation, EventFields(source="host.api"))
    with pytest.raises(LogEventError):
        build_event("node.execute", correlation, EventFields(
            outcome="failed", source="host.node", stage="copy",
            reason_code="file_copy_failed", error_code="FILE_COPY_FAILED"))


def test_write_failure_returns_false_and_reports_unavailable(session, monkeypatch):
    writer, log = session
    monkeypatch.setattr(log, "append_event", lambda entry: False)
    assert writer.record("host.startup", "started", source="host.lifecycle", attrs={"step": "load_nodes"}) is False
    assert writer.capabilities() == {"available": False, "reason": "store_io_failed"}


def test_lost_records_are_reported_once_writing_resumes(session, monkeypatch):
    writer, log = session
    append_event = log.append_event
    failing = {"enabled": True}
    monkeypatch.setattr(log, "append_event",
                        lambda entry: False if failing["enabled"] else append_event(entry))
    assert writer.record("host.startup", "started", source="host.lifecycle") is False
    assert writer.record("host.startup", "started", source="host.lifecycle") is False
    failing["enabled"] = False
    assert writer.record("backend.started", "finished", outcome="succeeded", source="host.lifecycle") is True
    written, lost = events(log)
    assert written["event_name"] == "backend.started"
    assert lost["event_name"] == "logging.records_lost"
    assert lost["severity_text"] == "WARN"
    assert lost["source"] == "backend"
    assert lost["attributes"]["component"] == "diagnostics"
    assert lost["attributes"]["write_failure"] == 2
    assert lost["body"] == "Diagnostic records were lost (write_failure=2)"
    assert writer.capabilities()["available"] is True
    assert writer.record("mcp.started", "finished", outcome="succeeded", source="mcp.server",
                         attrs={"port": 8188}) is True
    assert [entry["event_name"] for entry in events(log)] == [
        "backend.started", "logging.records_lost", "mcp.started"]


def test_progress_body_reads_in_progress_instead_of_the_bare_phase(session):
    writer, log = session
    assert writer.record("preview.job", "progress", source="host.preview") is True
    entry, = events(log)
    assert entry["body"] == "Preview job: in progress"
    assert entry["severity_text"] == "INFO"
    assert set(entry) == ENTRY_FIELDS
