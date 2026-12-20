"""Discover, run and compare AstroPhoto performance benchmarks."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from benchmark.support.catalog import load_scenarios
from benchmark.support.experiment import add_experiment_parser
from benchmark.support.reporting import (
    SCHEMA_VERSION,
    compare_reports,
    comparison_markdown,
    git_identity,
    redact_paths,
    scenario_code_identity,
    summary_markdown,
    system_environment,
    write_json,
)
from benchmark.support.scenario import Scenario, ScenarioContext
from benchmark.support.trace_compare import compare_trace_files, trace_comparison_markdown
from benchmark.coverage.inventory import build_inventory
from benchmark.coverage.matrix import build_matrix, load_reports, write_coverage

REPORT_ROOT = ROOT / ".artifact/benchmark/reports"


def _select_scenarios(args: argparse.Namespace) -> list[Scenario]:
    scenarios = load_scenarios()
    selected: list[Scenario] = []
    patterns = args.scenario or []
    for scenario in scenarios:
        matches = not patterns or any(scenario.id == pattern or fnmatch.fnmatchcase(scenario.id, pattern) for pattern in patterns)
        if args.layer and scenario.layer != args.layer:
            matches = False
        if args.tag and args.tag not in scenario.tags:
            matches = False
        if matches:
            selected.append(scenario)
    return selected


def _sanitized_command(argv: list[str]) -> list[str]:
    sanitized = []
    for value in argv:
        text = str(value)
        for path, label in ((ROOT, "<repo>"), (Path.cwd().resolve(), "<cwd>")):
            rendered = str(path)
            if rendered and rendered in text:
                text = text.replace(rendered, label)
        sanitized.append(text)
    return sanitized


def _fresh_output(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved.exists() and (not resolved.is_dir() or any(resolved.iterdir())):
        raise SystemExit(f"Choose a fresh benchmark output directory: {resolved}")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def command_list(args: argparse.Namespace) -> int:
    scenarios = _select_scenarios(args)
    if args.json:
        print(
            json.dumps(
                [
                    {
                        "id": scenario.id,
                        "layer": scenario.layer,
                        "business": scenario.business,
                        "title": scenario.title,
                        "description": scenario.description,
                        "scales": sorted(scenario.scales),
                        "default_scale": scenario.default_scale,
                        "modes": list(scenario.modes),
                        "entry": scenario.entry,
                    }
                    for scenario in scenarios
                ],
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    for scenario in scenarios:
        print(
            f"{scenario.id:32s} {scenario.layer:10s} {scenario.business:18s} "
            f"scales={','.join(scenario.scales)} modes={','.join(scenario.modes)}"
        )
        print(f"  {scenario.title}: {scenario.description}")
    return 0


def command_run(args: argparse.Namespace) -> int:
    scenarios = _select_scenarios(args)
    if not scenarios:
        raise SystemExit("No benchmark scenarios matched the requested filters")
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:6]
    output_dir = _fresh_output(args.output_dir or REPORT_ROOT / run_id)
    code = git_identity()
    environment = system_environment(
        "SQLAlchemy",
        "astropy",
        "numpy",
        "fitsio",
        "Pillow",
        "psutil",
        "aiohttp",
        "fastmcp",
        target=output_dir,
    )
    command = _sanitized_command([sys.executable, *sys.argv])
    manifest: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "started_at_utc": datetime.now(UTC).isoformat(),
        "command": command,
        "code": code,
        "environment": environment,
        "scenarios": [],
    }
    failures: list[str] = []
    started_run = time.perf_counter()
    for scenario in scenarios:
        scale = args.scale or scenario.default_scale
        if scale not in scenario.scales:
            failures.append(scenario.id)
            manifest["scenarios"].append(
                {
                    "scenario": scenario.id,
                    "status": "failed",
                    "error": f"unknown scale {scale}; available={sorted(scenario.scales)}",
                }
            )
            continue
        if args.mode not in scenario.modes:
            failures.append(scenario.id)
            manifest["scenarios"].append(
                {
                    "scenario": scenario.id,
                    "status": "failed",
                    "error": f"mode {args.mode} unsupported; available={list(scenario.modes)}",
                }
            )
            continue
        warmup = args.warmup
        if warmup is None:
            warmup = 0 if args.mode == "trace" else 1
        rounds = args.runs
        if rounds is None:
            rounds = 1 if args.mode == "trace" or scale == "smoke" else 5
        if rounds < 1 or warmup < 0:
            raise SystemExit("Benchmark rounds must be positive and warmup cannot be negative")
        context = ScenarioContext(
            scenario=scenario,
            run_id=run_id,
            mode=args.mode,
            scale=scale,
            runs=rounds,
            warmup=warmup,
            seed=args.seed,
            output_dir=output_dir,
            command=command,
            code=code,
            environment=environment,
            max_events=args.max_events,
            scale_parameters=dict(scenario.scales[scale]),
        )
        started = time.perf_counter()
        error: str | None = None
        try:
            scenario.runner(context)
        except BaseException as exc:
            error = f"{type(exc).__name__}: {exc}"
            failures.append(scenario.id)
        report = redact_paths(context.report(), ROOT, output_dir)
        trace_comparison_files: list[str] = []
        if args.mode == "trace" and len(context.trace_files) > 1:
            comparison = compare_trace_files(output_dir, scenario.id, context.trace_files)
            comparison_json = output_dir / f"{scenario.id}.trace-comparison.json"
            comparison_md = output_dir / f"{scenario.id}.trace-comparison.md"
            write_json(comparison_json, comparison)
            comparison_md.write_text(trace_comparison_markdown(comparison), encoding="utf8")
            trace_comparison_files = [comparison_json.name, comparison_md.name]
            report["trace_comparison"] = comparison
            report["trace_comparison_files"] = trace_comparison_files
        report["duration_s"] = round(time.perf_counter() - started, 6)
        json_path = output_dir / f"{scenario.id}.{args.mode}.json"
        markdown_path = output_dir / f"{scenario.id}.{args.mode}.md"
        write_json(json_path, report)
        markdown_path.write_text(summary_markdown(report), encoding="utf8")
        manifest["scenarios"].append(
            {
                "scenario": scenario.id,
                "mode": args.mode,
                "scale": scale,
                "status": "failed" if error else "passed",
                "error": error,
                "report": json_path.name,
                "summary": markdown_path.name,
                "trace_files": report.get("trace_files", []),
                "trace_comparison_files": trace_comparison_files,
            }
        )
        print(
            f"{scenario.id} mode={args.mode} scale={scale} {'FAILED' if error else 'passed'} {report['duration_s']:.3f}s",
            flush=True,
        )
    manifest["duration_s"] = round(time.perf_counter() - started_run, 6)
    manifest["failed_scenarios"] = failures
    write_json(output_dir / "manifest.json", manifest)
    index_lines = [
        "# Benchmark run",
        "",
        f"- Run ID: `{run_id}`",
        f"- Command: `{' '.join(command)}`",
        f"- Failed scenarios: {', '.join(failures) or 'none'}",
        "",
        "| Scenario | Scale | Mode | Status | Summary |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in manifest["scenarios"]:
        if "report" in item:
            index_lines.append(
                f"| `{item['scenario']}` | {item['scale']} | {item['mode']} | {item['status']} | [{item['summary']}]({item['summary']}) |"
            )
        else:
            index_lines.append(f"| `{item['scenario']}` | - | - | failed | {item.get('error', '')} |")
    (output_dir / "summary.md").write_text("\n".join(index_lines) + "\n", encoding="utf8")
    print(f"run: {output_dir}")
    return 1 if failures else 0


def command_compare(args: argparse.Namespace) -> int:
    baseline = json.loads(args.baseline.read_text(encoding="utf8"))
    candidate = json.loads(args.candidate.read_text(encoding="utf8"))
    comparison = compare_reports(baseline, candidate)
    if args.output:
        output = args.output.expanduser().resolve()
        if output.exists():
            raise SystemExit(f"Choose a fresh comparison path: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        write_json(output, comparison)
        markdown = output.with_suffix(".md")
        markdown.write_text(comparison_markdown(comparison), encoding="utf8")
        print(f"comparison: {output}")
    else:
        print(comparison_markdown(comparison))
    if not comparison["compatible"] and not args.allow_incompatible:
        return 2
    return 0


def command_self_test(args: argparse.Namespace) -> int:
    from benchmark.support.self_test import run
    from benchmark.coverage.matrix import coverage_self_test

    run()
    coverage_self_test()
    if args.output:
        path = args.output.expanduser().resolve()
        if path.exists():
            raise SystemExit(f"Choose a fresh self-test output path: {path}")
        write_json(path, {"status": "passed", "environment": system_environment(target=path.parent)})
        print(f"report: {path}")
    else:
        print("benchmark support self-test passed")
    return 0


def command_coverage(args: argparse.Namespace) -> int:
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:6]
    output_dir = _fresh_output(args.output_dir or ROOT / ".artifact/benchmark/coverage" / run_id)
    inventory = build_inventory()
    scenarios = load_scenarios()
    scenario_ids = {scenario.id for scenario in scenarios}
    code = git_identity()
    code["scoped"] = {layer: scenario_code_identity(layer) for layer in sorted({scenario.layer for scenario in scenarios})}
    reports = load_reports(args.reports_dir)
    matrix = build_matrix(inventory, scenario_ids, reports, code)
    write_coverage(output_dir, inventory, matrix)
    for item in matrix["summary"]:
        print(
            f"{item['group']:16s} denominator={item['denominator']:3d} "
            f"script={item['script_covered']:3d} smoke={item['smoke_passed']:3d} "
            f"standard={item['standard_passed']:3d} nodes={item['node_observable']}/{item['node_denominator']}",
            flush=True,
        )
    print(f"coverage: {output_dir}")
    if args.strict and not matrix["overall"]["complete"]:
        return 2
    return 0


def command_tokens(args: argparse.Namespace) -> int:
    from benchmark.mcp.token_cost import measure

    if args.runs < 1:
        raise SystemExit("--runs must be positive")
    report = measure(args.runs, args.encoding, args.tokenizer_site)
    output = _fresh_output(args.output_dir or REPORT_ROOT / f"tokens-{uuid4().hex[:8]}")
    write_json(output / "tokens.json", report)
    print(output / "tokens.json")
    for trial in report["trials"]:
        print(json.dumps(trial["totals"]))
        print(json.dumps(trial["assets_discovery"]))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    tokens = subparsers.add_parser("tokens", help="Measure isolated MCP request and response tokens")
    tokens.add_argument("--runs", type=int, default=3)
    tokens.add_argument("--encoding", default="o200k_base")
    tokens.add_argument("--tokenizer-site", type=Path, help="Optional compatible site-packages containing tiktoken")
    tokens.add_argument("--output-dir", type=Path)
    tokens.set_defaults(handler=command_tokens)

    def filters(subparser: argparse.ArgumentParser) -> None:
        subparser.add_argument("--scenario", action="append", help="Scenario id or glob; repeatable")
        subparser.add_argument("--layer", help="Filter by benchmark layer")
        subparser.add_argument("--tag", help="Filter by scenario tag")

    list_parser = subparsers.add_parser("list", help="List available scenarios")
    filters(list_parser)
    list_parser.add_argument("--json", action="store_true")
    list_parser.set_defaults(handler=command_list)

    run_parser = subparsers.add_parser("run", help="Run one or more scenarios")
    filters(run_parser)
    run_parser.add_argument("--scale", help="Scale name from the scenario")
    run_parser.add_argument("--mode", choices=("benchmark", "profile", "trace"), default="benchmark")
    run_parser.add_argument("--runs", type=int, help="Formal rounds per measured group")
    run_parser.add_argument("--warmup", type=int, help="Warmup rounds per measured group")
    run_parser.add_argument("--seed", type=int, default=20261219)
    run_parser.add_argument("--max-events", type=int, default=200_000)
    run_parser.add_argument("--output-dir", type=Path, help="Fresh output directory for this run")
    run_parser.set_defaults(handler=command_run)

    compare_parser = subparsers.add_parser("compare", help="Compare two scenario reports")
    compare_parser.add_argument("baseline", type=Path)
    compare_parser.add_argument("candidate", type=Path)
    compare_parser.add_argument("--output", type=Path)
    compare_parser.add_argument("--allow-incompatible", action="store_true")
    compare_parser.set_defaults(handler=command_compare)

    self_parser = subparsers.add_parser("self-test", help="Run measurement support self-tests")
    self_parser.add_argument("--output", type=Path)
    self_parser.set_defaults(handler=command_self_test)

    coverage_parser = subparsers.add_parser("coverage", help="Build independent coverage inventory and matrix")
    coverage_parser.add_argument(
        "--reports-dir",
        type=Path,
        default=REPORT_ROOT,
        help="Directory containing scenario reports",
    )
    coverage_parser.add_argument("--output-dir", type=Path, help="Fresh output directory")
    coverage_parser.add_argument("--strict", action="store_true", help="Exit nonzero when gaps remain")
    coverage_parser.set_defaults(handler=command_coverage)
    add_experiment_parser(subparsers)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if getattr(args, "max_events", 1) < 1:
        raise SystemExit("--max-events must be positive")
    return int(args.handler(args))


if __name__ == "__main__":
    raise SystemExit(main())
