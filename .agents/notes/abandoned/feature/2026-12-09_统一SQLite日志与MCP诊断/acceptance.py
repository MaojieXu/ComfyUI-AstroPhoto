"""Runnable first-release acceptance for the unified diagnostic store.

Covers S1 (write, restart, retention, legacy blocking, reset staging) and the
parts of S4 that use real files instead of the host. Run from the repository
root:

    PYTHONPATH=. uv run python <this file>
"""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path

from astrophoto.system import log_store
from astrophoto.system.log_events import Attachment
from astrophoto.system.log_store import DiagnosticSelector, SearchFilters
from astrophoto.system.runlog import RunLog


def root(name: str) -> Path:
    path = Path(tempfile.mkdtemp(prefix=f"astrophoto-accept-{name}-"))
    (path / "runtime/logs").mkdir(parents=True)
    (path / "runtime/locks").mkdir(parents=True)
    return path


def wait(log: RunLog, available: bool = True, seconds: float = 10.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if log.capabilities()["available"] is available:
            return True
        time.sleep(0.05)
    return False


def record_failure(log: RunLog, index: int, **extra) -> str | None:
    return log.record(
        "node.execute", "finished", outcome="failed", stage="copy",
        reason_code="file_copy_failed", error_code="FILE_COPY_FAILED",
        failure_role="primary", source="host.node", prompt_id="prompt-a",
        node_id=str(index), node_type="AstroPhotoAggregate", **extra)


def s1_write_restart_retention() -> dict:
    directory = root("s1")
    log = RunLog()
    log.attach(directory)
    assert wait(log), log.capabilities()
    for index in range(40):
        record_failure(log, index, operation_id="12345678-1234-1234-1234-123456789abc")
    attachment_id = log.record(
        "siril.run", "finished", outcome="failed", stage="run_script",
        reason_code="siril_nonzero_exit", error_code="SIRIL_RUN_FAILED", failure_role="primary",
        source="host.siril", siril_run_id="a" * 32,
        attachment=Attachment("siril_output_tail", "exit 1\n"))
    log.flush()
    before = log.search(SearchFilters(0, 2 ** 62, limit=50))
    log.close()

    store_file = directory / "runtime/logs/diagnostics.sqlite3"
    reopened = RunLog()
    reopened.attach(directory)
    assert wait(reopened), reopened.capabilities()
    after = reopened.search(SearchFilters(0, 2 ** 62, limit=50))
    detail = reopened.get(DiagnosticSelector("event_id", attachment_id))
    attachment_bytes = reopened.attachment(attachment_id)

    original = log_store.RETENTION_MS
    log_store.RETENTION_MS = 1
    try:
        reopened.record("node.execute", "finished", outcome="failed", stage="copy",
                        reason_code="file_copy_failed", error_code="FILE_COPY_FAILED",
                        failure_role="primary", source="host.node", node_id="late")
        reopened.flush()
        time.sleep(0.05)
        pruned = reopened._invoke("search", SearchFilters(0, 2 ** 62), "search")
        after_detail = reopened.get(DiagnosticSelector("event_id", attachment_id))
    finally:
        log_store.RETENTION_MS = original
    reopened.close()
    meta = {
        "events_before_restart": len(before.items),
        "events_after_restart": len(after.items),
        "attachment_stored": detail.events[0].get("attachment") if detail.events else None,
        "attachment_body": None if attachment_bytes is None else attachment_bytes.decode("utf-8"),
        "after_expiry_status": after_detail.status,
        "after_expiry_events": len(after_detail.events),
        "remaining_events": len(pruned.items),
        "main_file_bytes": store_file.stat().st_size,
        "retention_note": "RETENTION_MS lowered to 1 ms to exercise expiry without waiting 14 days",
    }
    return meta


def s1_peak_and_throughput() -> dict:
    directory = root("peak")
    log = RunLog()
    log.attach(directory)
    assert wait(log), log.capabilities()
    store = log._store
    assert store is not None
    store_file = directory / "runtime/logs/diagnostics.sqlite3"
    wal = Path(str(store_file) + "-wal")
    started = time.monotonic()
    count = 0
    peak = 0
    while time.monotonic() - started < 10:
        for _ in range(64):
            record_failure(log, count)
            count += 1
        log.flush()
        peak = max(peak, store_file.stat().st_size + (wal.stat().st_size if wal.exists() else 0))
    elapsed = time.monotonic() - started
    page_count = store._conn.execute("PRAGMA page_count").fetchone()[0]
    free = store._conn.execute("PRAGMA freelist_count").fetchone()[0]
    capacities = log.capabilities()
    losses = log.losses()
    log.close()
    return {
        "events": count,
        "elapsed_s": round(elapsed, 2),
        "events_per_s": round(count / elapsed, 1),
        "peak_main_plus_wal_bytes": peak,
        "max_log_budget_bytes": log_store.MAX_LOG_BYTES,
        "page_count": page_count,
        "max_page_count": log_store.MAX_PAGE_COUNT,
        "freelist_pages": free,
        "capabilities": capacities,
        "losses": losses,
        "scaled_note": "Scaled sample; the 180 MB / 23,000-page peak acceptance was not run.",
    }


def s1_legacy_block_and_reset_staging() -> dict:
    legacy_root = root("legacy")
    (legacy_root / "runtime/logs/host").mkdir()
    blocked = RunLog()
    blocked.attach(legacy_root)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and blocked.capabilities()["reason"] != "legacy_files_present":
        time.sleep(0.05)
    legacy = blocked.capabilities()
    blocked.close()

    directory = root("reset")
    log = RunLog()
    log.attach(directory)
    assert wait(log), log.capabilities()
    record_failure(log, 1)
    log.flush()
    log.detach()
    staged = log_store.stage_reset(directory)
    staged_files = sorted(path.name for path in (directory / "runtime/logs/.reset-staging").iterdir())
    log_store.restore_reset(directory)
    restored = (directory / "runtime/logs/diagnostics.sqlite3").exists()
    log_store.stage_reset(directory)
    log_store.drop_reset(directory)
    dropped = not (directory / "runtime/logs/.reset-staging").exists()
    log.close()
    return {"legacy_capabilities": legacy, "staged": staged, "staged_dir": staged_files,
            "restored_after_rollback": restored, "staging_dropped": dropped}


def s4_projection_and_cursor_scope() -> dict:
    directory = root("s4")
    log = RunLog()
    log.attach(directory)
    assert wait(log), log.capabilities()
    record_failure(log, 1, operation_id="12345678-1234-1234-1234-123456789abd")
    record_failure(log, 2)
    log.flush()
    page = log.search(SearchFilters(0, 2 ** 62, limit=1))
    detail = log.get(DiagnosticSelector("prompt_id", "prompt-a", "1"))
    forbidden = {"path", "source_path", "file_name", "raw", "stdout", "stderr"}
    leaked = [key for event in detail.events for key in event["attrs"] if key in forbidden]
    cursor = page.next_cursor
    log.close()

    reopened = RunLog()
    reopened.attach(directory)
    assert wait(reopened), reopened.capabilities()
    try:
        reopened.search(SearchFilters(0, 2 ** 62, limit=1, cursor=cursor))
        cursor_state = "accepted"
    except Exception as exc:  # noqa: BLE001 - acceptance reports the concrete code
        cursor_state = getattr(exc, "code", type(exc).__name__)
    reopened.close()
    return {"search_items": len(page.items), "detail_status": detail.status,
            "detail_events": len(detail.events), "leaked_attr_keys": leaked,
            "stale_cursor_result": cursor_state}


def main() -> None:
    results = {
        "S1.write_restart_retention": s1_write_restart_retention(),
        "S1.peak_and_throughput": s1_peak_and_throughput(),
        "S1.legacy_block_and_reset_staging": s1_legacy_block_and_reset_staging(),
        "S4.projection_and_cursor_scope": s4_projection_and_cursor_scope(),
    }
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
