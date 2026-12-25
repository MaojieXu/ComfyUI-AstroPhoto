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
    BENCHMARK_REPORT_SCHEMA_VERSION,
    capture_system_environment,
    collect_git_identity,
    compare_benchmark_reports,
    render_comparison_markdown,
    render_summary_markdown,
    sanitize_report_file_paths,
    write_json_report_file,
)
from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)
from tests.performance.support.trace_compare import (
    compare_trace_files,
    render_trace_comparison_markdown,
)

PERFORMANCE_REPORT_ROOT = PROJECT_ROOT_PATH / ".artifact/performance/reports"


def _select_performance_scenarios(
    parsed_argument_values: argparse.Namespace,
) -> list[BenchmarkScenarioDefinition]:
    """Load only the requested test module without a central registry.

    Args:
        parsed_argument_values: Parsed command-line module and scenario selectors.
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
            "workflow.media_lifecycle": "WORKFLOW_MEDIA_LIFECYCLE_SCENARIOS",
            "workflow.media_repair": "WORKFLOW_MEDIA_REPAIR_SCENARIOS",
            "workflow.preview_service": "WORKFLOW_PREVIEW_SERVICE_SCENARIOS",
            "workflow.service_actions": "WORKFLOW_SERVICE_ACTIONS_SCENARIOS",
        }.get(parsed_argument_values.module, "")
    )
    exported_benchmark_scenarios = getattr(imported_module_name, scenario_export_name, ())
    selected_benchmark_scenarios = [
        selected_benchmark_scenario
        for selected_benchmark_scenario in exported_benchmark_scenarios
        if not parsed_argument_values.scenario
        or selected_benchmark_scenario.benchmark_scenario_identifier
        == parsed_argument_values.scenario
    ]
    if not selected_benchmark_scenarios or len(
        {
            selected_benchmark_scenario.benchmark_scenario_identifier
            for selected_benchmark_scenario in selected_benchmark_scenarios
        }
    ) != len(
        selected_benchmark_scenarios
    ):
        raise SystemExit("Missing or duplicate scenario in the selected module")
    return selected_benchmark_scenarios


def format_sanitized_command(sanitized_command_argv_values: list[str]) -> list[str]:
    """Redact local paths before persisting the invocation.

    Args:
        sanitized_command_argv_values: Command arguments before local path redaction.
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
        artifact_file_path: Requested report directory path that must not overwrite prior evidence.
    """
    fresh_output_directory_path = artifact_file_path.expanduser().resolve()
    if fresh_output_directory_path.exists() and (
        not fresh_output_directory_path.is_dir() or any(fresh_output_directory_path.iterdir())
    ):
        raise SystemExit(f"Choose a fresh benchmark output directory: {fresh_output_directory_path}")
    fresh_output_directory_path.mkdir(parents=True, exist_ok=True)
    return fresh_output_directory_path


def run_list_command(parsed_argument_values: argparse.Namespace) -> int:
    """Show module-local workloads, modes and source locations.

    Args:
        parsed_argument_values: Parsed list command options for module selection and JSON output.
    """
    command_list_scenarios = _select_performance_scenarios(parsed_argument_values)
    if parsed_argument_values.json:
        print(
            json.dumps(
                [
                    {
                        "id": command_list_scenario.benchmark_scenario_identifier,
                        "layer": command_list_scenario.scenario_layer_name,
                        "business": command_list_scenario.business_domain_name,
                        "title": command_list_scenario.scenario_display_title,
                        "description": command_list_scenario.scenario_description_text,
                        "scales": sorted(command_list_scenario.scale_definitions_by_name),
                        "default_scale": command_list_scenario.default_scale_name,
                        "modes": list(command_list_scenario.supported_execution_modes),
                        "entry": command_list_scenario.scenario_entry_file_path,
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
            f"{command_list_scenario.benchmark_scenario_identifier:32s} {command_list_scenario.scenario_layer_name:10s} {command_list_scenario.business_domain_name:18s} "
            f"scales={','.join(command_list_scenario.scale_definitions_by_name)} modes={','.join(command_list_scenario.supported_execution_modes)}"
        )
        print(
            f"  {command_list_scenario.scenario_display_title}: {command_list_scenario.scenario_description_text}"
        )
    return 0


def measure_benchmark_scenario(
    execution_context_record: BenchmarkScenarioContext,
) -> dict:
    """Run one case and persist its validated report and optional trace comparison.

    Args:
        execution_context_record: Run configuration containing the scenario, scale, and output directory.
    """
    selected_benchmark_scenario, selected_scale_name, benchmark_output_directory = (
        execution_context_record.benchmark_scenario_definition,
        execution_context_record.selected_scale_name,
        execution_context_record.benchmark_output_directory,
    )
    phase_start_timestamp = time.perf_counter()
    raised_error_value: str | None = None
    try:
        selected_benchmark_scenario.scenario_runner_callback(execution_context_record)
    except BaseException as handled_exception_value:
        raised_error_value = f"{type(handled_exception_value).__name__}: {handled_exception_value}"
    benchmark_report_payload = sanitize_report_file_paths(
        execution_context_record.build_scenario_report(),
        PROJECT_ROOT_PATH,
        benchmark_output_directory,
    )
    if not raised_error_value and not benchmark_report_payload["validation"]["passed"]:
        raised_error_value = "No validated samples or a sample failed"
    trace_comparison_files: list[str] = []
    if (
        execution_context_record.execution_mode_name == "trace"
        and len(execution_context_record.trace_artifact_filenames) > 1
    ):
        trace_comparison_report = compare_trace_files(
            benchmark_output_directory,
            selected_benchmark_scenario.benchmark_scenario_identifier,
            execution_context_record.trace_artifact_filenames,
        )
        comparison_json_path = benchmark_output_directory / f"{selected_benchmark_scenario.benchmark_scenario_identifier}.trace-comparison.json"
        comparison_markdown_path = benchmark_output_directory / f"{selected_benchmark_scenario.benchmark_scenario_identifier}.trace-comparison.md"
        write_json_report_file(comparison_json_path, trace_comparison_report)
        comparison_markdown_path.write_text(
            render_trace_comparison_markdown(trace_comparison_report),
            encoding="utf8",
        )
        trace_comparison_files = [comparison_json_path.name, comparison_markdown_path.name]
        benchmark_report_payload["trace_comparison"] = trace_comparison_report
        benchmark_report_payload["trace_comparison_files"] = trace_comparison_files
    benchmark_report_payload["duration_s"] = round(time.perf_counter() - phase_start_timestamp, 6)
    json_path_record = benchmark_output_directory / f"{selected_benchmark_scenario.benchmark_scenario_identifier}.{execution_context_record.execution_mode_name}.json"
    markdown_path_record = benchmark_output_directory / f"{selected_benchmark_scenario.benchmark_scenario_identifier}.{execution_context_record.execution_mode_name}.md"
    write_json_report_file(json_path_record, benchmark_report_payload)
    markdown_path_record.write_text(
        render_summary_markdown(benchmark_report_payload), encoding="utf8"
    )
    return {
        "scenario": selected_benchmark_scenario.benchmark_scenario_identifier,
        "mode": execution_context_record.execution_mode_name,
        "scale": selected_scale_name,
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
        parsed_argument_values: Parsed run command options for scenario selection, scale, mode, and output.
    """
    command_run_scenarios = _select_performance_scenarios(parsed_argument_values)
    command_run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:6]
    command_run_output_directory = prepare_fresh_output_path(
        parsed_argument_values.output_dir or PERFORMANCE_REPORT_ROOT / command_run_id
    )
    diagnostic_code_value = collect_git_identity()
    command_run_environment = capture_system_environment(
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
        "schema_version": BENCHMARK_REPORT_SCHEMA_VERSION,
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
        command_run_scale = (
            parsed_argument_values.scale or command_run_scenario.default_scale_name
        )
        raised_error_value = None
        if command_run_scale not in command_run_scenario.scale_definitions_by_name:
            raised_error_value = f"unknown scale {command_run_scale}; available={sorted(command_run_scenario.scale_definitions_by_name)}"
        elif (
            parsed_argument_values.mode
            not in command_run_scenario.supported_execution_modes
        ):
            raised_error_value = f"mode {parsed_argument_values.mode} unsupported; available={list(command_run_scenario.supported_execution_modes)}"
        if raised_error_value:
            command_run_failures.append(
                command_run_scenario.benchmark_scenario_identifier
            )
            command_run_manifest["scenarios"].append(
                {
                    "scenario": command_run_scenario.benchmark_scenario_identifier,
                    "status": "failed",
                    "error": raised_error_value,
                }
            )
            continue
        command_run_warmup = parsed_argument_values.warmup
        if command_run_warmup is None:
            command_run_warmup = 0 if parsed_argument_values.mode == "trace" else 1
        command_run_rounds = parsed_argument_values.runs
        if command_run_rounds is None:
            command_run_rounds = 1 if parsed_argument_values.mode == "trace" or command_run_scale == "smoke" else 5
        if command_run_rounds < 1 or command_run_warmup < 0:
            raise SystemExit("Benchmark rounds must be positive and warmup cannot be negative")
        execution_context_record = BenchmarkScenarioContext(
            benchmark_scenario_definition=command_run_scenario,
            benchmark_run_identifier=command_run_id,
            execution_mode_name=parsed_argument_values.mode,
            selected_scale_name=command_run_scale,
            formal_trial_count=command_run_rounds,
            warmup_trial_count=command_run_warmup,
            random_generation_seed=parsed_argument_values.seed,
            benchmark_output_directory=command_run_output_directory,
            command_argument_values=subprocess_command_arguments,
            code_identity_mapping=diagnostic_code_value,
            environment_metadata_mapping=command_run_environment,
            maximum_trace_event_count=parsed_argument_values.max_events,
            scale_parameter_mapping=dict(
                command_run_scenario.scale_definitions_by_name[command_run_scale]
            ),
        )
        operation_result_record = measure_benchmark_scenario(execution_context_record)
        command_run_manifest["scenarios"].append(operation_result_record)
        if operation_result_record["error"]:
            command_run_failures.append(
                command_run_scenario.benchmark_scenario_identifier
            )
        print(f"{command_run_scenario.benchmark_scenario_identifier} mode={parsed_argument_values.mode} scale={command_run_scale} {operation_result_record['status']}", flush=True)
    command_run_manifest["duration_s"] = round(time.perf_counter() - command_run_started_run, 6)
    command_run_manifest["failed_scenarios"] = command_run_failures
    write_json_report_file(
        command_run_output_directory / "manifest.json", command_run_manifest
    )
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
        parsed_argument_values: Parsed compare command options for baseline, candidate, and output paths.
    """
    command_compare_baseline = json.loads(parsed_argument_values.baseline.read_text(encoding="utf8"))
    command_compare_candidate = json.loads(parsed_argument_values.candidate.read_text(encoding="utf8"))
    command_compare_comparison = compare_benchmark_reports(
        command_compare_baseline, command_compare_candidate
    )
    if parsed_argument_values.output:
        artifact_output_path = parsed_argument_values.output.expanduser().resolve()
        if artifact_output_path.exists():
            raise SystemExit(f"Choose a fresh comparison path: {artifact_output_path}")
        artifact_output_path.parent.mkdir(parents=True, exist_ok=True)
        write_json_report_file(artifact_output_path, command_compare_comparison)
        command_compare_markdown = artifact_output_path.with_suffix(".md")
        command_compare_markdown.write_text(
            render_comparison_markdown(command_compare_comparison), encoding="utf8"
        )
        print(f"comparison: {artifact_output_path}")
    else:
        print(render_comparison_markdown(command_compare_comparison))
    if not command_compare_comparison["compatible"] and not parsed_argument_values.allow_incompatible:
        return 2
    return 0


def run_token_cost_command(parsed_argument_values: argparse.Namespace) -> int:
    """Measure MCP payload costs in an isolated application.

    Args:
        parsed_argument_values: Parsed token benchmark options for runs, encoding, tokenizer, and output.
    """
    from tests.performance.mcp.token_cost import measure_token_workflow

    if parsed_argument_values.runs < 1:
        raise SystemExit("--runs must be positive")
    benchmark_report_payload = measure_token_workflow(parsed_argument_values.runs, parsed_argument_values.encoding, parsed_argument_values.tokenizer_site)
    artifact_output_path = prepare_fresh_output_path(
        parsed_argument_values.output_dir or PERFORMANCE_REPORT_ROOT / f"tokens-{uuid4().hex[:8]}"
    )
    write_json_report_file(artifact_output_path / "tokens.json", benchmark_report_payload)
    print(artifact_output_path / "tokens.json")
    for benchmark_trial_record in benchmark_report_payload["trials"]:
        print(json.dumps(benchmark_trial_record["totals"]))
        print(json.dumps(benchmark_trial_record["assets_discovery"]))
    return 0


def build_performance_argument_parser() -> argparse.ArgumentParser:
    """Build commands for module execution and offline comparison."""
    measurement_parser_record = argparse.ArgumentParser(description=__doc__)
    parser_subparsers_record = measurement_parser_record.add_subparsers(dest="command", required=True)

    parser_tokens_record = parser_subparsers_record.add_parser("tokens", help="Measure isolated MCP request and response tokens")
    parser_tokens_record.add_argument("--runs", type=int, default=3)
    parser_tokens_record.add_argument("--encoding", default="o200k_base")
    parser_tokens_record.add_argument("--tokenizer-site", type=Path, help="Optional compatible site-packages containing tiktoken")
    parser_tokens_record.add_argument("--output-dir", type=Path)
    parser_tokens_record.set_defaults(handler=run_token_cost_command)

    def add_module_filter_arguments(declared_filters_subparser: argparse.ArgumentParser) -> None:
        """Share module selection between listing and execution.

        Args:
            declared_filters_subparser: Subparser receiving module and scenario filter arguments.
        """
        declared_filters_subparser.add_argument("module", help="Test module, e.g. database.business")
        declared_filters_subparser.add_argument("--scenario", help="Exact scenario ID in this module")

    parser_list_parser = parser_subparsers_record.add_parser("list", help="List available scenarios")
    add_module_filter_arguments(parser_list_parser)
    parser_list_parser.add_argument("--json", action="store_true")
    parser_list_parser.set_defaults(handler=run_list_command)

    parser_run_parser = parser_subparsers_record.add_parser("run", help="Run one or more scenarios")
    add_module_filter_arguments(parser_run_parser)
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
    parsed_argument_values = build_performance_argument_parser().parse_args()
    if getattr(parsed_argument_values, "max_events", 1) < 1:
        raise SystemExit("--max-events must be positive")
    return int(parsed_argument_values.handler(parsed_argument_values))


if __name__ == "__main__":
    raise SystemExit(run_performance_cli())
