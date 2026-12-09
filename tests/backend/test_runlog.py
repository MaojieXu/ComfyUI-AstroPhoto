"""The one SQLite diagnostic writer, its retention and its query projections."""

import sqlite3
from threading import Event, Thread, get_ident

import pytest

from astrophoto.core.errors import FailureEvidence, StorageError
from astrophoto.system import runlog
from astrophoto.system.log_events import Attachment, Correlation, EventFields, LogEventError, build_event
from astrophoto.system.log_store import (
    DiagnosticSelector, LogStore, LogStoreError, SearchFilters,
)


def _wait_available(writer, torn_down=False):
    from time import monotonic, sleep

    deadline = monotonic() + 10
    while monotonic() < deadline:
        available = writer.capabilities()["available"]
        if available != torn_down:
            return available
        sleep(0.02)
    return writer.capabilities()["available"]


def _root(tmp_path):
    (tmp_path / "runtime/logs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "runtime/locks").mkdir(parents=True, exist_ok=True)
    return tmp_path


@pytest.fixture
def writer(tmp_path):
    instance = runlog.RunLog()
    instance.attach(_root(tmp_path))
    assert _wait_available(instance)
    yield instance
    instance.close()


def test_events_and_attachments_are_committed_together(writer, tmp_path):
    event_id = writer.record(
        "siril.run", "finished", outcome="failed", stage="run_script",
        reason_code="siril_nonzero_exit", error_code="SIRIL_RUN_FAILED", failure_role="primary",
        source="host.siril", siril_run_id="a" * 32,
        attachment=Attachment("siril_output_tail", "exit 1\n"),
        attrs={"command": "stack"})
    assert event_id is not None
    writer.flush()
    page = writer.get(DiagnosticSelector("event_id", event_id))
    assert page.status == "found"
    assert page.events[0]["ids"]["siril_run_id"] == "a" * 32
    assert page.events[0]["attachment"] == {"kind": "siril_output_tail", "stored_utf8_bytes": 7,
                                            "was_truncated": False}
    assert writer.attachment(event_id) == b"exit 1\n"


def test_background_retries_update_one_failure_and_recovery_starts_a_new_chain(writer):
    error = StorageError("STORAGE_BUSY", diagnostic=FailureEvidence("preparing_database", "request_deadline_exceeded"))

    def observe(failure):
        return writer.record_background("storage.open", "data_root", "host.lifecycle", failure, attrs={"step": "open"})

    event_id = observe(error)
    writer.flush()
    assert observe(error) == event_id
    assert observe(error) == event_id
    recovery_id = observe(None)
    assert observe(None) is None
    assert observe(error) != event_id
    writer.flush()

    event, = writer.get(DiagnosticSelector("event_id", event_id)).events
    assert event["attrs"]["occurrences"] == 3
    assert event["attrs"]["last_observed_ms"] >= event["attrs"]["first_observed_ms"]
    recovery, = writer.get(DiagnosticSelector("event_id", recovery_id)).events
    assert recovery["event_name"] == "background.recovered"
    assert recovery["attrs"] == {"failure_event_id": event_id, "occurrences": 3}


def test_checkpoint_pause_retries_and_queue_rejects_unaccepted_event(writer, monkeypatch):
    monkeypatch.setattr(runlog, "MAX_QUEUE", 1)
    blocked, attempted = Event(), Event()
    blocked.set()
    checkpoint = LogStore._checkpoint

    def inject(store):
        if blocked.is_set():
            attempted.set()
            raise LogStoreError("checkpoint_blocked", "write")
        checkpoint(store)

    monkeypatch.setattr(LogStore, "_checkpoint", inject)
    fields = dict(outcome="failed", stage="copy", reason_code="file_copy_failed",
                  error_code="FILE_COPY_FAILED", failure_role="primary", source="host.node")
    accepted = writer.record("node.execute", "finished", **fields)
    assert attempted.wait(2)
    assert not _wait_available(writer, torn_down=True)
    assert writer.capabilities()["reason"] == "checkpoint_blocked"
    assert writer.record("node.execute", "finished", **fields) is None
    blocked.clear()
    assert _wait_available(writer)
    writer.flush()
    assert [row["event_id"] for row in writer.search(SearchFilters(0, 2 ** 62)).items] == [accepted]


def test_detach_with_blocked_checkpoint_keeps_pending_events(writer, monkeypatch):
    monkeypatch.setattr(runlog, "DETACH_WAIT_SECONDS", 0.1)
    blocked, attempted = Event(), Event()
    blocked.set()
    checkpoint = LogStore._checkpoint

    def inject(store):
        if blocked.is_set():
            attempted.set()
            raise LogStoreError("checkpoint_blocked", "write")
        checkpoint(store)

    monkeypatch.setattr(LogStore, "_checkpoint", inject)
    event_id = writer.record("host.startup", "finished", outcome="succeeded")
    assert event_id is not None and attempted.wait(2)
    try:
        with pytest.raises(StorageError) as exc:
            writer.detach()
        assert exc.value.code == "DIAGNOSTICS_RESET_BLOCKED"
        assert exc.value.details == {"stage": "drain_diagnostics", "reason_code": "checkpoint_blocked"}
        assert writer.queued(event_id) is not None
    finally:
        blocked.clear()
    assert _wait_available(writer)
    writer.flush()
    assert writer.get(DiagnosticSelector("event_id", event_id)).status == "found"


def test_detach_waits_for_the_inflight_write_and_closes_on_the_owner(writer, monkeypatch):
    started, release, detached = Event(), Event(), Event()
    owners = []
    append = LogStore.append_batch
    close = LogStore.close

    def write(store, batch):
        owners.append(get_ident())
        started.set()
        assert release.wait(3)
        return append(store, batch)

    def close_on_owner(store):
        owners.append(get_ident())
        close(store)

    def detach():
        writer.detach()
        detached.set()

    monkeypatch.setattr(LogStore, "append_batch", write)
    monkeypatch.setattr(LogStore, "close", close_on_owner)
    assert writer.record("host.startup", "finished", outcome="succeeded")
    assert started.wait(2)
    thread = Thread(target=detach)
    thread.start()
    try:
        assert not detached.wait(0.1)
    finally:
        release.set()
        thread.join(5)
    assert detached.is_set()
    assert len(owners) == 2 and owners[0] == owners[1]


def test_invalid_events_are_counted_and_never_written(writer):
    assert writer.record("node.execute", "finished", outcome="succeeded", source="host.node",
                         attrs={"unknown": 1}) is None
    assert writer.record("node.execute", "finished", outcome="failed", source="host.node") is None
    assert writer.record("mcp.tool", "finished", outcome="succeeded", source="host.api") is None
    assert writer.losses()["invalid_event"] == 3
    writer.flush()
    page = writer.search(SearchFilters(0, 2 ** 62))
    assert page.items == []


def test_search_returns_only_primary_failures_newest_first(writer):
    writer.record("node.execute", "finished", outcome="succeeded", source="host.node",
                  attrs={"submission_state": "succeeded"})
    first = writer.record("node.execute", "finished", outcome="failed", stage="resolve_source",
                          reason_code="source_file_not_found", error_code="SOURCE_NOT_FOUND",
                          failure_role="primary", source="host.node", prompt_id="p", node_id="1")
    second = writer.record("node.execute", "finished", outcome="failed", stage="copy",
                          reason_code="file_copy_failed", error_code="FILE_COPY_FAILED",
                          failure_role="primary", source="host.node", prompt_id="p", node_id="2")
    writer.flush()
    page = writer.search(SearchFilters(0, 2 ** 62))
    assert [item["event_id"] for item in page.items] == [second, first]
    filtered = writer.search(SearchFilters(0, 2 ** 62, error_code="SOURCE_NOT_FOUND"))
    assert [item["event_id"] for item in filtered.items] == [first]


def test_prompt_detail_is_scoped_to_the_execution_node(writer):
    writer.record("node.execute", "finished", outcome="failed", stage="resolve_source",
                  reason_code="source_file_not_found", error_code="SOURCE_NOT_FOUND",
                  failure_role="primary", source="host.node", prompt_id="p", node_id="1")
    writer.record("node.execute", "finished", outcome="accepted", operation_id="123e4567-e89b-12d3-a456-426614174000",
                  source="host.node", prompt_id="p", node_id="2")
    writer.flush()
    page = writer.get(DiagnosticSelector("prompt_id", "p", "1"))
    assert page.status == "found"
    assert [event["ids"]["node_id"] for event in page.events] == ["1"]
    other = writer.get(DiagnosticSelector("operation_id", "123e4567-e89b-12d3-a456-426614174000"))
    assert [event["ids"].get("node_id") for event in other.events] == ["2"]


def test_cursor_is_signed_and_bound_to_the_running_store(writer):
    for index in range(3):
        writer.record("node.execute", "finished", outcome="failed", stage="copy",
                      reason_code="file_copy_failed", error_code="FILE_COPY_FAILED",
                      failure_role="primary", source="host.node", node_id=str(index))
    writer.flush()
    page = writer.search(SearchFilters(0, 2 ** 62, limit=2))
    assert page.next_cursor is not None
    remaining = writer.search(SearchFilters(0, 2 ** 62, limit=2, cursor=page.next_cursor))
    assert len(remaining.items) == 1
    tampered = page.next_cursor[:-4] + "AAAA"
    with pytest.raises(StorageError) as failure:
        writer.search(SearchFilters(0, 2 ** 62, limit=2, cursor=tampered))
    assert failure.value.code == "INVALID_REQUEST"


def test_legacy_log_directories_block_the_store(tmp_path):
    _root(tmp_path)
    (tmp_path / "runtime/logs/host").mkdir()
    instance = runlog.RunLog()
    instance.attach(tmp_path)
    from time import monotonic, sleep

    deadline = monotonic() + 5
    while monotonic() < deadline and instance.capabilities()["reason"] != "legacy_files_present":
        sleep(0.02)
    assert instance.capabilities() == {"available": False, "reason": "legacy_files_present"}
    instance.close()


def test_queries_fail_with_a_stable_reason_when_no_root_is_attached(tmp_path):
    instance = runlog.RunLog()
    with pytest.raises(StorageError) as failure:
        instance.search(SearchFilters(0, 2 ** 62))
    assert failure.value.code == "DIAGNOSTICS_UNAVAILABLE"
    assert failure.value.details == {"stage": "open", "reason_code": "root_not_verified"}
    instance.close()


def test_rewriting_the_same_event_id_keeps_the_first_record(tmp_path):
    store = LogStore.open(_root(tmp_path), runtime_id="11111111-1111-1111-1111-111111111111",
                          generation=1, signing_key=b"1" * 32)
    correlation = Correlation("0" * 8 + "-0000-0000-0000-" + "0" * 12, initiator="system")
    event = build_event(
        "host.startup", correlation,
        EventFields(outcome="succeeded", source="host.lifecycle", attrs={"step": "ready"}),
        event_id="123e4567-e89b-12d3-a456-426614174000")
    assert store.append_batch([event]).inserted == 1
    assert store.append_batch([event]).duplicates == 1
    assert store.get(DiagnosticSelector("event_id", event.event_id)).events[0]["event_name"] == "host.startup"
    store.close()


def test_store_rejects_unsupported_schema(tmp_path):
    _root(tmp_path)
    root = tmp_path / "runtime/logs"
    path = root / "diagnostics.sqlite3"
    connection = sqlite3.connect(str(path))
    connection.execute("PRAGMA user_version=9")
    connection.commit()
    connection.close()
    with pytest.raises(LogStoreError) as failure:
        LogStore.open(tmp_path, runtime_id="0" * 8 + "-0000-0000-0000-" + "0" * 12,
                      generation=1, signing_key=b"0" * 32)
    assert failure.value.reason == "store_schema_invalid"


def test_records_lost_is_stored_as_a_diagnostic_observation(writer):
    writer.record_losses({"queue_full": 2})
    writer.flush()
    page = writer.search(SearchFilters(0, 2 ** 62))
    assert page.items == []
    assert any(note["code"] == "records_dropped" for note in page.evidence_notes)


def test_event_registry_rejects_unregistered_shapes():
    correlation = Correlation("0" * 8 + "-0000-0000-0000-" + "0" * 12)
    with pytest.raises(LogEventError):
        build_event("node.execute", correlation, EventFields(source="host.api"))
    with pytest.raises(LogEventError):
        build_event("node.execute", correlation,
                    EventFields(outcome="failed", source="host.node", stage="copy",
                                reason_code="file_copy_failed", error_code="FILE_COPY_FAILED"))
