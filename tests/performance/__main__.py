"""Discover, run and compare AstroPhoto performance benchmarks."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path
from uuid import uuid4

from tests.performance import PROJECT_ROOT_PATH
from tests.performance.support.reporting import (
    SCHEMA_VERSION,
    compare_reports,
    comparison_markdown,
    git_identity,
    redact_paths,
    summary_markdown,
    system_environment,
    write_json,
)
from tests.performance.support.scenario import Scenario, ScenarioContext
from tests.performance.support.trace_compare import compare_trace_files, trace_comparison_markdown

REPORT_ROOT = PROJECT_ROOT_PATH / ".artifact/performance/reports"


def _select_scenarios(parsed_argument_values: argparse.Namespace) -> list[Scenario]:
    """Load only the requested test module without a central registry.

    Args:
        parsed_argument_values: Value supplied as parsed argument values.
    """
    scenarios_parts_record = parsed_argument_values.module.split(".")
    if len(scenarios_parts_record) != 2 or not all(scenarios_part_record.isidentifier() for scenarios_part_record in scenarios_parts_record):
        raise SystemExit("Expected a module such as storage.fits_import")
    destination_target_path = Path(__file__).parent.joinpath(*scenarios_parts_record).with_suffix(".py")
    if not destination_target_path.is_file() or scenarios_parts_record[0] == "support" or scenarios_parts_record[1].startswith("test_"):
        raise SystemExit(f"Unknown performance module: {parsed_argument_values.module}")
    imported_module_name = import_module(f"tests.performance.{parsed_argument_values.module}")
    scenario_export_name = (
        f"{scenarios_parts_record[0].upper()}_BENCHMARK_SCENARIOS"
        if scenarios_parts_record[0] in {"database", "storage"}
        else {
            "http.business": "HTTP_BUSINESS_SCENARIOS",
            "http.management": "HTTP_MANAGEMENT_SCENARIOS",
            "mcp.business": "MCP_BUSINESS_SCENARIOS",
            "mcp.management": "MCP_MANAGEMENT_SCENARIOS",
            "journeys.host_business": "JOURNEY_HOST_SCENARIOS",
            "frontend.business": "FRONTEND_BUSINESS_SCENARIOS",
        }.get(parsed_argument_values.module, "SCENARIOS")
    )
    scenarios_cases_record = getattr(imported_module_name, scenario_export_name, ())
    scenarios_selected_record_values = [scenarios_case_record for scenarios_case_record in scenarios_cases_record if not parsed_argument_values.scenario or scenarios_case_record.id == parsed_argument_values.scenario]
    if not scenarios_selected_record_values or len({scenarios_case_record.id for scenarios_case_record in scenarios_selected_record_values}) != len(scenarios_selected_record_values):
        raise SystemExit("Missing or duplicate scenario in the selected module")
    return scenarios_selected_record_values


def format_sanitized_command(sanitized_command_argv_values: list[str]) -> list[str]:
    """Redact local paths before persisting the invocation.

    Args:
        sanitized_command_argv_values: Value supplied as sanitized command argv values.
    """
    sanitized_command_sanitized_values = []
    for recorded_measurement_value in sanitized_command_argv_values:
        sanitized_command_text = str(recorded_measurement_value)
        for artifact_file_path, sanitized_command_label in ((PROJECT_ROOT_PATH, "<repo>"), (Path.cwd().resolve(), "<cwd>")):
            sanitized_command_rendered = str(artifact_file_path)
            if sanitized_command_rendered and sanitized_command_rendered in sanitized_command_text:
                sanitized_command_text = sanitized_command_text.replace(sanitized_command_rendered, sanitized_command_label)
        sanitized_command_sanitized_values.append(sanitized_command_text)
    return sanitized_command_sanitized_values


def prepare_fresh_output_path(artifact_file_path: Path) -> Path:
    """Reserve a report directory without overwriting prior evidence.

    Args:
        artifact_file_path: Value supplied as artifact file path.
    """
    fresh_output_resolved = artifact_file_path.expanduser().resolve()
    if fresh_output_resolved.exists() and (not fresh_output_resolved.is_dir() or any(fresh_output_resolved.iterdir())):
        raise SystemExit(f"Choose a fresh benchmark output directory: {fresh_output_resolved}")
    fresh_output_resolved.mkdir(parents=True, exist_ok=True)
    return fresh_output_resolved


def run_list_command(parsed_argument_values: argparse.Namespace) -> int:
    """Show module-local workloads, modes and source locations.

    Args:
        parsed_argument_values: Value supplied as parsed argument values.
    """
    command_list_scenarios = _select_scenarios(parsed_argument_values)
    if parsed_argument_values.json:
        print(
            json.dumps(
                [
                    {
                        "id": command_list_scenario.id,
                        "layer": command_list_scenario.layer,
                        "business": command_list_scenario.business,
                        "title": command_list_scenario.title,
                        "description": command_list_scenario.description,
                        "scales": sorted(command_list_scenario.scales),
                        "default_scale": command_list_scenario.default_scale,
                        "modes": list(command_list_scenario.modes),
                        "entry": command_list_scenario.entry,
                    }
                    for command_list_scenario in command_list_scenarios
                ],
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    for command_list_scenario in command_list_scenarios:
        print(
            f"{command_list_scenario.id:32s} {command_list_scenario.layer:10s} {command_list_scenario.business:18s} "
            f"scales={','.join(command_list_scenario.scales)} modes={','.join(command_list_scenario.modes)}"
        )
        print(f"  {command_list_scenario.title}: {command_list_scenario.description}")
    return 0


def measure_benchmark_scenario(execution_context_record: ScenarioContext) -> dict:
    """Run one case and persist its validated report and optional trace comparison.

    Args:
        execution_context_record: Value supplied as execution context record.
    """
    scenario_record_value, scale_record_value, output_directory_record = execution_context_record.scenario, execution_context_record.scale, execution_context_record.output_dir
    phase_start_timestamp = time.perf_counter()
    raised_error_value: str | None = None
    try:
        scenario_record_value.runner(execution_context_record)
    except BaseException as handled_exception_value:
        raised_error_value = f"{type(handled_exception_value).__name__}: {handled_exception_value}"
    benchmark_report_payload = redact_paths(execution_context_record.report(), PROJECT_ROOT_PATH, output_directory_record)
    if not raised_error_value and not benchmark_report_payload["validation"]["passed"]:
        raised_error_value = "No validated samples or a sample failed"
    trace_comparison_files: list[str] = []
    if execution_context_record.mode == "trace" and len(execution_context_record.trace_files) > 1:
        comparison_record_value = compare_trace_files(output_directory_record, scenario_record_value.id, execution_context_record.trace_files)
        comparison_json_record = output_directory_record / f"{scenario_record_value.id}.trace-comparison.json"
        comparison_md_record = output_directory_record / f"{scenario_record_value.id}.trace-comparison.md"
        write_json(comparison_json_record, comparison_record_value)
        comparison_md_record.write_text(trace_comparison_markdown(comparison_record_value), encoding="utf8")
        trace_comparison_files = [comparison_json_record.name, comparison_md_record.name]
        benchmark_report_payload["trace_comparison"] = comparison_record_value
        benchmark_report_payload["trace_comparison_files"] = trace_comparison_files
    benchmark_report_payload["duration_s"] = round(time.perf_counter() - phase_start_timestamp, 6)
    json_path_record = output_directory_record / f"{scenario_record_value.id}.{execution_context_record.mode}.json"
    markdown_path_record = output_directory_record / f"{scenario_record_value.id}.{execution_context_record.mode}.md"
    write_json(json_path_record, benchmark_report_payload)
    markdown_path_record.write_text(summary_markdown(benchmark_report_payload), encoding="utf8")
    return {
        "scenario": scenario_record_value.id,
        "mode": execution_context_record.mode,
        "scale": scale_record_value,
        "status": "failed" if raised_error_value else "passed",
        "error": raised_error_value,
        "report": json_path_record.name,
        "summary": markdown_path_record.name,
        "trace_files": benchmark_report_payload.get("trace_files", []),
        "trace_comparison_files": trace_comparison_files,
    }


def run_benchmark_command(parsed_argument_values: argparse.Namespace) -> int:
    """Run selected cases and record failures in the run manifest.

    Args:
        parsed_argument_values: Value supplied as parsed argument values.
    """
    command_run_scenarios = _select_scenarios(parsed_argument_values)
    command_run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:6]
    command_run_output_directory = prepare_fresh_output_path(parsed_argument_values.output_dir or REPORT_ROOT / command_run_id)
    diagnostic_code_value = git_identity()
    command_run_environment = system_environment(
        "SQLAlchemy",
        "astropy",
        "numpy",
        "fitsio",
        "Pillow",
        "psutil",
        "aiohttp",
        "fastmcp",
        destination_target_path=command_run_output_directory,
    )
    subprocess_command_arguments = format_sanitized_command([sys.executable, *sys.argv])
    command_run_manifest: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "run_id": command_run_id,
        "started_at_utc": datetime.now(UTC).isoformat(),
        "command": subprocess_command_arguments,
        "code": diagnostic_code_value,
        "environment": command_run_environment,
        "scenarios": [],
    }
    command_run_failures: list[str] = []
    command_run_started_run = time.perf_counter()
    for command_run_scenario in command_run_scenarios:
        command_run_scale = parsed_argument_values.scale or command_run_scenario.default_scale
        raised_error_value = None
        if command_run_scale not in command_run_scenario.scales:
            raised_error_value = f"unknown scale {command_run_scale}; available={sorted(command_run_scenario.scales)}"
        elif parsed_argument_values.mode not in command_run_scenario.modes:
            raised_error_value = f"mode {parsed_argument_values.mode} unsupported; available={list(command_run_scenario.modes)}"
        if raised_error_value:
            command_run_failures.append(command_run_scenario.id)
            command_run_manifest["scenarios"].append({"scenario": command_run_scenario.id, "status": "failed", "error": raised_error_value})
            continue
        command_run_warmup = parsed_argument_values.warmup
        if command_run_warmup is None:
            command_run_warmup = 0 if parsed_argument_values.mode == "trace" else 1
        command_run_rounds = parsed_argument_values.runs
        if command_run_rounds is None:
            command_run_rounds = 1 if parsed_argument_values.mode == "trace" or command_run_scale == "smoke" else 5
        if command_run_rounds < 1 or command_run_warmup < 0:
            raise SystemExit("Benchmark rounds must be positive and warmup cannot be negative")
        execution_context_record = ScenarioContext(
            scenario=command_run_scenario,
            run_id=command_run_id,
            mode=parsed_argument_values.mode,
            scale=command_run_scale,
            runs=command_run_rounds,
            warmup=command_run_warmup,
            seed=parsed_argument_values.seed,
            output_dir=command_run_output_directory,
            command=subprocess_command_arguments,
            code=diagnostic_code_value,
            environment=command_run_environment,
            max_events=parsed_argument_values.max_events,
            scale_parameters=dict(command_run_scenario.scales[command_run_scale]),
        )
        operation_result_record = measure_benchmark_scenario(execution_context_record)
        command_run_manifest["scenarios"].append(operation_result_record)
        if operation_result_record["error"]:
            command_run_failures.append(command_run_scenario.id)
        print(f"{command_run_scenario.id} mode={parsed_argument_values.mode} scale={command_run_scale} {operation_result_record['status']}", flush=True)
    command_run_manifest["duration_s"] = round(time.perf_counter() - command_run_started_run, 6)
    command_run_manifest["failed_scenarios"] = command_run_failures
    write_json(command_run_output_directory / "manifest.json", command_run_manifest)
    command_run_index_lines = [
        "# Benchmark run",
        "",
        f"- Run ID: `{command_run_id}`",
        f"- Command: `{' '.join(subprocess_command_arguments)}`",
        f"- Failed scenarios: {', '.join(command_run_failures) or 'none'}",
        "",
        "| Scenario | Scale | Mode | Status | Summary |",
        "| --- | --- | --- | --- | --- |",
    ]
    for recorded_entry_measurement in command_run_manifest["scenarios"]:
        if "report" in recorded_entry_measurement:
            command_run_index_lines.append(
                f"| `{recorded_entry_measurement['scenario']}` | {recorded_entry_measurement['scale']} | {recorded_entry_measurement['mode']} | {recorded_entry_measurement['status']} | [{recorded_entry_measurement['summary']}]({recorded_entry_measurement['summary']}) |"
            )
        else:
            command_run_index_lines.append(f"| `{recorded_entry_measurement['scenario']}` | - | - | failed | {recorded_entry_measurement.get('error', '')} |")
    (command_run_output_directory / "summary.md").write_text("\n".join(command_run_index_lines) + "\n", encoding="utf8")
    print(f"run: {command_run_output_directory}")
    return 1 if command_run_failures else 0


def run_comparison_command(parsed_argument_values: argparse.Namespace) -> int:
    """Compare two reports under the same measurement contract.

    Args:
        parsed_argument_values: Value supplied as parsed argument values.
    """
    command_compare_baseline = json.loads(parsed_argument_values.baseline.read_text(encoding="utf8"))
    command_compare_candidate = json.loads(parsed_argument_values.candidate.read_text(encoding="utf8"))
    command_compare_comparison = compare_reports(command_compare_baseline, command_compare_candidate)
    if parsed_argument_values.output:
        artifact_output_path = parsed_argument_values.output.expanduser().resolve()
        if artifact_output_path.exists():
            raise SystemExit(f"Choose a fresh comparison path: {artifact_output_path}")
        artifact_output_path.parent.mkdir(parents=True, exist_ok=True)
        write_json(artifact_output_path, command_compare_comparison)
        command_compare_markdown = artifact_output_path.with_suffix(".md")
        command_compare_markdown.write_text(comparison_markdown(command_compare_comparison), encoding="utf8")
        print(f"comparison: {artifact_output_path}")
    else:
        print(comparison_markdown(command_compare_comparison))
    if not command_compare_comparison["compatible"] and not parsed_argument_values.allow_incompatible:
        return 2
    return 0


def run_token_cost_command(parsed_argument_values: argparse.Namespace) -> int:
    """Measure MCP payload costs in an isolated application.

    Args:
        parsed_argument_values: Value supplied as parsed argument values.
    """
    from tests.performance.mcp.token_cost import measure_token_workflow

    if parsed_argument_values.runs < 1:
        raise SystemExit("--runs must be positive")
    benchmark_report_payload = measure_token_workflow(parsed_argument_values.runs, parsed_argument_values.encoding, parsed_argument_values.tokenizer_site)
    artifact_output_path = prepare_fresh_output_path(parsed_argument_values.output_dir or REPORT_ROOT / f"tokens-{uuid4().hex[:8]}")
    write_json(artifact_output_path / "tokens.json", benchmark_report_payload)
    print(artifact_output_path / "tokens.json")
    for benchmark_trial_record in benchmark_report_payload["trials"]:
        print(json.dumps(benchmark_trial_record["totals"]))
        print(json.dumps(benchmark_trial_record["assets_discovery"]))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build commands for module execution and offline comparison."""
    measurement_parser_record = argparse.ArgumentParser(description=__doc__)
    parser_subparsers_record = measurement_parser_record.add_subparsers(dest="command", required=True)

    parser_tokens_record = parser_subparsers_record.add_parser("tokens", help="Measure isolated MCP request and response tokens")
    parser_tokens_record.add_argument("--runs", type=int, default=3)
    parser_tokens_record.add_argument("--encoding", default="o200k_base")
    parser_tokens_record.add_argument("--tokenizer-site", type=Path, help="Optional compatible site-packages containing tiktoken")
    parser_tokens_record.add_argument("--output-dir", type=Path)
    parser_tokens_record.set_defaults(handler=run_token_cost_command)

    def filters(declared_filters_subparser: argparse.ArgumentParser) -> None:
        """Share module selection between listing and execution.

        Args:
            declared_filters_subparser: Value supplied as declared filters subparser.
        """
        declared_filters_subparser.add_argument("module", help="Test module, e.g. database.business")
        declared_filters_subparser.add_argument("--scenario", help="Exact scenario ID in this module")

    parser_list_parser = parser_subparsers_record.add_parser("list", help="List available scenarios")
    filters(parser_list_parser)
    parser_list_parser.add_argument("--json", action="store_true")
    parser_list_parser.set_defaults(handler=run_list_command)

    parser_run_parser = parser_subparsers_record.add_parser("run", help="Run one or more scenarios")
    filters(parser_run_parser)
    parser_run_parser.add_argument("--scale", help="Scale name from the scenario")
    parser_run_parser.add_argument("--mode", choices=("benchmark", "profile", "trace"), default="benchmark")
    parser_run_parser.add_argument("--runs", type=int, help="Formal rounds per measured group")
    parser_run_parser.add_argument("--warmup", type=int, help="Warmup rounds per measured group")
    parser_run_parser.add_argument("--seed", type=int, default=20261219)
    parser_run_parser.add_argument("--max-events", type=int, default=200_000)
    parser_run_parser.add_argument("--output-dir", type=Path, help="Fresh output directory for this run")
    parser_run_parser.set_defaults(handler=run_benchmark_command)

    parser_compare_parser = parser_subparsers_record.add_parser("compare", help="Compare two scenario reports")
    parser_compare_parser.add_argument("baseline", type=Path)
    parser_compare_parser.add_argument("candidate", type=Path)
    parser_compare_parser.add_argument("--output", type=Path)
    parser_compare_parser.add_argument("--allow-incompatible", action="store_true")
    parser_compare_parser.set_defaults(handler=run_comparison_command)

    return measurement_parser_record


def run_performance_cli() -> int:
    """Validate the event budget before dispatch."""
    parsed_argument_values = build_parser().parse_args()
    if getattr(parsed_argument_values, "max_events", 1) < 1:
        raise SystemExit("--max-events must be positive")
    return int(parsed_argument_values.handler(parsed_argument_values))


if __name__ == "__main__":
    raise SystemExit(run_performance_cli())
