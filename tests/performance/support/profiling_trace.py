"""Event JSON trace serialization for the benchmark profiler."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def build_trace_events(active_benchmark_profiler: Any) -> dict[str, Any]:
    """Build a Chrome trace event document from one profiler snapshot.

    Args:
        active_benchmark_profiler: Benchmark profiler containing recorded spans and instant events.
    """
    trace_event_records: list[dict[str, Any]] = []
    incomplete_span_count = 0
    shared_trace_metadata = {
        "run_id": active_benchmark_profiler.run_metadata_mapping.get("run_id"),
        "scenario": active_benchmark_profiler.run_metadata_mapping.get("scenario"),
        "mode": active_benchmark_profiler.run_metadata_mapping.get("mode"),
        "scale": active_benchmark_profiler.run_metadata_mapping.get("scale"),
        "label": active_benchmark_profiler.run_metadata_mapping.get("label"),
        "clock_domain": active_benchmark_profiler.run_metadata_mapping.get(
            "clock_domain", "monotonic"
        ),
        "process_id": os.getpid(),
    }
    for recorded_profile_span in active_benchmark_profiler.recorded_span_events:
        if recorded_profile_span.span_end_timestamp_ns is None:
            incomplete_span_count += 1
            continue
        trace_event_payload = {
            "name": recorded_profile_span.declared_span_name,
            "cat": recorded_profile_span.span_category_name,
            "ph": "X",
            "ts": round(
                (
                    recorded_profile_span.span_start_timestamp_ns
                    - active_benchmark_profiler.profile_origin_timestamp_ns
                )
                / 1_000,
                3,
            ),
            "dur": round(recorded_profile_span.span_duration_ns / 1_000, 3),
            "pid": os.getpid(),
            "tid": recorded_profile_span.runtime_thread_identifier,
            "args": {
                **shared_trace_metadata,
                "event_id": f"s{recorded_profile_span.profiler_span_identifier}",
                "span_id": recorded_profile_span.profiler_span_identifier,
                "parent_id": recorded_profile_span.parent_span_identifier,
                "thread_id": recorded_profile_span.runtime_thread_identifier,
                "thread_name": recorded_profile_span.runtime_thread_name,
                "task_name": recorded_profile_span.runtime_task_name,
                **recorded_profile_span.span_attribute_mapping,
            },
        }
        if recorded_profile_span.failure_message_text:
            trace_event_payload["args"]["error"] = recorded_profile_span.failure_message_text
        trace_event_records.append(trace_event_payload)
    for event_index_value, instant_event_record in enumerate(
        active_benchmark_profiler.recorded_instant_events
    ):
        trace_event_records.append(
            {
                "name": instant_event_record["name"],
                "cat": "instant",
                "ph": "i",
                "s": "t",
                "ts": round(
                    (
                        instant_event_record["timestamp_ns"]
                        - active_benchmark_profiler.profile_origin_timestamp_ns
                    )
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
            **active_benchmark_profiler.run_metadata_mapping,
            "max_events": active_benchmark_profiler.maximum_event_count,
            "dropped_events": active_benchmark_profiler.dropped_event_count,
            "truncated": active_benchmark_profiler.dropped_event_count > 0,
            "incomplete_spans": incomplete_span_count,
            "futures": active_benchmark_profiler._future_executor_instrumentation.build_future_summary(),
            "event_count": len(trace_event_records),
            "thread_count": len(
                {
                    recorded_profile_span.runtime_thread_identifier
                    for recorded_profile_span in active_benchmark_profiler.recorded_span_events
                }
            ),
            "max_end_ms": round(
                max(
                    (
                        (
                            recorded_profile_span.span_end_timestamp_ns
                            or recorded_profile_span.span_start_timestamp_ns
                        )
                        - active_benchmark_profiler.profile_origin_timestamp_ns
                        for recorded_profile_span in active_benchmark_profiler.recorded_span_events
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
        active_benchmark_profiler: Benchmark profiler containing recorded spans and instant events.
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
