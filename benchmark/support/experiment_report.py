"""Validate samples, keep profiler counters separate and compare named steps."""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median
from uuid import uuid4

from .reporting import compare_reports, write_json


def _key(row: dict) -> str:
    return json.dumps([row["label"], row["load"]], sort_keys=True, ensure_ascii=False)


def _duration(row: dict) -> float:
    value = row.get("total_ms", row.get("wall_ms"))
    if not isinstance(value, (int, float)) or value <= 0 or not math.isfinite(value):
        raise ValueError("Missing or invalid formal duration")
    return value


def spread(rows: list[dict]) -> float:
    values = [_duration(row) for row in rows]
    return (max(values) - min(values)) / median(values) * 100


def group_rows(reports: list[dict]) -> tuple[dict, dict]:
    times = defaultdict(list)
    profile = {}
    for report in reports:
        if not report["validation"]["passed"] or not report["rows"]:
            raise ValueError("Scenario validation failed")
        groups = defaultdict(list)
        if report["mode"] == "profile" and not times:
            raise ValueError("Missing timing evidence before profile")
        for row in report["rows"]:
            if row["failed"] or not row["validation_passed"]:
                raise ValueError(f"Failed output check for {row['label']}")
            if not row["warmup"]:
                groups[_key(row)].append(row)
        if not groups or (times and groups.keys() != times.keys()):
            raise ValueError("Measured groups or loads changed")
        for key, rows in groups.items():
            if len(rows) != report["protocol"]["rounds"]:
                raise ValueError("Incomplete measurement group")
            if report["mode"] == "benchmark":
                times[key].extend(rows)
            elif report["mode"] == "profile":
                probe = rows[0].get("profile", {})
                if probe.get("truncated") or not probe.get("functions") or key in profile:
                    raise ValueError("Missing, repeated or truncated profile")
                profile[key] = probe
            else:
                raise ValueError("Unsupported experiment mode")
            if len({"total_ms" in row for row in times[key]}) > 1:
                raise ValueError("Timing boundary changed during measurement")
            output_sizes = {row.get("output_bytes") for row in [*times[key], *rows]}
            if len(output_sizes) > 1:
                raise ValueError("Inconsistent output size")
    return dict(times), profile


def _diagnostics(probe: dict) -> dict:
    functions = probe.get("functions", {})
    database = probe.get("database", {})
    transactions = database.get("transactions", {})
    actions = database.get("statement_actions")
    futures = probe.get("futures", [])
    counters = {
        name: functions.get(node, {}).get("calls")
        for name, node in {
            "sql": "db.sql",
            "stat": "file.os.stat",
            "flush": "db.orm_flush",
            "writes": "db.transaction.write",
            "reads": "db.transaction.read",
            "fsync": "file.os.fsync",
            "rename": "file.os.rename",
            "open_io": "file.io.open",
            "open_builtin": "file.builtins.open",
            "stream_write": "file.stream_write",
            "stream_read": "file.stream_read",
        }.items()
    }
    counters.update(
        savepoints=actions.get("SAVEPOINT", 0) if actions else None,
        commits=transactions.get("commits"),
        rollbacks=transactions.get("rollbacks"),
        threads=len(probe["threads"]) if "threads" in probe else None,
        futures=len(futures) if probe else None,
        **{metric: sum(item.get(metric) or 0 for item in futures) if futures else None for metric in ("queue_ms", "wait_ms")},
    )
    ordered = sorted(functions, key=lambda name: functions[name]["exclusive_ms"], reverse=True)
    return {"counters": counters, "hotspots": ordered[:5], "nodes": functions}


def analyze(config: dict, step: dict, reports: list[dict]) -> dict:
    times, profiles = group_rows(reports)
    if not times or (config["profile"] and profiles.keys() != times.keys()):
        raise ValueError("Missing formal samples or diagnostic evidence")
    cases = {}
    for key, rows in times.items():
        first = rows[0]
        values = [_duration(row) for row in rows]
        duration = median(values)
        count = first["load"].get("count")
        metrics = {
            field: median(row[field] for row in rows)
            for field in first
            if field not in ("trial", "warmup") and all(type(row.get(field)) in (float, int) for row in rows)
        }
        cases[key] = {
            "label": first["label"],
            "load": first["load"],
            "output_bytes": first.get("output_bytes"),
            "metric": "total_ms" if "total_ms" in first else "wall_ms",
            "n": len(rows),
            "median_ms": duration,
            "min_ms": min(values),
            "max_ms": max(values),
            "spread_pct": spread(rows),
            "unstable": spread(rows) > config["threshold"],
            "items_per_s": count * 1000 / duration if isinstance(count, int) and count > 0 else None,
            "metrics": metrics,
            **_diagnostics(profiles.get(key, {})),
        }
    return {"step": step["name"], "code": step["code"], "runs": step["runs"], "cases": cases, "first": reports[0]}


def _delta(value, reference):
    return round((value / reference - 1) * 100, 3) if value is not None and reference else None


def _display(value):
    return "N/A" if value is None else str(round(value, 3)) if isinstance(value, float) else str(value)


def render(root: Path, state: dict, results: list[dict]) -> None:
    batch = uuid4().hex[:12]
    snapshot = root / "reports" / batch
    base = results[0]
    flat = []
    config = state["config"]
    lines = [
        f"# {config['scenario']} · {config['scale']}",
        "",
        f"Seed {config['seed']}. One warmup per timing block. Maximum {config['max_runs']} formal samples per group.",
        f"Range / median above {config['threshold']}% marks an uncertain result. All included output checks passed.",
        "Benchmark medians exclude warmups and instrumentation. Counts and exclusive hotspots use a separate profile.",
        "Changes are relative to baseline. A positive time delta means slower. Sequential steps do not establish causality.",
        "N/A indicates unavailable measurements. SQL includes savepoint statements.",
        "Same-revision repeats measure variability, not an optimization. Uncertain deltas are descriptive only.",
        "",
        f"Report {batch} · [CSV](reports/{batch}/comparison.csv) · [JSON](reports/{batch}/comparison.json) · [Protocol](manifest.json)",
    ]
    previous = base
    for result in results:
        comparison = compare_reports(base["first"], result["first"])
        if base["first"]["validation"]["checks"] != result["first"]["validation"]["checks"]:
            raise ValueError("Output validation contract changed")
        if not comparison["compatible"] or result["cases"].keys() != base["cases"].keys():
            raise ValueError(f"Incompatible comparison: {comparison['reasons']}")
        lines.extend(
            [
                "",
                f"## {result['step']}",
                "",
                "Baseline" if result is base else "Same-revision repeat" if result["code"] == base["code"] else "Changed revision",
                "",
                " · ".join(
                    f"[{run['mode']} {index}]({Path(run['path']).with_suffix('.md').as_posix()})"
                    for index, run in enumerate(result["runs"], 1)
                ),
                "",
                "| Group | n | ms (min / median / max) | Range % | Time Δ % | Items/s | Rate Δ % | SQL | SAVEPOINT | stat | Writes | Status |",
                "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
            ]
        )
        hotspots = []
        for key, case in result["cases"].items():
            ref = base["cases"][key]
            prev = previous["cases"][key]
            if any(case[k] != ref[k] for k in ("output_bytes", "metric")):
                raise ValueError("Output size or timing boundary changed")
            counters = case["counters"]
            case.update(
                time_delta_pct=_delta(case["median_ms"], ref["median_ms"]),
                rate_delta_pct=_delta(case["items_per_s"], ref["items_per_s"]),
                previous_time_delta_pct=_delta(case["median_ms"], prev["median_ms"]),
                status="uncertain" if ref["unstable"] or case["unstable"] else "measured",
                count_delta={k: v - ref["counters"][k] for k, v in counters.items() if v is not None and ref["counters"][k] is not None},
            )
            summary = {k: v for k, v in case.items() if not isinstance(v, (dict, list))}
            flat.append(
                {
                    "step": result["step"],
                    **summary,
                    "load": json.dumps(case["load"], sort_keys=True),
                    **counters,
                    **{f"delta_{k}": v for k, v in case["count_delta"].items()},
                    **{f"median_{k}": v for k, v in case["metrics"].items()},
                }
            )
            values = [
                case["label"],
                case["n"],
                " / ".join(_display(case[k]) for k in ("min_ms", "median_ms", "max_ms")),
                case["spread_pct"],
                case["time_delta_pct"],
                case["items_per_s"],
                case["rate_delta_pct"],
                counters["sql"],
                counters["savepoints"],
                counters["stat"],
                counters["writes"],
                case["status"],
            ]
            lines.append("| " + " | ".join(_display(v).replace("|", "&#124;") for v in values) + " |")
            top = [f"{name} ({case['nodes'][name]['exclusive_ms']:.2f} ms)" for name in case["hotspots"][:3]]
            if top:
                hotspots.append(f"- {case['label']} — " + ", ".join(top))
        if hotspots:
            lines.extend(["", "Top exclusive time by group", "", *hotspots])
        previous = result
    write_json(
        snapshot / "comparison.json",
        {
            "report_id": batch,
            "config": config,
            "environment": state["environment"],
            "steps": [{k: v for k, v in result.items() if k != "first"} for result in results],
        },
    )
    with (snapshot / "comparison.csv").open("w", encoding="utf8", newline="") as stream:
        for row in flat:
            row["report_id"] = batch
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in flat for k in row)))
        writer.writeheader()
        writer.writerows(flat)
    # Publish both data files through a single atomic switch of the Markdown entry point.
    index = root / f"report-{batch}.tmp"
    index.write_text("\n".join(lines) + "\n", encoding="utf8")
    index.replace(root / "report.md")
