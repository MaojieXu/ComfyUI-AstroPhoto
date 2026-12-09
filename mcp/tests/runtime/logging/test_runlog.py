"""The MCP event emitter hands typed events to the host sink."""

import asyncio
from uuid import uuid4

from astrophoto_mcp.runtime import runlog
from astrophoto_mcp.runtime.runlog import RunLog


def test_levels_match_host_warning_and_error_semantics():
    assert RunLog.level("mcp.tool", "finished", "rejected") == "WARNING"
    assert RunLog.level("mcp.tool", "finished", "partial") == "WARNING"
    assert RunLog.level("mcp.tool", "finished", "failed") == "ERROR"
    assert RunLog.level("mcp.tool", "finished", "cancelled") == "INFO"
    assert RunLog.level("mcp.tool", "started", None) == "INFO"


def test_records_only_registered_fields_and_none_is_dropped():
    seen = []
    log = RunLog(seen.append)
    log.record("mcp.tool", "mcp.tool", "finished", outcome="succeeded",
               attrs={"tool_name": "library_list", "http_status": None},
               ids={"trace_id": "a" * 32, "mcp_call_id": None})
    record = seen[0]
    assert record["event_name"] == "mcp.tool"
    assert record["attrs"] == {"tool_name": "library_list"}
    assert record["ids"] == {"trace_id": "a" * 32}


def test_a_failing_sink_is_counted_and_never_breaks_the_caller():
    def sink(_record):
        raise RuntimeError("host writer unavailable")

    log = RunLog(sink)
    log.record("mcp.server", "mcp.server", "started", attrs={"step": "start"})
    assert log.losses == 1


def test_no_sink_means_no_output_and_no_files(tmp_path):
    log = RunLog()
    log.record("mcp.server", "mcp.server", "started", attrs={"step": "start"})
    assert log.losses == 0
    assert list(tmp_path.iterdir()) == []


def test_lifespan_reports_start_and_stop():
    seen = []

    async def run():
        async with RunLog(seen.append).lifespan():
            pass

    asyncio.run(run())
    assert [(record["phase"], record["outcome"]) for record in seen] == [("started", None), ("finished", "succeeded")]


def test_trace_headers_follow_the_active_tool_call():
    seen = []
    log = RunLog(seen.append)
    token = runlog._active_call.set((log, {"trace_id": "b" * 32, "call_id": str(uuid4())}))
    try:
        headers = runlog.trace_headers()
    finally:
        runlog._active_call.reset(token)
    assert headers["traceparent"].startswith(f"00-{'b' * 32}-")
    assert runlog.trace_headers() == {}
