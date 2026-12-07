"""The JSONL writer uses the same retention conditions as the independent MCP."""

import json
import os
from time import time

from filelock import FileLock

from astrophoto.system import runlog


def test_host_retention_preserves_active_mcp_files_and_discards_expired_closed_ones(tmp_path):
    mcp = tmp_path / "runtime/logs/mcp"
    mcp.mkdir(parents=True)
    old = mcp / f"2000-01-01-{'0' * 32}-000001.jsonl"
    old.write_text("{}\n", encoding="utf-8")
    expired = time() - 8 * 86400
    os.utime(old, (expired, expired))
    active = mcp / f"2000-01-01-{'1' * 32}-000001.jsonl.active"
    active.write_text("{}\n", encoding="utf-8")
    os.utime(active, (expired, expired))
    unrelated = mcp / "custom-file.jsonl"
    unrelated.write_text("{}\n", encoding="utf-8")
    os.utime(unrelated, (expired, expired))

    with FileLock(str(active) + ".lock"):
        writer = runlog.RunLog()
        writer.record("host.startup", "started")
        writer.attach(tmp_path)
        writer.close()

        assert not old.exists()
        assert active.exists()
        assert unrelated.exists()
    (saved,) = (mcp.parent / "host").glob("*.jsonl")
    event = json.loads(saved.read_text(encoding="utf-8"))
    assert event["event"] == "host.startup" and event["phase"] == "started"


def test_attach_follows_the_data_root_when_it_moves(tmp_path):
    from time import sleep
    from time import monotonic

    def eventually(predicate):
        deadline = monotonic() + 5
        while monotonic() < deadline:
            if predicate():
                return True
            sleep(0.02)
        return False

    def entries(root):
        directory = root / "runtime/logs/host"
        if not directory.is_dir():
            return []
        return [json.loads(path.read_text(encoding="utf-8"))
                for path in (*directory.glob("*.jsonl"), *directory.glob("*.jsonl.active"))]

    writer = runlog.RunLog()
    source, target = tmp_path / "source", tmp_path / "target"
    writer.attach(source)
    writer.record("storage.relocate", "started")
    try:
        assert eventually(lambda: [row["phase"] for row in entries(source)] == ["started"])
        writer.attach(target)
        writer.record("storage.relocate", "finished")
        assert eventually(lambda: [row["phase"] for row in entries(target)] == ["finished"])
    finally:
        writer.close()
    assert [row["phase"] for row in entries(source)] == ["started"]
    assert sorted(path.name for path in (source / "runtime/logs/host").iterdir())[0].endswith(".jsonl")


def test_attached_writer_records_without_a_request_context(tmp_path):
    writer = runlog.RunLog()
    writer.attach(tmp_path)
    try:
        runlog.record("node.execute", "finished", source="host.node", node_id="AstroPhotoTest",
                      outcome="succeeded", duration_ms=12.5, count=2)
    finally:
        writer.close()
    (path,) = (tmp_path / "runtime/logs/host").glob("*.jsonl")
    event = json.loads(path.read_text(encoding="utf-8"))
    assert event["source"] == "host.node"
    assert event["node_id"] == "AstroPhotoTest"
    assert event["duration_ms"] == 12.5
    assert event["count"] == 2


def test_error_level_comes_from_the_shared_catalog(tmp_path):
    writer = runlog.RunLog()
    writer.attach(tmp_path)
    try:
        runlog.record("siril.run", "finished", source="host.siril", outcome="failed",
                      error_code="SIRIL_RUN_FAILED", run_id="a" * 32)
        runlog.record("storage.open", "finished", source="host.storage", outcome="denied",
                      error_code="INVALID_REQUEST")
    finally:
        writer.close()
    (path,) = (tmp_path / "runtime/logs/host").glob("*.jsonl")
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [event["level"] for event in events] == ["ERROR", "WARNING"]
    assert all("route" not in event for event in events)


def test_raw_siril_diagnostics_are_bounded_and_separate_from_jsonl(tmp_path):
    writer = runlog.RunLog()
    writer.attach(tmp_path)
    run_id = "b" * 32
    try:
        runlog.store_diagnostic(run_id, "raw C:/Users/Alice/private.fit")
    finally:
        writer.close()
    raw = tmp_path / "runtime/logs/siril" / f"{run_id}.log"
    assert raw.read_text(encoding="utf-8") == "raw C:/Users/Alice/private.fit"
    assert not list((tmp_path / "runtime/logs/host").glob("*.jsonl"))


def test_unknown_and_sensitive_fields_are_not_written(tmp_path):
    writer = runlog.RunLog()
    writer.attach(tmp_path)
    try:
        runlog.record("node.execute", "finished", source="host.node", path="C:/Users/Alice/private.fit",
                      unknown=1, outcome="succeeded")
    finally:
        writer.close()
    (path,) = (tmp_path / "runtime/logs/host").glob("*.jsonl")
    event = json.loads(path.read_text(encoding="utf-8"))
    assert "path" not in event
    assert "unknown" not in event
    assert event["outcome"] == "succeeded"
