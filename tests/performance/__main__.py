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
    module_name_parts = parsed_argument_values.module.split(".")
    if len(module_name_parts) != 2 or not all(module_name_part.isidentifier() for module_name_part in module_name_parts):
        raise SystemExit("Expected a module such as storage.fits_import")
    scenario_module_path = Path(__file__).parent.joinpath(*module_name_parts).with_suffix(".py")
    if not scenario_module_path.is_file() or module_name_parts[0] == "support" or module_name_parts[1].startswith("test_"):
        raise SystemExit(f"Unknown performance module: {parsed_argument_values.module}")
    benchmark_scenario_module = import_module(f"tests.performance.{parsed_argument_values.module}")
    scenario_export_name = (
        f"{module_name_parts[0].upper()}_BENCHMARK_SCENARIOS"
        if module_name_parts[0] in {"database", "storage"}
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
    exported_benchmark_scenarios = getattr(benchmark_scenario_module, scenario_export_name, ())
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


def format_sanitized_command(original_command_arguments: list[str]) -> list[str]:
    """Redact local paths before persisting the invocation.

    Args:
        original_command_arguments: Command arguments before local path redaction.
    """
    sanitized_command_arguments = []
    for original_command_argument in original_command_arguments:
        command_argument_text = str(original_command_argument)
        for local_directory_path, directory_placeholder_text in ((PROJECT_ROOT_PATH, "<repo>"), (Path.cwd().resolve(), "<cwd>")):
            local_directory_text = str(local_directory_path)
            if local_directory_text and local_directory_text in command_argument_text:
                command_argument_text = command_argument_text.replace(local_directory_text, directory_placeholder_text)
        sanitized_command_arguments.append(command_argument_text)
    return sanitized_command_arguments


def prepare_fresh_output_path(requested_output_directory: Path) -> Path:
    """Reserve a report directory without overwriting prior evidence.

    Args:
        requested_output_directory: Report directory that must not overwrite prior evidence.
    """
    fresh_output_directory_path = requested_output_directory.expanduser().resolve()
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
    scenario_start_seconds = time.perf_counter()
    scenario_failure_message: str | None = None
    try:
        selected_benchmark_scenario.scenario_runner_callback(execution_context_record)
    except BaseException as scenario_execution_error:
        scenario_failure_message = f"{type(scenario_execution_error).__name__}: {scenario_execution_error}"
    benchmark_report_payload = sanitize_report_file_paths(
        execution_context_record.build_scenario_report(),
        PROJECT_ROOT_PATH,
        benchmark_output_directory,
    )
    if not scenario_failure_message and not benchmark_report_payload["validation"]["passed"]:
        scenario_failure_message = "No validated samples or a sample failed"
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
    benchmark_report_payload["duration_s"] = round(time.perf_counter() - scenario_start_seconds, 6)
    report_json_path = benchmark_output_directory / f"{selected_benchmark_scenario.benchmark_scenario_identifier}.{execution_context_record.execution_mode_name}.json"
    summary_markdown_path = benchmark_output_directory / f"{selected_benchmark_scenario.benchmark_scenario_identifier}.{execution_context_record.execution_mode_name}.md"
    write_json_report_file(report_json_path, benchmark_report_payload)
    summary_markdown_path.write_text(
        render_summary_markdown(benchmark_report_payload), encoding="utf8"
    )
    return {
        "scenario": selected_benchmark_scenario.benchmark_scenario_identifier,
        "mode": execution_context_record.execution_mode_name,
        "scale": selected_scale_name,
        "status": "failed" if scenario_failure_message else "passed",
        "error": scenario_failure_message,
        "report": report_json_path.name,
        "summary": summary_markdown_path.name,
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
    git_identity_mapping = collect_git_identity()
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
    sanitized_command_arguments = format_sanitized_command([sys.executable, *sys.argv])
    command_run_manifest: dict[str, object] = {
        "schema_version": BENCHMARK_REPORT_SCHEMA_VERSION,
        "run_id": command_run_id,
        "started_at_utc": datetime.now(UTC).isoformat(),
        "command": sanitized_command_arguments,
        "code": git_identity_mapping,
        "environment": command_run_environment,
        "scenarios": [],
    }
    failed_scenario_identifiers: list[str] = []
    benchmark_start_seconds = time.perf_counter()
    for command_run_scenario in command_run_scenarios:
        selected_scale_name = (
            parsed_argument_values.scale or command_run_scenario.default_scale_name
        )
        scenario_selection_error = None
        if selected_scale_name not in command_run_scenario.scale_definitions_by_name:
            scenario_selection_error = f"unknown scale {selected_scale_name}; available={sorted(command_run_scenario.scale_definitions_by_name)}"
        elif (
            parsed_argument_values.mode
            not in command_run_scenario.supported_execution_modes
        ):
            scenario_selection_error = f"mode {parsed_argument_values.mode} unsupported; available={list(command_run_scenario.supported_execution_modes)}"
        if scenario_selection_error:
            failed_scenario_identifiers.append(
                command_run_scenario.benchmark_scenario_identifier
            )
            command_run_manifest["scenarios"].append(
                {
                    "scenario": command_run_scenario.benchmark_scenario_identifier,
                    "status": "failed",
                    "error": scenario_selection_error,
                }
            )
            continue
        warmup_trial_count = parsed_argument_values.warmup
        if warmup_trial_count is None:
            warmup_trial_count = 0 if parsed_argument_values.mode == "trace" else 1
        formal_trial_count = parsed_argument_values.runs
        if formal_trial_count is None:
            formal_trial_count = 1 if parsed_argument_values.mode == "trace" or selected_scale_name == "smoke" else 5
        if formal_trial_count < 1 or warmup_trial_count < 0:
            raise SystemExit("Benchmark rounds must be positive and warmup cannot be negative")
        execution_context_record = BenchmarkScenarioContext(
            benchmark_scenario_definition=command_run_scenario,
            benchmark_run_identifier=command_run_id,
            execution_mode_name=parsed_argument_values.mode,
            selected_scale_name=selected_scale_name,
            formal_trial_count=formal_trial_count,
            warmup_trial_count=warmup_trial_count,
            random_generation_seed=parsed_argument_values.seed,
            benchmark_output_directory=command_run_output_directory,
            command_argument_values=sanitized_command_arguments,
            code_identity_mapping=git_identity_mapping,
            environment_metadata_mapping=command_run_environment,
            maximum_trace_event_count=parsed_argument_values.max_events,
            scale_parameter_mapping=dict(
                command_run_scenario.scale_definitions_by_name[selected_scale_name]
            ),
        )
        scenario_run_result = measure_benchmark_scenario(execution_context_record)
        command_run_manifest["scenarios"].append(scenario_run_result)
        if scenario_run_result["error"]:
            failed_scenario_identifiers.append(
                command_run_scenario.benchmark_scenario_identifier
            )
        print(f"{command_run_scenario.benchmark_scenario_identifier} mode={parsed_argument_values.mode} scale={selected_scale_name} {scenario_run_result['status']}", flush=True)
    command_run_manifest["duration_s"] = round(time.perf_counter() - benchmark_start_seconds, 6)
    command_run_manifest["failed_scenarios"] = failed_scenario_identifiers
    write_json_report_file(
        command_run_output_directory / "manifest.json", command_run_manifest
    )
    command_run_index_lines = [
        "# Benchmark run",
        "",
        f"- Run ID: `{command_run_id}`",
        f"- Command: `{' '.join(sanitized_command_arguments)}`",
        f"- Failed scenarios: {', '.join(failed_scenario_identifiers) or 'none'}",
        "",
        "| Scenario | Scale | Mode | Status | Summary |",
        "| --- | --- | --- | --- | --- |",
    ]
    for scenario_manifest_entry in command_run_manifest["scenarios"]:
        if "report" in scenario_manifest_entry:
            command_run_index_lines.append(
                f"| `{scenario_manifest_entry['scenario']}` | {scenario_manifest_entry['scale']} | {scenario_manifest_entry['mode']} | {scenario_manifest_entry['status']} | [{scenario_manifest_entry['summary']}]({scenario_manifest_entry['summary']}) |"
            )
        else:
            command_run_index_lines.append(f"| `{scenario_manifest_entry['scenario']}` | - | - | failed | {scenario_manifest_entry.get('error', '')} |")
    (command_run_output_directory / "summary.md").write_text("\n".join(command_run_index_lines) + "\n", encoding="utf8")
    print(f"run: {command_run_output_directory}")
    return 1 if failed_scenario_identifiers else 0


def run_comparison_command(parsed_argument_values: argparse.Namespace) -> int:
    """Compare two reports under the same measurement contract.

    Args:
        parsed_argument_values: Parsed compare command options for baseline, candidate, and output paths.
    """
    baseline_benchmark_report = json.loads(parsed_argument_values.baseline.read_text(encoding="utf8"))
    candidate_benchmark_report = json.loads(parsed_argument_values.candidate.read_text(encoding="utf8"))
    benchmark_comparison_report = compare_benchmark_reports(
        baseline_benchmark_report, candidate_benchmark_report
    )
    if parsed_argument_values.output:
        artifact_output_path = parsed_argument_values.output.expanduser().resolve()
        if artifact_output_path.exists():
            raise SystemExit(f"Choose a fresh comparison path: {artifact_output_path}")
        artifact_output_path.parent.mkdir(parents=True, exist_ok=True)
        write_json_report_file(artifact_output_path, benchmark_comparison_report)
        comparison_markdown_path = artifact_output_path.with_suffix(".md")
        comparison_markdown_path.write_text(
            render_comparison_markdown(benchmark_comparison_report), encoding="utf8"
        )
        print(f"comparison: {artifact_output_path}")
    else:
        print(render_comparison_markdown(benchmark_comparison_report))
    if not benchmark_comparison_report["compatible"] and not parsed_argument_values.allow_incompatible:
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
    token_report_directory = prepare_fresh_output_path(
        parsed_argument_values.output_dir or PERFORMANCE_REPORT_ROOT / f"tokens-{uuid4().hex[:8]}"
    )
    write_json_report_file(token_report_directory / "tokens.json", benchmark_report_payload)
    print(token_report_directory / "tokens.json")
    for benchmark_trial_record in benchmark_report_payload["trials"]:
        print(json.dumps(benchmark_trial_record["totals"]))
        print(json.dumps(benchmark_trial_record["assets_discovery"]))
    return 0


def build_performance_argument_parser() -> argparse.ArgumentParser:
    """Build commands for module execution and offline comparison."""
    performance_argument_parser = argparse.ArgumentParser(description=__doc__)
    performance_command_parsers = performance_argument_parser.add_subparsers(dest="command", required=True)

    token_cost_parser = performance_command_parsers.add_parser("tokens", help="Measure isolated MCP request and response tokens")
    token_cost_parser.add_argument("--runs", type=int, default=3)
    token_cost_parser.add_argument("--encoding", default="o200k_base")
    token_cost_parser.add_argument("--tokenizer-site", type=Path, help="Optional compatible site-packages containing tiktoken")
    token_cost_parser.add_argument("--output-dir", type=Path)
    token_cost_parser.set_defaults(handler=run_token_cost_command)

    def add_module_filter_arguments(scenario_command_parser: argparse.ArgumentParser) -> None:
        """Share module selection between listing and execution.

        Args:
            scenario_command_parser: Subparser receiving module and scenario filter arguments.
        """
        scenario_command_parser.add_argument("module", help="Test module, e.g. database.business")
        scenario_command_parser.add_argument("--scenario", help="Exact scenario ID in this module")

    list_command_parser = performance_command_parsers.add_parser("list", help="List available scenarios")
    add_module_filter_arguments(list_command_parser)
    list_command_parser.add_argument("--json", action="store_true")
    list_command_parser.set_defaults(handler=run_list_command)

    run_command_parser = performance_command_parsers.add_parser("run", help="Run one or more scenarios")
    add_module_filter_arguments(run_command_parser)
    run_command_parser.add_argument("--scale", help="Scale name from the scenario")
    run_command_parser.add_argument("--mode", choices=("benchmark", "profile", "trace"), default="benchmark")
    run_command_parser.add_argument("--runs", type=int, help="Formal rounds per measured group")
    run_command_parser.add_argument("--warmup", type=int, help="Warmup rounds per measured group")
    run_command_parser.add_argument("--seed", type=int, default=20261219)
    run_command_parser.add_argument("--max-events", type=int, default=200_000)
    run_command_parser.add_argument("--output-dir", type=Path, help="Fresh output directory for this run")
    run_command_parser.set_defaults(handler=run_benchmark_command)

    compare_command_parser = performance_command_parsers.add_parser("compare", help="Compare two scenario reports")
    compare_command_parser.add_argument("baseline", type=Path)
    compare_command_parser.add_argument("candidate", type=Path)
    compare_command_parser.add_argument("--output", type=Path)
    compare_command_parser.add_argument("--allow-incompatible", action="store_true")
    compare_command_parser.set_defaults(handler=run_comparison_command)

    return performance_argument_parser


def run_performance_cli() -> int:
    """Validate the event budget before dispatch."""
    parsed_argument_values = build_performance_argument_parser().parse_args()
    if getattr(parsed_argument_values, "max_events", 1) < 1:
        raise SystemExit("--max-events must be positive")
    return int(parsed_argument_values.handler(parsed_argument_values))


if __name__ == "__main__":
    raise SystemExit(run_performance_cli())
