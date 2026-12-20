"""Compare representative Event JSON traces without inventing missing spans."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any


def _trace_summary(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf8"))
    events = payload.get("traceEvents", [])
    metadata = payload.get("metadata", {})
    by_name: dict[str, dict[str, float]] = defaultdict(lambda: {"calls": 0, "inclusive_ms": 0.0})
    by_category: dict[str, dict[str, float]] = defaultdict(lambda: {"calls": 0, "inclusive_ms": 0.0})
    threads: set[int] = set()
    for event in events:
        if event.get("ph") != "X":
            continue
        name = str(event.get("name", ""))
        category = str(event.get("cat", ""))
        duration = float(event.get("dur", 0.0)) / 1000.0
        by_name[name]["calls"] += 1
        by_name[name]["inclusive_ms"] += duration
        by_category[category]["calls"] += 1
        by_category[category]["inclusive_ms"] += duration
        if isinstance(event.get("tid"), int):
            threads.add(int(event["tid"]))
    futures = metadata.get("futures", [])
    return {
        "file": path.name,
        "label": metadata.get("label") or path.name,
        "event_count": metadata.get("event_count", len(events)),
        "thread_count": metadata.get("thread_count", len(threads)),
        "max_end_ms": metadata.get("max_end_ms"),
        "truncated": bool(metadata.get("truncated")),
        "dropped_events": metadata.get("dropped_events", 0),
        "incomplete_spans": metadata.get("incomplete_spans", 0),
        "future_count": len(futures),
        "future_queue_ms": round(sum(row.get("queue_ms") or 0.0 for row in futures), 6),
        "future_execution_ms": round(sum(row.get("execution_ms") or 0.0 for row in futures), 6),
        "future_wait_ms": round(sum(row.get("wait_ms") or 0.0 for row in futures), 6),
        "categories": {
            name: {"calls": int(value["calls"]), "inclusive_ms": round(value["inclusive_ms"], 6)}
            for name, value in sorted(by_category.items())
        },
        "top_inclusive": [
            {"name": name, "calls": int(value["calls"]), "inclusive_ms": round(value["inclusive_ms"], 6)}
            for name, value in sorted(by_name.items(), key=lambda item: (-item[1]["inclusive_ms"], item[0]))[:30]
        ],
    }


def compare_trace_files(output_dir: Path, scenario: str, filenames: list[str]) -> dict[str, Any]:
    summaries = [_trace_summary(output_dir / name) for name in filenames]
    differences: list[dict[str, Any]] = []
    names = sorted({item["name"] for summary in summaries for item in summary["top_inclusive"]})
    by_summary = {summary["label"]: {item["name"]: item for item in summary["top_inclusive"]} for summary in summaries}
    for name in names:
        values = {label: by_summary[label][name]["inclusive_ms"] for label in by_summary if name in by_summary[label]}
        if len(values) > 1 and max(values.values()) > 0:
            minimum = min(values.values())
            differences.append(
                {
                    "name": name,
                    "by_label_ms": values,
                    "spread_ms": round(max(values.values()) - minimum, 6),
                }
            )
    differences.sort(key=lambda item: (-item["spread_ms"], item["name"]))
    report = {
        "scenario": scenario,
        "traces": summaries,
        "differences": differences[:40],
        "comparable": len(summaries) >= 2 and all(not item["truncated"] and item["incomplete_spans"] == 0 for item in summaries),
        "notes": [
            "Trace spans are representative single-run observations and not low-overhead baselines.",
            "Cross-thread waits are linked by future_id and thread identity; missing parent links remain unassigned.",
        ],
    }
    return report


def trace_comparison_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Trace comparison: {report['scenario']}",
        "",
        "| Label | Events | Threads | Future count | Queue ms | Execution ms | Wait ms | Max end ms | Truncated |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for trace in report["traces"]:
        lines.append(
            f"| {trace['label']} | {trace['event_count']} | {trace['thread_count']} | {trace['future_count']} | "
            f"{trace['future_queue_ms']} | {trace['future_execution_ms']} | {trace['future_wait_ms']} | "
            f"{trace['max_end_ms']} | {trace['truncated']} |"
        )
    lines.extend(
        [
            "",
            "## Largest span differences",
            "",
            "| Span | By label (ms) | Spread ms |",
            "| --- | --- | ---: |",
        ]
    )
    for item in report["differences"]:
        rendered = ", ".join(f"{label}={value:.6g}" for label, value in sorted(item["by_label_ms"].items()))
        lines.append(f"| `{item['name']}` | {rendered} | {item['spread_ms']} |")
    return "\n".join(lines) + "\n"
