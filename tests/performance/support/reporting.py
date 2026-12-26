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

from .benchmark_metrics import calculate_percentile_value, capture_environment_metadata

BENCHMARK_REPORT_SCHEMA_VERSION = 1
REPOSITORY_ROOT_PATH = Path(__file__).resolve().parents[3]
DEFAULT_BENCHMARK_METRICS = (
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


def invoke_git_command(*parsed_argument_values: str) -> str:
    """Run one read-only Git command in the repository and return decoded stdout.

    Args:
        parsed_argument_values: Git subcommand and arguments passed without shell expansion.
    """
    try:
        git_completed_record = subprocess.run(
            ["git", *parsed_argument_values],
            cwd=REPOSITORY_ROOT_PATH,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        return git_completed_record.stdout.decode("utf8", errors="replace")
    except (OSError, subprocess.CalledProcessError):
        return ""


def resolve_git_identity_for_paths(identity_paths_record: tuple[str, ...]) -> dict[str, Any]:
    """Capture commit, dirty state and worktree fingerprint for selected source paths.

    Args:
        identity_paths_record: Repository-relative files and directories contributing to identity.
    """
    identity_paths_commit = invoke_git_command("rev-parse", "HEAD").strip() or None
    identity_paths_digest = hashlib.sha256()
    identity_paths_diff = invoke_git_command(
        "diff",
        "--binary",
        "HEAD",
        "--",
        *identity_paths_record,
        ":(exclude)**/*.md",
    )
    identity_paths_digest.update(identity_paths_diff.encode("utf8", errors="replace"))
    identity_paths_untracked = invoke_git_command(
        "ls-files",
        "--others",
        "--exclude-standard",
        "-z",
        "--",
        *identity_paths_record,
    )
    identity_paths_code_suffixes = {".py", ".ts", ".mts", ".cts", ".js", ".mjs", ".json", ".toml", ".txt", ".css", ".vue"}
    is_identity_paths_dirty = bool(identity_paths_diff.strip())
    for identity_paths_relative in sorted(untracked_path_text for untracked_path_text in identity_paths_untracked.split("\0") if untracked_path_text):
        if Path(identity_paths_relative).suffix.casefold() not in identity_paths_code_suffixes:
            continue
        artifact_file_path = REPOSITORY_ROOT_PATH / identity_paths_relative
        try:
            identity_paths_info = artifact_file_path.stat()
        except OSError:
            continue
        is_identity_paths_dirty = True
        identity_paths_digest.update(f"{identity_paths_relative}:{identity_paths_info.st_size}:{identity_paths_info.st_mtime_ns}\n".encode("utf8", errors="replace"))
    return {
        "commit": identity_paths_commit,
        "dirty": is_identity_paths_dirty,
        "worktree_fingerprint": identity_paths_digest.hexdigest(),
    }


def collect_git_identity() -> dict[str, Any]:
    """Collect benchmark code identity for production and performance source trees.
    """
    return resolve_git_identity_for_paths(("src", "tests/performance"))


_REPORTING_LAYER_FILE_PATHS = {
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


def collect_scenario_code_identity(code_identity_layer: str) -> dict[str, Any]:
    """Include the shared module runner and each layer's fixtures in report provenance.

    Args:
        code_identity_layer: Benchmark layer whose source and fixture paths define identity.
    """
    code_identity_paths = _REPORTING_LAYER_FILE_PATHS.get(code_identity_layer, ("src", "tests/performance"))
    return resolve_git_identity_for_paths((*code_identity_paths, "tests/performance/__main__.py", "tests/performance/__init__.py"))


def capture_system_environment(
    *system_environment_packages: str, destination_target_path: Path | None = None
) -> dict[str, Any]:
    """Capture Python packages, host platform and destination disk capacity for a report.

    Args:
        system_environment_packages: Distribution package names whose installed versions are recorded.
        destination_target_path: Filesystem path whose free and total disk bytes are reported.
    """
    recorded_measurement_values = capture_environment_metadata(*system_environment_packages)
    recorded_measurement_values.update(
        {
            "cpu_count": os.cpu_count(),
            "machine": platform.machine(),
            "release": platform.release(),
            "version": platform.version(),
        }
    )
    destination_target_path = destination_target_path or REPOSITORY_ROOT_PATH
    try:
        system_environment_usage = psutil.disk_usage(str(destination_target_path))
    except OSError:
        recorded_measurement_values["disk"] = None
    else:
        recorded_measurement_values["disk"] = {"total_bytes": system_environment_usage.total, "free_bytes": system_environment_usage.free}
    return recorded_measurement_values


def read_process_io_counters() -> dict[str, int | None]:
    """Read cumulative process read and write byte and operation counters.
    """
    try:
        io_counters_record = psutil.Process().io_counters()
    except (AttributeError, OSError, psutil.Error):
        return {"read_bytes": None, "write_bytes": None, "read_count": None, "write_count": None}
    return {
        "read_bytes": io_counters_record.read_bytes,
        "write_bytes": io_counters_record.write_bytes,
        "read_count": io_counters_record.read_count,
        "write_count": io_counters_record.write_count,
    }


def convert_report_paths(
    report_payload_value: Any, replacement_file_paths: Iterable[Path]
) -> Any:
    """Replace absolute filesystem paths in a report payload with stable placeholders.

    Args:
        report_payload_value: String, path, mapping or sequence recursively sanitized for reports.
        replacement_file_paths: Absolute paths replaced by their basename placeholders.
    """
    if isinstance(report_payload_value, str):
        for artifact_file_path in replacement_file_paths:
            private_path_text = str(artifact_file_path)
            if private_path_text and private_path_text in report_payload_value:
                report_payload_value = report_payload_value.replace(
                    private_path_text, f"<{artifact_file_path.name or 'path'}>"
                )
        return report_payload_value
    if isinstance(report_payload_value, Path):
        return convert_report_paths(str(report_payload_value), replacement_file_paths)
    if isinstance(report_payload_value, dict):
        return {
            lookup_key_name: convert_report_paths(
                recorded_entry_measurement, replacement_file_paths
            )
            for lookup_key_name, recorded_entry_measurement in report_payload_value.items()
        }
    if isinstance(report_payload_value, (list, tuple)):
        return [
            convert_report_paths(recorded_entry_measurement, replacement_file_paths)
            for recorded_entry_measurement in report_payload_value
        ]
    return report_payload_value


def sanitize_report_file_paths(report_payload_value: Any, *private_file_paths: Path) -> Any:
    """Remove absolute benchmark and repository paths from emitted reports.

    Args:
        report_payload_value: Benchmark report payload whose absolute paths are replaced.
        private_file_paths: Additional workspace paths that must not appear in emitted artifacts.
    """
    candidate_file_paths = [REPOSITORY_ROOT_PATH, *private_file_paths]
    candidate_file_paths.extend((Path.home(), Path.cwd()))
    unique_file_paths = tuple(
        dict.fromkeys(
            artifact_file_path.expanduser().resolve()
            for artifact_file_path in candidate_file_paths
            if str(artifact_file_path)
        )
    )
    return convert_report_paths(report_payload_value, unique_file_paths)


def convert_json_safe_payload(report_payload_value: Any) -> Any:
    """Convert paths and non-finite floats into JSON-safe report values.

    Args:
        report_payload_value: Value recursively normalized before JSON serialization.
    """
    if isinstance(report_payload_value, float) and not math.isfinite(report_payload_value):
        return None
    if isinstance(report_payload_value, Path):
        return report_payload_value.name
    if isinstance(report_payload_value, dict):
        return {
            str(lookup_key_name): convert_json_safe_payload(recorded_entry_measurement)
            for lookup_key_name, recorded_entry_measurement in report_payload_value.items()
        }
    if isinstance(report_payload_value, (list, tuple, set)):
        return [
            convert_json_safe_payload(recorded_entry_measurement)
            for recorded_entry_measurement in report_payload_value
        ]
    return report_payload_value


def write_json_report_file(artifact_file_path: Path, report_payload_value: Any) -> None:
    """Write one normalized JSON report artifact with deterministic formatting.

    Args:
        artifact_file_path: Destination JSON path whose parent directories are created.
        report_payload_value: Complete report payload serialized as UTF-8 JSON.
    """
    artifact_file_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_file_path.write_text(
        json.dumps(
            convert_json_safe_payload(report_payload_value),
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf8",
    )


def calculate_value_summary(recorded_measurement_values: list[float]) -> dict[str, Any]:
    """Calculate count, median, p95, minimum, maximum and mean for one metric.

    Args:
        recorded_measurement_values: Formal metric samples expressed in one consistent unit.
    """
    if not recorded_measurement_values:
        return {"count": 0}
    return {
        "count": len(recorded_measurement_values),
        "median": round(statistics.median(recorded_measurement_values), 6),
        "p95": round(calculate_percentile_value(recorded_measurement_values, 0.95), 6)
        if len(recorded_measurement_values) >= 5
        else None,
        "min": round(min(recorded_measurement_values), 6),
        "max": round(max(recorded_measurement_values), 6),
        "mean": round(statistics.fmean(recorded_measurement_values), 6),
    }


def calculate_row_summaries(
    measurement_row_records: list[dict[str, Any]],
    collected_metric_records: Iterable[str] = DEFAULT_BENCHMARK_METRICS,
) -> list[dict[str, Any]]:
    """Group measurement rows by label and load, then summarize each numeric metric.

    Args:
        measurement_row_records: Formal and warmup trial rows emitted by scenario contexts.
        collected_metric_records: Explicit metric names added to automatically discovered numeric columns.
    """
    grouped_result_records_mapping: dict[str, dict[str, Any]] = {}
    discovered_metric_names = set(collected_metric_records)
    for measurement_row_record in measurement_row_records:
        for lookup_key_name, recorded_measurement_value in measurement_row_record.items():
            if lookup_key_name in _NON_METRIC_ROW_FIELDS or lookup_key_name in {"label", "load", "input_bytes"}:
                continue
            if isinstance(recorded_measurement_value, (int, float)) and not isinstance(recorded_measurement_value, bool):
                discovered_metric_names.add(lookup_key_name)
    for measurement_row_record in measurement_row_records:
        rows_label_record = str(measurement_row_record.get("label", ""))
        rows_load_record = measurement_row_record.get("load") if isinstance(measurement_row_record.get("load"), dict) else {}
        rows_identity_record = json.dumps({"label": rows_label_record, "load": rows_load_record}, sort_keys=True, ensure_ascii=False)
        grouped_result_record = grouped_result_records_mapping.setdefault(
            rows_identity_record,
            {
                "label": rows_label_record,
                "load": rows_load_record,
                "samples": 0,
                "warmups": 0,
                "failures": 0,
                "metrics": {},
            },
        )
        if measurement_row_record.get("warmup"):
            grouped_result_record["warmups"] += 1
            continue
        grouped_result_record["samples"] += 1
        if measurement_row_record.get("failed") or measurement_row_record.get("validation_passed") is False:
            grouped_result_record["failures"] += 1
    formal_measurement_rows = [
        measurement_row_record
        for measurement_row_record in measurement_row_records
        if not measurement_row_record.get("warmup")
    ]
    for rows_identity_record, grouped_result_record in grouped_result_records_mapping.items():
        del rows_identity_record
        matching_measurement_rows = [
            measurement_row_record
            for measurement_row_record in formal_measurement_rows
            if str(measurement_row_record.get("label", "")) == grouped_result_record["label"]
            and (measurement_row_record.get("load") if isinstance(measurement_row_record.get("load"), dict) else {}) == grouped_result_record["load"]
        ]
        for selected_metric_name in sorted(discovered_metric_names):
            recorded_measurement_values = [
                float(measurement_row_record[selected_metric_name])
                for measurement_row_record in matching_measurement_rows
                if isinstance(measurement_row_record.get(selected_metric_name), (int, float))
                and not isinstance(measurement_row_record.get(selected_metric_name), bool)
            ]
            if recorded_measurement_values:
                grouped_result_record["metrics"][selected_metric_name] = (
                    calculate_value_summary(recorded_measurement_values)
                )
    return sorted(grouped_result_records_mapping.values(), key=lambda recorded_entry_measurement: (recorded_entry_measurement["label"], json.dumps(recorded_entry_measurement["load"], sort_keys=True)))


def render_summary_markdown(benchmark_report_payload: dict[str, Any]) -> str:
    """Render validation, aggregate metrics and profile views as Markdown.

    Args:
        benchmark_report_payload: Complete scenario report produced by one benchmark run.
    """
    report_markdown_lines = [
        f"# {benchmark_report_payload.get('title') or benchmark_report_payload.get('scenario')}",
        "",
        f"- Scenario: `{benchmark_report_payload.get('scenario')}`",
        f"- Mode: `{benchmark_report_payload.get('mode')}`",
        f"- Scale: `{benchmark_report_payload.get('scale')}`",
        f"- Rounds: `{benchmark_report_payload.get('protocol', {}).get('rounds')}` formal, `{benchmark_report_payload.get('protocol', {}).get('warmup_runs')}` warmup",
        f"- Validation: `{'passed' if benchmark_report_payload.get('validation', {}).get('passed') else 'failed'}`",
        "",
        "| Label | Load | Metric | n | Median | P95 | Min | Max |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for grouped_result_record in benchmark_report_payload.get("summary", []):
        summary_markdown_load = json.dumps(grouped_result_record.get("load", {}), ensure_ascii=False, sort_keys=True)
        for selected_metric_name, aggregate_statistics_record in grouped_result_record.get("metrics", {}).items():
            report_markdown_lines.append(
                f"| {grouped_result_record.get('label', '')} | `{summary_markdown_load}` | {selected_metric_name} | {aggregate_statistics_record.get('count', 0)} | "
                f"{format_report_metric(aggregate_statistics_record.get('median'))} | {format_report_metric(aggregate_statistics_record.get('p95'))} | "
                f"{format_report_metric(aggregate_statistics_record.get('min'))} | {format_report_metric(aggregate_statistics_record.get('max'))} |"
            )
    report_view_records = benchmark_report_payload.get("profile_views")
    if not isinstance(report_view_records, dict) or not report_view_records:
        report_view_records = {}
        for measurement_row_record in benchmark_report_payload.get("rows", []):
            if not measurement_row_record.get("warmup") and isinstance(measurement_row_record.get("profile"), dict):
                report_view_records.setdefault(str(measurement_row_record.get("label", "default")), measurement_row_record["profile"])
    if report_view_records:
        report_markdown_lines.extend(
            [
                "",
                "## Profile views",
                "",
                "Detailed instrumentation is diagnostic and is not the formal low-overhead timing.",
            ]
        )
        for summary_markdown_view_key, profiler_snapshot_record in list(report_view_records.items()):
            _append_profile_view(report_markdown_lines, str(summary_markdown_view_key), profiler_snapshot_record)
    return "\n".join(report_markdown_lines) + "\n"


def _append_profile_view(report_markdown_lines: list[str], profile_view_key: str, profiler_snapshot_record: dict[str, Any]) -> None:
    """Append database, hotspot, file-operation and future sections for one profiler snapshot.

    Args:
        report_markdown_lines: Accumulated Markdown lines receiving the rendered profile view.
        profile_view_key: Label and workload identity heading for the profile view.
        profiler_snapshot_record: Structured profiler summary containing views and hotspots.
    """
    profile_view_functions = profiler_snapshot_record.get("functions", {})
    report_markdown_lines.extend(
        [
            "",
            f"### {profile_view_key}",
            "",
            f"- Events: {profiler_snapshot_record.get('events')}; dropped: {profiler_snapshot_record.get('dropped_events')}; "
            f"root unaccounted ms: {profiler_snapshot_record.get('root_unaccounted_ms')}",
            "",
            "#### M01 Key nodes",
            "",
            "| Node | Calls | Errors | Inclusive ms | Exclusive ms |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for descriptive_name_text, profile_view_info in sorted(profile_view_functions.items(), key=lambda recorded_entry_measurement: (-recorded_entry_measurement[1].get("inclusive_ms", 0), recorded_entry_measurement[0]))[:18]:
        report_markdown_lines.append(
            f"| `{descriptive_name_text}` | {profile_view_info.get('calls', 0)} | {profile_view_info.get('errors', 0)} | "
            f"{format_report_metric(profile_view_info.get('inclusive_ms'))} | {format_report_metric(profile_view_info.get('exclusive_ms'))} |"
        )
    profile_view_database = profiler_snapshot_record.get("database") or {}
    profile_view_transactions = profile_view_database.get("transactions") or {}
    report_markdown_lines.extend(
        [
            "",
            "#### M02 Database tables, actions and transactions",
            "",
            "| Transaction | Attempted | Failed/rollback | Total ms | Avg ms | Max ms |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for record_kind_name in ("read", "write"):
        recorded_entry_measurement = profile_view_transactions.get(record_kind_name) or {}
        report_markdown_lines.append(
            f"| {record_kind_name} | {recorded_entry_measurement.get('attempted', 0)} | {recorded_entry_measurement.get('failed_or_rolled_back', 0)} | "
            f"{format_report_metric(recorded_entry_measurement.get('total_ms'))} | {format_report_metric(recorded_entry_measurement.get('avg_ms'))} | {format_report_metric(recorded_entry_measurement.get('max_ms'))} |"
        )
    report_markdown_lines.extend(
        [
            "",
            f"Commits: {format_report_metric(profile_view_transactions.get('commits'))}; commit errors: "
            f"{format_report_metric(profile_view_transactions.get('commit_errors'))}; rollbacks: {format_report_metric(profile_view_transactions.get('rollbacks'))}",
            "",
            "| Table | Action | SQL fingerprint | Calls | Batches | Param groups | Rowcount | Returned | Total ms | Max ms | Errors |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    rendered_statement_count = 0
    for database_table_name, profile_view_actions in sorted((profile_view_database.get("tables") or {}).items()):
        for operation_action_name, registry_entry_records in sorted(profile_view_actions.items()):
            for registry_entry_record in registry_entry_records:
                if rendered_statement_count >= 60:
                    break
                profile_view_rows_value = str(registry_entry_record.get("rowcount_total")) if registry_entry_record.get("rowcount_known") else "-"
                profile_view_returned_value = str(registry_entry_record.get("returned_rows_total")) if registry_entry_record.get("returned_rows_known") else "-"
                report_markdown_lines.append(
                    f"| `{database_table_name}` | {operation_action_name} | `{registry_entry_record.get('fingerprint', '')}` | {registry_entry_record.get('calls', 0)} | "
                    f"{registry_entry_record.get('batches', 0)} | {registry_entry_record.get('parameter_groups', 0)} | {profile_view_rows_value} | {profile_view_returned_value} | "
                    f"{format_report_metric((registry_entry_record.get('latency_ms') or {}).get('total_ms'))} | "
                    f"{format_report_metric((registry_entry_record.get('latency_ms') or {}).get('max_ms'))} | {registry_entry_record.get('errors', 0)} |"
                )
                rendered_statement_count += 1
    profile_view_multi = profile_view_database.get("multi_table") or []
    if profile_view_multi:
        report_markdown_lines.append("")
        report_markdown_lines.append(
            f"Multi-table statements: {len(profile_view_multi)} unique fingerprints; "
            f"{sum(recorded_entry_measurement.get('calls', 0) for recorded_entry_measurement in profile_view_multi)} executions (counted once in multi_table)."
        )
    profile_view_hotspots = profiler_snapshot_record.get("hotspots") or {}
    report_markdown_lines.extend(["", "#### M03 Function hotspots", ""])
    for profile_view_title, lookup_key_name in (
        ("Exclusive time", "by_exclusive"),
        ("Inclusive time", "by_inclusive"),
        ("Call count", "by_calls"),
    ):
        report_markdown_lines.extend(
            [
                f"**{profile_view_title}**",
                "",
                "| Function | Calls | Errors | Total incl ms | Total excl ms | Mean ms | Max ms | Caller/stage |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for recorded_entry_measurement in (profile_view_hotspots.get(lookup_key_name) or [])[:8]:
            profile_view_callers = recorded_entry_measurement.get("callers") or {}
            profile_view_caller_text = ", ".join(f"{descriptive_name_text}:{recorded_measurement_value.get('calls', 0)}" for descriptive_name_text, recorded_measurement_value in list(profile_view_callers.items())[:2])
            report_markdown_lines.append(
                f"| `{recorded_entry_measurement.get('name')}` | {recorded_entry_measurement.get('calls', 0)} | {recorded_entry_measurement.get('errors', 0)} | "
                f"{format_report_metric(recorded_entry_measurement.get('total_inclusive_ms'))} | {format_report_metric(recorded_entry_measurement.get('total_exclusive_ms'))} | "
                f"{format_report_metric(recorded_entry_measurement.get('mean_ms'))} | {format_report_metric(recorded_entry_measurement.get('max_ms'))} | {profile_view_caller_text or '-'} |"
            )
        report_markdown_lines.append("")
    profile_view_file_ops = profiler_snapshot_record.get("file_operations") or {}
    report_markdown_lines.extend(
        [
            "#### M04 File operations by stage",
            "",
            "| Stage | Boundary calls | Boundary ms | Primitive calls | Primitive ms | Example boundary bytes |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for workflow_stage_name, recorded_measurement_values in sorted((profile_view_file_ops.get("stages") or {}).items()):
        profile_view_boundaries = recorded_measurement_values.get("boundaries") or {}
        profile_view_primitives = recorded_measurement_values.get("primitives") or {}
        report_markdown_lines.append(
            f"| {workflow_stage_name} | {sum(profile_view_value_record.get('calls', 0) for profile_view_value_record in profile_view_boundaries.values())} | "
            f"{format_report_metric(round(sum(profile_view_value_record.get('total_ms', 0) for profile_view_value_record in profile_view_boundaries.values()), 6))} | "
            f"{sum(profile_view_value_record.get('calls', 0) for profile_view_value_record in profile_view_primitives.values())} | "
            f"{format_report_metric(round(sum(profile_view_value_record.get('total_ms', 0) for profile_view_value_record in profile_view_primitives.values()), 6))} | "
            f"{format_report_metric(recorded_measurement_values.get('example_bytes'))} |"
        )
    profile_view_futures = profiler_snapshot_record.get("futures") or []
    report_markdown_lines.extend(
        [
            "",
            "#### M05 Thread and future timeline summary",
            "",
            f"- Futures: {len(profile_view_futures)}; queue ms: "
            f"{round(sum(recorded_entry_measurement.get('queue_ms') or 0 for recorded_entry_measurement in profile_view_futures), 6)}; execution ms: "
            f"{round(sum(recorded_entry_measurement.get('execution_ms') or 0 for recorded_entry_measurement in profile_view_futures), 6)}; wait ms: "
            f"{round(sum(recorded_entry_measurement.get('wait_ms') or 0 for recorded_entry_measurement in profile_view_futures), 6)}",
            f"- Threads: {profiler_snapshot_record.get('threads', [])}",
        ]
    )


def format_report_metric(recorded_measurement_value: Any) -> str:
    """Format a nullable report metric for a Markdown table cell.

    Args:
        recorded_measurement_value: Numeric metric, text value or missing sample to render.
    """
    if recorded_measurement_value is None:
        return "-"
    if isinstance(recorded_measurement_value, float):
        return f"{recorded_measurement_value:.6g}"
    return str(recorded_measurement_value)


def compare_benchmark_reports(
    declared_reports_baseline: dict[str, Any], declared_reports_candidate: dict[str, Any]
) -> dict[str, Any]:
    """Compare two benchmark reports and calculate median deltas for matching workloads.

    Args:
        declared_reports_baseline: Reference report whose workload metrics form the denominator.
        declared_reports_candidate: Candidate report measured under comparable protocol settings.
    """
    comparison_incompatibility_reasons: list[str] = []
    comparison_warning_messages: list[str] = []
    if declared_reports_baseline.get("scenario") != declared_reports_candidate.get("scenario"):
        comparison_incompatibility_reasons.append("scenario differs")
    if declared_reports_baseline.get("layer") != declared_reports_candidate.get("layer"):
        comparison_incompatibility_reasons.append("layer differs")
    if declared_reports_baseline.get("scale") != declared_reports_candidate.get("scale"):
        comparison_incompatibility_reasons.append("scale differs")
    if declared_reports_baseline.get("mode") != declared_reports_candidate.get("mode"):
        comparison_incompatibility_reasons.append(
            "mode differs (instrumentation overhead comparison only)"
        )
    if declared_reports_baseline.get("code") != declared_reports_candidate.get("code"):
        comparison_warning_messages.append("code identity differs")
    if declared_reports_baseline.get("environment", {}).get("os") != declared_reports_candidate.get("environment", {}).get("os"):
        comparison_warning_messages.append("operating system differs")
    if declared_reports_baseline.get("environment", {}).get("cpu") != declared_reports_candidate.get("environment", {}).get("cpu"):
        comparison_warning_messages.append("CPU differs")
    if declared_reports_baseline.get("protocol", {}).get("rounds") != declared_reports_candidate.get("protocol", {}).get("rounds"):
        comparison_warning_messages.append("round count differs")
    if declared_reports_baseline.get("protocol", {}).get("cache_state") != declared_reports_candidate.get("protocol", {}).get("cache_state"):
        comparison_warning_messages.append("cache state differs")

    reports_base_groups_mapping = {(grouped_result_record.get("label"), json.dumps(grouped_result_record.get("load", {}), sort_keys=True)): grouped_result_record for grouped_result_record in declared_reports_baseline.get("summary", [])}
    reports_cand_groups_mapping = {(grouped_result_record.get("label"), json.dumps(grouped_result_record.get("load", {}), sort_keys=True)): grouped_result_record for grouped_result_record in declared_reports_candidate.get("summary", [])}
    if set(reports_base_groups_mapping) != set(reports_cand_groups_mapping):
        comparison_incompatibility_reasons.append("measured groups differ")
    collected_metric_records: list[dict[str, Any]] = []
    for measurement_group_key in sorted(set(reports_base_groups_mapping).intersection(reports_cand_groups_mapping)):
        reports_base_metrics = reports_base_groups_mapping[measurement_group_key].get("metrics", {})
        reports_cand_metrics = reports_cand_groups_mapping[measurement_group_key].get("metrics", {})
        for selected_metric_name in sorted(set(reports_base_metrics).intersection(reports_cand_metrics)):
            reports_base_median = reports_base_metrics[selected_metric_name].get("median")
            reports_cand_median = reports_cand_metrics[selected_metric_name].get("median")
            median_change_ratio = None
            reports_delta_pct = None
            if isinstance(reports_base_median, (int, float)) and isinstance(reports_cand_median, (int, float)):
                if reports_base_median:
                    median_change_ratio = reports_cand_median / reports_base_median
                    reports_delta_pct = (median_change_ratio - 1.0) * 100.0
            collected_metric_records.append(
                {
                    "label": measurement_group_key[0],
                    "load": reports_base_groups_mapping[measurement_group_key].get("load", {}),
                    "metric": selected_metric_name,
                    "baseline_median": reports_base_median,
                    "candidate_median": reports_cand_median,
                    "ratio": round(median_change_ratio, 6) if median_change_ratio is not None else None,
                    "delta_pct": round(reports_delta_pct, 3) if reports_delta_pct is not None else None,
                    "comparable": not comparison_incompatibility_reasons,
                }
            )
    return {
        "schema_version": BENCHMARK_REPORT_SCHEMA_VERSION,
        "compatible": not comparison_incompatibility_reasons,
        "reasons": comparison_incompatibility_reasons,
        "warnings": comparison_warning_messages,
        "metrics": collected_metric_records,
    }


def render_comparison_markdown(benchmark_report_payload: dict[str, Any]) -> str:
    """Render benchmark comparison compatibility, warnings and metric deltas as Markdown.

    Args:
        benchmark_report_payload: Comparison report returned by compare_benchmark_reports.
    """
    report_markdown_lines = [
        "# Benchmark comparison",
        "",
        f"- Compatible: `{benchmark_report_payload.get('compatible')}`",
        f"- Reasons: {', '.join(benchmark_report_payload.get('reasons', [])) or 'none'}",
        f"- Warnings: {', '.join(benchmark_report_payload.get('warnings', [])) or 'none'}",
        "",
        "| Label | Load | Metric | Baseline | Candidate | Delta % | Comparable |",
        "| --- | --- | --- | ---: | ---: | ---: | --- |",
    ]
    for measurement_row_record in benchmark_report_payload.get("metrics", []):
        report_markdown_lines.append(
            f"| {measurement_row_record['label']} | `{json.dumps(measurement_row_record['load'], sort_keys=True)}` | {measurement_row_record['metric']} | "
            f"{format_report_metric(measurement_row_record['baseline_median'])} | {format_report_metric(measurement_row_record['candidate_median'])} | "
            f"{format_report_metric(measurement_row_record['delta_pct'])} | {measurement_row_record['comparable']} |"
        )
    return "\n".join(report_markdown_lines) + "\n"
