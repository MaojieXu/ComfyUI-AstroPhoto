"""Event JSON trace serialization for Profiler."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def trace_events(profiler: Any) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    incomplete = 0
    common = {
        "run_id": profiler.metadata.get("run_id"),
        "scenario": profiler.metadata.get("scenario"),
        "mode": profiler.metadata.get("mode"),
        "scale": profiler.metadata.get("scale"),
        "label": profiler.metadata.get("label"),
        "clock_domain": profiler.metadata.get("clock_domain", "monotonic"),
        "process_id": os.getpid(),
    }
    for span in profiler.spans:
        if span.ended_ns is None:
            incomplete += 1
            continue
        payload = {
            "name": span.name,
            "cat": span.category,
            "ph": "X",
            "ts": round((span.started_ns - profiler.origin_ns) / 1_000, 3),
            "dur": round(span.duration_ns / 1_000, 3),
            "pid": os.getpid(),
            "tid": span.thread_id,
            "args": {
                **common,
                "event_id": f"s{span.span_id}",
                "span_id": span.span_id,
                "parent_id": span.parent_id,
                "thread_id": span.thread_id,
                "thread_name": span.thread_name,
                "task_name": span.task_name,
                **span.attributes,
            },
        }
        if span.error:
            payload["args"]["error"] = span.error
        events.append(payload)
    for index, instant in enumerate(profiler.instants):
        events.append(
            {
                "name": instant["name"],
                "cat": "instant",
                "ph": "i",
                "s": "t",
                "ts": round((instant["timestamp_ns"] - profiler.origin_ns) / 1_000, 3),
                "pid": os.getpid(),
                "tid": instant["thread_id"],
                "args": {
                    **common,
                    "event_id": f"i{index}",
                    "thread_id": instant["thread_id"],
                    "thread_name": instant["thread_name"],
                    **instant["attributes"],
                },
            }
        )
    events.sort(key=lambda item: item["ts"])
    return {
        "traceEvents": events,
        "displayTimeUnit": "ms",
        "metadata": {
            **profiler.metadata,
            "max_events": profiler.max_events,
            "dropped_events": profiler.dropped_events,
            "truncated": profiler.dropped_events > 0,
            "incomplete_spans": incomplete,
            "futures": profiler._futures.summary(),
            "event_count": len(events),
            "thread_count": len({span.thread_id for span in profiler.spans}),
            "max_end_ms": round(
                max(
                    ((span.ended_ns or span.started_ns) - profiler.origin_ns for span in profiler.spans),
                    default=0,
                )
                / 1_000_000,
                6,
            ),
        },
    }


def write_trace(profiler: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(trace_events(profiler), ensure_ascii=False, indent=2), encoding="utf8")
