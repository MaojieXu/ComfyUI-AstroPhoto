import asyncio
import json
import re
from uuid import uuid4

import httpx
import pytest
from fastmcp import Client
from filelock import FileLock

from astrophoto_mcp.runtime import runlog
from astrophoto_mcp.runtime.runlog import LogFiles
from astrophoto_mcp.server import create_server


def test_host_trace_and_offline_tool_are_recorded_without_arguments(tmp_path):
    request_id = str(uuid4())
    seen = []

    def respond(request):
        assert request.headers["X-AstroPhoto-Agent"] == "1"
        trace = re.fullmatch(r"00-([0-9a-f]{32})-[0-9a-f]{16}-01", request.headers["traceparent"])
        assert trace is not None
        seen.append(trace[1])
        if len(seen) > 1:
            raise httpx.ConnectError("private networking details", request=request)
        return httpx.Response(201, headers={"X-Request-ID": request_id},
                              json={"id": str(uuid4()), "name": "private name", "revision": 1})

    async def exercise():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            for failed in (False, True):
                result = await client.call_tool(
                    "call_tool", {"name": "project_create", "arguments": {"name": "private name"}},
                    raise_on_error=False,
                )
                assert result.is_error is failed

    asyncio.run(exercise())
    root = tmp_path / "runtime" / "logs" / "mcp"
    files = list(root.glob("*.jsonl"))
    assert len(files) == 1
    contents = files[0].read_text("utf-8")
    assert "private" not in contents
    events = [json.loads(line) for line in contents.splitlines()]
    assert [row["trace_id"] for row in events if row["event"] == "project_create" and row["phase"] == "started"] == seen
    assert any(row.get("request_id") == request_id and row["trace_id"] == seen[0] for row in events)
    assert any(row.get("error_code") == "NETWORK_ERROR" and row["trace_id"] == seen[1] for row in events)
    assert not list(root.glob("*.jsonl.active"))


def test_shared_retention_preserves_active_host_writer(monkeypatch, tmp_path):
    monkeypatch.setattr(runlog, "MAX_TOTAL_BYTES", 20)
    mcp = LogFiles(tmp_path)
    host_dir = mcp.parent / "host"
    host_dir.mkdir(parents=True)

    complete = host_dir / f"2026-01-01-{uuid4().hex}-000001.jsonl"
    complete.write_bytes(b"old content")
    writing = host_dir / f"2026-01-01-{uuid4().hex}-000001.jsonl.active"
    writing.write_bytes(b"active")
    with FileLock(writing.with_name(writing.name + ".lock")):
        mcp.append(b"mcp log\n")
        assert not complete.exists()
        assert writing.exists()
        with pytest.raises(OSError, match="retention limit"):
            mcp.append(b"too much data here\n")
    mcp.close()


def test_writer_creates_only_the_runtime_log_layout_in_a_missing_root(tmp_path):
    root = tmp_path / ".astrophoto"
    writer = LogFiles(root)
    writer.append(b'{"test": true}\n')
    writer.close()
    assert {path.name for path in root.iterdir()} == {"runtime"}
    assert {path.name for path in (root / "runtime").iterdir()} == {"logs"}
    logs = list((root / "runtime" / "logs" / "mcp").glob("*.jsonl"))
    assert len(logs) == 1 and logs[0].read_bytes() == b'{"test": true}\n'


def test_writer_refuses_missing_ancestors_and_preserves_existing_file(tmp_path):
    missing = tmp_path / "missing" / ".astrophoto"
    existing = tmp_path / "existing"
    existing.write_bytes(b"keep")
    for path in (missing, existing):
        with pytest.raises(OSError):
            LogFiles(path).append(b"event\n")
    assert not missing.parent.exists() and existing.read_bytes() == b"keep"


def test_mcp_levels_match_host_warning_and_error_semantics():
    assert runlog.RunLog.event("mcp.tool", "tool", "finished", outcome="rejected")["level"] == "WARNING"
    assert runlog.RunLog.event("mcp.tool", "tool", "finished", outcome="partial")["level"] == "WARNING"
    assert runlog.RunLog.event("mcp.tool", "tool", "finished", outcome="failed")["level"] == "ERROR"
    assert runlog.RunLog.event("mcp.tool", "tool", "finished", outcome="cancelled")["level"] == "INFO"
