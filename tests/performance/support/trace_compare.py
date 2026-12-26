"""Compare representative Event JSON traces without inventing missing spans."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any


def _build_trace_summary(trace_file_path: Path) -> dict[str, Any]:
    """Summarize span counts, durations, and future waits from one trace file.

    Args:
        trace_file_path: Trace JSON document to summarize.
    """
    decoded_trace_document = json.loads(
        trace_file_path.read_text(encoding="utf8")
    )
    recorded_trace_events = decoded_trace_document.get("traceEvents", [])
    trace_metadata_mapping = decoded_trace_document.get("metadata", {})
    span_values_by_name: dict[str, dict[str, float]] = defaultdict(
        lambda: {"calls": 0, "inclusive_ms": 0.0}
    )
    span_values_by_category: dict[str, dict[str, float]] = defaultdict(
        lambda: {"calls": 0, "inclusive_ms": 0.0}
    )
    recorded_thread_ids: set[int] = set()
    for trace_event_record in recorded_trace_events:
        if trace_event_record.get("ph") != "X":
            continue
        span_display_name = str(trace_event_record.get("name", ""))
        span_category_name = str(trace_event_record.get("cat", ""))
        span_duration_ms = float(trace_event_record.get("dur", 0.0)) / 1000.0
        span_values_by_name[span_display_name]["calls"] += 1
        span_values_by_name[span_display_name]["inclusive_ms"] += span_duration_ms
        span_values_by_category[span_category_name]["calls"] += 1
        span_values_by_category[span_category_name][
            "inclusive_ms"
        ] += span_duration_ms
        if isinstance(trace_event_record.get("tid"), int):
            recorded_thread_ids.add(int(trace_event_record["tid"]))
    recorded_future_records = trace_metadata_mapping.get("futures", [])
    return {
        "file": trace_file_path.name,
        "label": trace_metadata_mapping.get("label") or trace_file_path.name,
        "event_count": trace_metadata_mapping.get(
            "event_count",
            len(recorded_trace_events),
        ),
        "thread_count": trace_metadata_mapping.get(
            "thread_count",
            len(recorded_thread_ids),
        ),
        "max_end_ms": trace_metadata_mapping.get("max_end_ms"),
        "truncated": bool(trace_metadata_mapping.get("truncated")),
        "dropped_events": trace_metadata_mapping.get("dropped_events", 0),
        "incomplete_spans": trace_metadata_mapping.get("incomplete_spans", 0),
        "future_count": len(recorded_future_records),
        "future_queue_ms": round(
            sum(
                future_record_entry.get("queue_ms") or 0.0
                for future_record_entry in recorded_future_records
            ),
            6,
        ),
        "future_execution_ms": round(
            sum(
                future_record_entry.get("execution_ms") or 0.0
                for future_record_entry in recorded_future_records
            ),
            6,
        ),
        "future_wait_ms": round(
            sum(
                future_record_entry.get("wait_ms") or 0.0
                for future_record_entry in recorded_future_records
            ),
            6,
        ),
        "categories": {
            span_category_name: {
                "calls": int(span_metrics_value["calls"]),
                "inclusive_ms": round(span_metrics_value["inclusive_ms"], 6),
            }
            for span_category_name, span_metrics_value in sorted(
                span_values_by_category.items()
            )
        },
        "top_inclusive": [
            {
                "name": span_name_key,
                "calls": int(span_metrics_value["calls"]),
                "inclusive_ms": round(span_metrics_value["inclusive_ms"], 6),
            }
            for span_name_key, span_metrics_value in sorted(
                span_values_by_name.items(),
                key=lambda trace_summary_item: (
                    -trace_summary_item[1]["inclusive_ms"],
                    trace_summary_item[0],
                ),
            )[:30]
        ],
    }


def compare_trace_files(
    output_directory_path: Path,
    benchmark_scenario_name: str,
    compared_trace_filenames: list[str],
) -> dict[str, Any]:
    """Compare representative trace summaries and report label-specific differences.

    Args:
        output_directory_path: Directory containing trace JSON files.
        benchmark_scenario_name: Benchmark scenario name included in the comparison report.
        compared_trace_filenames: Trace filenames to summarize and compare.
    """
    trace_document_summaries = [
        _build_trace_summary(output_directory_path / compared_trace_filename)
        for compared_trace_filename in compared_trace_filenames
    ]
    measured_span_differences: list[dict[str, Any]] = []
    compared_span_names = sorted(
        {
            span_summary_item["name"]
            for trace_document_summary in trace_document_summaries
            for span_summary_item in trace_document_summary["top_inclusive"]
        }
    )
    span_metrics_by_summary_label = {
        trace_document_summary["label"]: {
            span_summary_item["name"]: span_summary_item
            for span_summary_item in trace_document_summary["top_inclusive"]
        }
        for trace_document_summary in trace_document_summaries
    }
    for span_display_name in compared_span_names:
        inclusive_values_by_label = {
            trace_report_label: span_metrics_by_summary_label[
                trace_report_label
            ][span_display_name]["inclusive_ms"]
            for trace_report_label in span_metrics_by_summary_label
            if span_display_name
            in span_metrics_by_summary_label[trace_report_label]
        }
        if (
            len(inclusive_values_by_label) > 1
            and max(inclusive_values_by_label.values()) > 0
        ):
            minimum_inclusive_ms = min(inclusive_values_by_label.values())
            measured_span_differences.append(
                {
                    "name": span_display_name,
                    "by_label_ms": inclusive_values_by_label,
                    "spread_ms": round(
                        max(inclusive_values_by_label.values())
                        - minimum_inclusive_ms,
                        6,
                    ),
                }
            )
    measured_span_differences.sort(
        key=lambda difference_record_entry: (
            -difference_record_entry["spread_ms"],
            difference_record_entry["name"],
        )
    )
    comparison_report_payload = {
        "scenario": benchmark_scenario_name,
        "traces": trace_document_summaries,
        "differences": measured_span_differences[:40],
        "comparable": len(trace_document_summaries) >= 2
        and all(
            not trace_summary_record["truncated"]
            and trace_summary_record["incomplete_spans"] == 0
            for trace_summary_record in trace_document_summaries
        ),
        "notes": [
            "Trace spans are representative single-run observations and not low-overhead baselines.",
            "Cross-thread waits are linked by future_id and thread identity; missing parent links remain unassigned.",
        ],
    }
    return comparison_report_payload


def render_trace_comparison_markdown(trace_comparison_report: dict[str, Any]) -> str:
    """Render one trace comparison report as a Markdown summary.

    Args:
        trace_comparison_report: Comparison report returned by compare_trace_files.
    """
    markdown_output_lines = [
        f"# Trace comparison: {trace_comparison_report['scenario']}",
        "",
        "| Label | Events | Threads | Future count | Queue ms | Execution ms | Wait ms | Max end ms | Truncated |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for trace_summary_record in trace_comparison_report["traces"]:
        markdown_output_lines.append(
            f"| {trace_summary_record['label']} | {trace_summary_record['event_count']} | {trace_summary_record['thread_count']} | {trace_summary_record['future_count']} | "
            f"{trace_summary_record['future_queue_ms']} | {trace_summary_record['future_execution_ms']} | {trace_summary_record['future_wait_ms']} | "
            f"{trace_summary_record['max_end_ms']} | {trace_summary_record['truncated']} |"
        )
    markdown_output_lines.extend(
        [
            "",
            "## Largest span differences",
            "",
            "| Span | By label (ms) | Spread ms |",
            "| --- | --- | ---: |",
        ]
    )
    for difference_record_entry in trace_comparison_report["differences"]:
        rendered_label_values = ", ".join(
            f"{trace_label_name}={inclusive_ms_value:.6g}"
            for trace_label_name, inclusive_ms_value in sorted(
                difference_record_entry["by_label_ms"].items()
            )
        )
        markdown_output_lines.append(
            f"| `{difference_record_entry['name']}` | {rendered_label_values} | {difference_record_entry['spread_ms']} |"
        )
    return "\n".join(markdown_output_lines) + "\n"
