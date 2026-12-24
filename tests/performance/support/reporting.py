"""Machine-readable benchmark report contracts, metadata capture and comparison."""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import statistics
import subprocess
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import psutil

from .common import environment, percentile

SCHEMA_VERSION = 1
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_METRICS = (
    "wall_ms",
    "cpu_ms",
    "rss_delta_bytes",
    "rss_peak_bytes",
    "process_read_bytes",
    "process_write_bytes",
)
_NON_METRIC_ROW_FIELDS = {
    "trial",
    "warmup",
    "validation_passed",
    "failed",
    "profile",
    "wall_s",
    "cpu_s",
    "rss_start",
    "rss_peak",
}


def _run_git(*args: str) -> str:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=REPO_ROOT,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        return completed.stdout.decode("utf8", errors="replace")
    except (OSError, subprocess.CalledProcessError):
        return ""


def _git_identity_for_paths(paths: tuple[str, ...]) -> dict[str, Any]:
    commit = _run_git("rev-parse", "HEAD").strip() or None
    digest = hashlib.sha256()
    diff = _run_git(
        "diff",
        "--binary",
        "HEAD",
        "--",
        *paths,
        ":(exclude)**/*.md",
    )
    digest.update(diff.encode("utf8", errors="replace"))
    untracked = _run_git(
        "ls-files",
        "--others",
        "--exclude-standard",
        "-z",
        "--",
        *paths,
    )
    code_suffixes = {".py", ".ts", ".mts", ".cts", ".js", ".mjs", ".json", ".toml", ".txt", ".css", ".vue"}
    dirty = bool(diff.strip())
    for relative in sorted(item for item in untracked.split("\0") if item):
        if Path(relative).suffix.casefold() not in code_suffixes:
            continue
        path = REPO_ROOT / relative
        try:
            info = path.stat()
        except OSError:
            continue
        dirty = True
        digest.update(f"{relative}:{info.st_size}:{info.st_mtime_ns}\n".encode("utf8", errors="replace"))
    return {
        "commit": commit,
        "dirty": dirty,
        "worktree_fingerprint": digest.hexdigest(),
    }


def git_identity() -> dict[str, Any]:
    return _git_identity_for_paths(("src", "tests/performance"))


_LAYER_PATHS = {
    "database": ("src/astrophoto/database", "tests/performance/database", "tests/performance/support"),
    "storage": (
        "src/astrophoto/storage",
        "src/astrophoto/services/media/decoding",
        "tests/performance/storage",
        "tests/performance/support",
    ),
    "workflow": ("src/astrophoto/services", "src/astrophoto/database", "tests/performance/workflow", "tests/performance/support"),
    "http": ("src/astrophoto/api", "src/astrophoto/services", "tests/performance/http", "tests/performance/support"),
    "mcp": ("src/astrophoto/mcp", "src/astrophoto/services", "tests/performance/mcp", "tests/performance/support"),
    "frontend": (
        "src/frontend",
        "tests/performance/frontend",
        "tests/performance/support",
    ),
    "journeys": (
        "src/astrophoto",
        "tests/performance/journeys",
        "tests/performance/support",
        "tests/support/host",
    ),
}


def scenario_code_identity(layer: str) -> dict[str, Any]:
    """Include the shared module runner and each layer's fixtures in report provenance."""
    paths = _LAYER_PATHS.get(layer, ("src", "tests/performance"))
    return _git_identity_for_paths((*paths, "tests/performance/__main__.py", "tests/performance/__init__.py"))


def system_environment(*packages: str, target: Path | None = None) -> dict[str, Any]:
    values = environment(*packages)
    values.update(
        {
            "cpu_count": os.cpu_count(),
            "machine": platform.machine(),
            "release": platform.release(),
            "version": platform.version(),
        }
    )
    target = target or REPO_ROOT
    try:
        usage = psutil.disk_usage(str(target))
    except OSError:
        values["disk"] = None
    else:
        values["disk"] = {"total_bytes": usage.total, "free_bytes": usage.free}
    return values


def process_io() -> dict[str, int | None]:
    try:
        counters = psutil.Process().io_counters()
    except (AttributeError, OSError, psutil.Error):
        return {"read_bytes": None, "write_bytes": None, "read_count": None, "write_count": None}
    return {
        "read_bytes": counters.read_bytes,
        "write_bytes": counters.write_bytes,
        "read_count": counters.read_count,
        "write_count": counters.write_count,
    }


def _convert_paths(value: Any, paths: Iterable[Path]) -> Any:
    if isinstance(value, str):
        for path in paths:
            rendered = str(path)
            if rendered and rendered in value:
                value = value.replace(rendered, f"<{path.name or 'path'}>")
        return value
    if isinstance(value, Path):
        return _convert_paths(str(value), paths)
    if isinstance(value, dict):
        return {key: _convert_paths(item, paths) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_convert_paths(item, paths) for item in value]
    return value


def redact_paths(value: Any, *paths: Path) -> Any:
    """Remove absolute benchmark and repository paths from emitted reports."""
    candidates = [REPO_ROOT, *paths]
    candidates.extend((Path.home(), Path.cwd()))
    unique = tuple(dict.fromkeys(path.expanduser().resolve() for path in candidates if str(path)))
    return _convert_paths(value, unique)


def json_safe(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Path):
        return value.name
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item) for item in value]
    return value


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(json_safe(value), ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf8",
    )


def summarize_values(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0}
    return {
        "count": len(values),
        "median": round(statistics.median(values), 6),
        "p95": round(percentile(values, 0.95), 6) if len(values) >= 5 else None,
        "min": round(min(values), 6),
        "max": round(max(values), 6),
        "mean": round(statistics.fmean(values), 6),
    }


def summarize_rows(
    rows: list[dict[str, Any]],
    metrics: Iterable[str] = DEFAULT_METRICS,
) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    metric_names = tuple(metrics)
    auto = set(metric_names)
    for row in rows:
        for key, value in row.items():
            if key in _NON_METRIC_ROW_FIELDS or key in {"label", "load", "input_bytes"}:
                continue
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                auto.add(key)
    for row in rows:
        label = str(row.get("label", ""))
        load = row.get("load") if isinstance(row.get("load"), dict) else {}
        identity = json.dumps({"label": label, "load": load}, sort_keys=True, ensure_ascii=False)
        group = groups.setdefault(
            identity,
            {
                "label": label,
                "load": load,
                "samples": 0,
                "warmups": 0,
                "failures": 0,
                "metrics": {},
            },
        )
        if row.get("warmup"):
            group["warmups"] += 1
            continue
        group["samples"] += 1
        if row.get("failed") or row.get("validation_passed") is False:
            group["failures"] += 1
    formal = [row for row in rows if not row.get("warmup")]
    for identity, group in groups.items():
        del identity
        samples = [
            row
            for row in formal
            if str(row.get("label", "")) == group["label"]
            and (row.get("load") if isinstance(row.get("load"), dict) else {}) == group["load"]
        ]
        for metric in sorted(auto):
            values = [
                float(row[metric]) for row in samples if isinstance(row.get(metric), (int, float)) and not isinstance(row.get(metric), bool)
            ]
            if values:
                group["metrics"][metric] = summarize_values(values)
    return sorted(groups.values(), key=lambda item: (item["label"], json.dumps(item["load"], sort_keys=True)))


def summary_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# {report.get('title') or report.get('scenario')}",
        "",
        f"- Scenario: `{report.get('scenario')}`",
        f"- Mode: `{report.get('mode')}`",
        f"- Scale: `{report.get('scale')}`",
        f"- Rounds: `{report.get('protocol', {}).get('rounds')}` formal, `{report.get('protocol', {}).get('warmup_runs')}` warmup",
        f"- Validation: `{'passed' if report.get('validation', {}).get('passed') else 'failed'}`",
        "",
        "| Label | Load | Metric | n | Median | P95 | Min | Max |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for group in report.get("summary", []):
        load = json.dumps(group.get("load", {}), ensure_ascii=False, sort_keys=True)
        for metric, stats in group.get("metrics", {}).items():
            lines.append(
                f"| {group.get('label', '')} | `{load}` | {metric} | {stats.get('count', 0)} | "
                f"{_display(stats.get('median'))} | {_display(stats.get('p95'))} | "
                f"{_display(stats.get('min'))} | {_display(stats.get('max'))} |"
            )
    views = report.get("profile_views")
    if not isinstance(views, dict) or not views:
        views = {}
        for row in report.get("rows", []):
            if not row.get("warmup") and isinstance(row.get("profile"), dict):
                views.setdefault(str(row.get("label", "default")), row["profile"])
    if views:
        lines.extend(
            [
                "",
                "## Profile views",
                "",
                "Detailed instrumentation is diagnostic and is not the formal low-overhead timing.",
            ]
        )
        for view_key, profile in list(views.items()):
            _append_profile_view(lines, str(view_key), profile)
    return "\n".join(lines) + "\n"


def _append_profile_view(lines: list[str], view_key: str, profile: dict[str, Any]) -> None:
    functions = profile.get("functions", {})
    lines.extend(
        [
            "",
            f"### {view_key}",
            "",
            f"- Events: {profile.get('events')}; dropped: {profile.get('dropped_events')}; "
            f"root unaccounted ms: {profile.get('root_unaccounted_ms')}",
            "",
            "#### M01 Key nodes",
            "",
            "| Node | Calls | Errors | Inclusive ms | Exclusive ms |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for name, info in sorted(functions.items(), key=lambda item: (-item[1].get("inclusive_ms", 0), item[0]))[:18]:
        lines.append(
            f"| `{name}` | {info.get('calls', 0)} | {info.get('errors', 0)} | "
            f"{_display(info.get('inclusive_ms'))} | {_display(info.get('exclusive_ms'))} |"
        )
    database = profile.get("database") or {}
    transactions = database.get("transactions") or {}
    lines.extend(
        [
            "",
            "#### M02 Database tables, actions and transactions",
            "",
            "| Transaction | Attempted | Failed/rollback | Total ms | Avg ms | Max ms |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for kind in ("read", "write"):
        item = transactions.get(kind) or {}
        lines.append(
            f"| {kind} | {item.get('attempted', 0)} | {item.get('failed_or_rolled_back', 0)} | "
            f"{_display(item.get('total_ms'))} | {_display(item.get('avg_ms'))} | {_display(item.get('max_ms'))} |"
        )
    lines.extend(
        [
            "",
            f"Commits: {_display(transactions.get('commits'))}; commit errors: "
            f"{_display(transactions.get('commit_errors'))}; rollbacks: {_display(transactions.get('rollbacks'))}",
            "",
            "| Table | Action | SQL fingerprint | Calls | Batches | Param groups | Rowcount | Returned | Total ms | Max ms | Errors |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    table_rows = 0
    for table, actions in sorted((database.get("tables") or {}).items()):
        for action, entries in sorted(actions.items()):
            for entry in entries:
                if table_rows >= 60:
                    break
                rows_value = str(entry.get("rowcount_total")) if entry.get("rowcount_known") else "-"
                returned_value = str(entry.get("returned_rows_total")) if entry.get("returned_rows_known") else "-"
                lines.append(
                    f"| `{table}` | {action} | `{entry.get('fingerprint', '')}` | {entry.get('calls', 0)} | "
                    f"{entry.get('batches', 0)} | {entry.get('parameter_groups', 0)} | {rows_value} | {returned_value} | "
                    f"{_display((entry.get('latency_ms') or {}).get('total_ms'))} | "
                    f"{_display((entry.get('latency_ms') or {}).get('max_ms'))} | {entry.get('errors', 0)} |"
                )
                table_rows += 1
    multi = database.get("multi_table") or []
    if multi:
        lines.append("")
        lines.append(
            f"Multi-table statements: {len(multi)} unique fingerprints; "
            f"{sum(item.get('calls', 0) for item in multi)} executions (counted once in multi_table)."
        )
    hotspots = profile.get("hotspots") or {}
    lines.extend(["", "#### M03 Function hotspots", ""])
    for title, key in (
        ("Exclusive time", "by_exclusive"),
        ("Inclusive time", "by_inclusive"),
        ("Call count", "by_calls"),
    ):
        lines.extend(
            [
                f"**{title}**",
                "",
                "| Function | Calls | Errors | Total incl ms | Total excl ms | Mean ms | Max ms | Caller/stage |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for item in (hotspots.get(key) or [])[:8]:
            callers = item.get("callers") or {}
            caller_text = ", ".join(f"{name}:{value.get('calls', 0)}" for name, value in list(callers.items())[:2])
            lines.append(
                f"| `{item.get('name')}` | {item.get('calls', 0)} | {item.get('errors', 0)} | "
                f"{_display(item.get('total_inclusive_ms'))} | {_display(item.get('total_exclusive_ms'))} | "
                f"{_display(item.get('mean_ms'))} | {_display(item.get('max_ms'))} | {caller_text or '-'} |"
            )
        lines.append("")
    file_ops = profile.get("file_operations") or {}
    lines.extend(
        [
            "#### M04 File operations by stage",
            "",
            "| Stage | Boundary calls | Boundary ms | Primitive calls | Primitive ms | Example boundary bytes |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for stage, values in sorted((file_ops.get("stages") or {}).items()):
        boundaries = values.get("boundaries") or {}
        primitives = values.get("primitives") or {}
        lines.append(
            f"| {stage} | {sum(v.get('calls', 0) for v in boundaries.values())} | "
            f"{_display(round(sum(v.get('total_ms', 0) for v in boundaries.values()), 6))} | "
            f"{sum(v.get('calls', 0) for v in primitives.values())} | "
            f"{_display(round(sum(v.get('total_ms', 0) for v in primitives.values()), 6))} | "
            f"{_display(values.get('example_bytes'))} |"
        )
    futures = profile.get("futures") or []
    lines.extend(
        [
            "",
            "#### M05 Thread and future timeline summary",
            "",
            f"- Futures: {len(futures)}; queue ms: "
            f"{round(sum(item.get('queue_ms') or 0 for item in futures), 6)}; execution ms: "
            f"{round(sum(item.get('execution_ms') or 0 for item in futures), 6)}; wait ms: "
            f"{round(sum(item.get('wait_ms') or 0 for item in futures), 6)}",
            f"- Threads: {profile.get('threads', [])}",
        ]
    )


def _display(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def compare_reports(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    warnings: list[str] = []
    if baseline.get("scenario") != candidate.get("scenario"):
        reasons.append("scenario differs")
    if baseline.get("layer") != candidate.get("layer"):
        reasons.append("layer differs")
    if baseline.get("scale") != candidate.get("scale"):
        reasons.append("scale differs")
    if baseline.get("mode") != candidate.get("mode"):
        reasons.append("mode differs (instrumentation overhead comparison only)")
    if baseline.get("code") != candidate.get("code"):
        warnings.append("code identity differs")
    if baseline.get("environment", {}).get("os") != candidate.get("environment", {}).get("os"):
        warnings.append("operating system differs")
    if baseline.get("environment", {}).get("cpu") != candidate.get("environment", {}).get("cpu"):
        warnings.append("CPU differs")
    if baseline.get("protocol", {}).get("rounds") != candidate.get("protocol", {}).get("rounds"):
        warnings.append("round count differs")
    if baseline.get("protocol", {}).get("cache_state") != candidate.get("protocol", {}).get("cache_state"):
        warnings.append("cache state differs")

    base_groups = {(group.get("label"), json.dumps(group.get("load", {}), sort_keys=True)): group for group in baseline.get("summary", [])}
    cand_groups = {(group.get("label"), json.dumps(group.get("load", {}), sort_keys=True)): group for group in candidate.get("summary", [])}
    if set(base_groups) != set(cand_groups):
        reasons.append("measured groups differ")
    metrics: list[dict[str, Any]] = []
    for key in sorted(set(base_groups).intersection(cand_groups)):
        base_metrics = base_groups[key].get("metrics", {})
        cand_metrics = cand_groups[key].get("metrics", {})
        for metric in sorted(set(base_metrics).intersection(cand_metrics)):
            base_median = base_metrics[metric].get("median")
            cand_median = cand_metrics[metric].get("median")
            ratio = None
            delta_pct = None
            if isinstance(base_median, (int, float)) and isinstance(cand_median, (int, float)):
                if base_median:
                    ratio = cand_median / base_median
                    delta_pct = (ratio - 1.0) * 100.0
            metrics.append(
                {
                    "label": key[0],
                    "load": base_groups[key].get("load", {}),
                    "metric": metric,
                    "baseline_median": base_median,
                    "candidate_median": cand_median,
                    "ratio": round(ratio, 6) if ratio is not None else None,
                    "delta_pct": round(delta_pct, 3) if delta_pct is not None else None,
                    "comparable": not reasons,
                }
            )
    return {
        "schema_version": SCHEMA_VERSION,
        "compatible": not reasons,
        "reasons": reasons,
        "warnings": warnings,
        "metrics": metrics,
    }


def comparison_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Benchmark comparison",
        "",
        f"- Compatible: `{report.get('compatible')}`",
        f"- Reasons: {', '.join(report.get('reasons', [])) or 'none'}",
        f"- Warnings: {', '.join(report.get('warnings', [])) or 'none'}",
        "",
        "| Label | Load | Metric | Baseline | Candidate | Delta % | Comparable |",
        "| --- | --- | --- | ---: | ---: | ---: | --- |",
    ]
    for row in report.get("metrics", []):
        lines.append(
            f"| {row['label']} | `{json.dumps(row['load'], sort_keys=True)}` | {row['metric']} | "
            f"{_display(row['baseline_median'])} | {_display(row['candidate_median'])} | "
            f"{_display(row['delta_pct'])} | {row['comparable']} |"
        )
    return "\n".join(lines) + "\n"
