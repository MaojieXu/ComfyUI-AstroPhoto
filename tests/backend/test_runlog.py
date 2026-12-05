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
