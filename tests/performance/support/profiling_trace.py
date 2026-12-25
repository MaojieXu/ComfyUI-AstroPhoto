"""Event JSON trace serialization for Profiler."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def build_trace_events(active_benchmark_profiler: Any) -> dict[str, Any]:
    """Build a Chrome trace event document from one profiler snapshot.

    Args:
        active_benchmark_profiler: Profiler containing recorded spans and instant events.
    """
    trace_event_records: list[dict[str, Any]] = []
    incomplete_span_count = 0
    shared_trace_metadata = {
        "run_id": active_benchmark_profiler.metadata.get("run_id"),
        "scenario": active_benchmark_profiler.metadata.get("scenario"),
        "mode": active_benchmark_profiler.metadata.get("mode"),
        "scale": active_benchmark_profiler.metadata.get("scale"),
        "label": active_benchmark_profiler.metadata.get("label"),
        "clock_domain": active_benchmark_profiler.metadata.get("clock_domain", "monotonic"),
        "process_id": os.getpid(),
    }
    for recorded_profile_span in active_benchmark_profiler.spans:
        if recorded_profile_span.ended_ns is None:
            incomplete_span_count += 1
            continue
        trace_event_payload = {
            "name": recorded_profile_span.name,
            "cat": recorded_profile_span.category,
            "ph": "X",
            "ts": round(
                (recorded_profile_span.started_ns - active_benchmark_profiler.origin_ns)
                / 1_000,
                3,
            ),
            "dur": round(recorded_profile_span.duration_ns / 1_000, 3),
            "pid": os.getpid(),
            "tid": recorded_profile_span.thread_id,
            "args": {
                **shared_trace_metadata,
                "event_id": f"s{recorded_profile_span.span_id}",
                "span_id": recorded_profile_span.span_id,
                "parent_id": recorded_profile_span.parent_id,
                "thread_id": recorded_profile_span.thread_id,
                "thread_name": recorded_profile_span.thread_name,
                "task_name": recorded_profile_span.task_name,
                **recorded_profile_span.attributes,
            },
        }
        if recorded_profile_span.error:
            trace_event_payload["args"]["error"] = recorded_profile_span.error
        trace_event_records.append(trace_event_payload)
    for event_index_value, instant_event_record in enumerate(
        active_benchmark_profiler.instants
    ):
        trace_event_records.append(
            {
                "name": instant_event_record["name"],
                "cat": "instant",
                "ph": "i",
                "s": "t",
                "ts": round(
                    (instant_event_record["timestamp_ns"] - active_benchmark_profiler.origin_ns)
                    / 1_000,
                    3,
                ),
                "pid": os.getpid(),
                "tid": instant_event_record["thread_id"],
                "args": {
                    **shared_trace_metadata,
                    "event_id": f"i{event_index_value}",
                    "thread_id": instant_event_record["thread_id"],
                    "thread_name": instant_event_record["thread_name"],
                    **instant_event_record["attributes"],
                },
            }
        )
    trace_event_records.sort(key=lambda trace_event_record: trace_event_record["ts"])
    return {
        "traceEvents": trace_event_records,
        "displayTimeUnit": "ms",
        "metadata": {
            **active_benchmark_profiler.metadata,
            "max_events": active_benchmark_profiler.max_events,
            "dropped_events": active_benchmark_profiler.dropped_events,
            "truncated": active_benchmark_profiler.dropped_events > 0,
            "incomplete_spans": incomplete_span_count,
            "futures": active_benchmark_profiler._futures.summary(),
            "event_count": len(trace_event_records),
            "thread_count": len(
                {
                    recorded_profile_span.thread_id
                    for recorded_profile_span in active_benchmark_profiler.spans
                }
            ),
            "max_end_ms": round(
                max(
                    (
                        (
                            recorded_profile_span.ended_ns
                            or recorded_profile_span.started_ns
                        )
                        - active_benchmark_profiler.origin_ns
                        for recorded_profile_span in active_benchmark_profiler.spans
                    ),
                    default=0,
                )
                / 1_000_000,
                6,
            ),
        },
    }


def write_trace_document(active_benchmark_profiler: Any, trace_output_path: Path) -> None:
    """Write one profiler Chrome trace document to disk.

    Args:
        active_benchmark_profiler: Profiler containing recorded spans and instant events.
        trace_output_path: Destination JSON file path for the trace document.
    """
    trace_output_path.parent.mkdir(parents=True, exist_ok=True)
    trace_output_path.write_text(
        json.dumps(
            build_trace_events(active_benchmark_profiler),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )
