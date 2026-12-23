"""Offline checks for progressive selection and attribution."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from perf_tree import aggregate, select, verify
from perf_resources import intervals


def event(key, start, end, status="expandable"):
    return dict(id=key, start=start * 1000000, end=end * 1000000, type="FILE_WRITE", status=status, location="src/test.py:1")


def test_select_whole_frontier():
    events = [event("upload", 0, 500), event("x", 0, 500, "external"), event("wait", 0, 500, "automation")]
    events.extend(event("upload.chunk", i, i + 1) for i in range(393))
    events.extend(event(name, 0, 1) for name in "gfedcba")
    rows = aggregate(events, ["upload"])
    queue = select(rows, "latency", 0.3)
    assert queue["n"] == 8
    assert queue["targets"] == ["upload.chunk", "a", "b"]
    assert not select(rows, "memory", 0.30)["exhausted"]
    assert select(rows, "memory", 0.30)["targets"] == []


def test_overlap_and_serial_clock_ticks():
    events = [event("wait", 0, 2), event("wait", 1, 4)]
    assert aggregate(events, [])[0]["ms"] == 4
    assert aggregate([dict(e, serial=True) for e in events], [])[0]["ms"] == 5


def test_expansion_requires_all_selected_parents():
    previous = aggregate([event("a", 0, 3), event("b", 3, 5)], [])
    with pytest.raises(ValueError):
        verify(previous, previous, ["a"])
    rows = aggregate([event("a", 0, 3), event("b", 3, 5), event("a.x", 0, 2)], ["a"])
    with pytest.raises(ValueError):
        verify(previous, rows, ["a", "b"])
    assert verify(previous, rows, ["a"]) == {"a": ["a.x"]}
    next(r for r in rows if r["id"] == "a.x")["status"] = "observer"
    with pytest.raises(ValueError, match="No new measurements"):
        verify(previous, rows, ["a"])


def test_rss_does_not_sum_processes_or_include_validation():
    rows = [dict(pid=p, role="host", ns=t, rss=v, cpu_ms=t, read=t, write=t) for p in (1, 2) for t, v in enumerate((100, 200, 130, 900))]
    observed = intervals(rows, 0, 2)
    assert [r["growth"] for r in observed] == [100, 100]
    assert observed[0]["net"] == 30
    assert not intervals(rows, 0, 0)
