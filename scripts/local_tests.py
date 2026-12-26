"""Plan and run local regression tiers from the ComfyUI Python environment."""

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import ci_tests
from scripts.pytest_collection import WORKLOAD_MARKERS

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_ROOTS = ("tests/unit", "tests/packaging", "tests/integration", "tests/contract")
# Scope names are chosen by the developer. Additional consumers can be named explicitly.
SCOPES = {
    "assets": (
        "unit/domain/test_assets.py",
        "unit/schemas/test_assets.py",
        "unit/services/assets",
        "integration/services/assets",
        "integration/database/test_assets.py",
        "integration/database/repositories/assets",
        "contract/http/test_assets.py",
        "contract/http/test_asset_preview.py",
        "contract/http/test_organization.py",
        "contract/mcp/test_assets.py",
        "contract/mcp/test_organization.py",
        "contract/mcp/test_reference_recovery.py",
    ),
    "equipment": (
        "unit/domain/test_equipment.py",
        "unit/schemas/test_equipment.py",
        "unit/schemas/test_equipment_common.py",
        "unit/schemas/test_equipment_setup.py",
        "unit/services/equipment",
        "integration/services/equipment",
        "integration/database/test_equipment.py",
        "integration/database/repositories/equipment",
        "integration/host/test_equipment_services.py",
        "integration/runtime/test_equipment.py",
        "contract/http/test_equipment.py",
        "contract/http/test_equipment_setups.py",
        "contract/mcp/test_equipment.py",
        "contract/mcp/test_equipment_schemas.py",
        "contract/mcp/test_setup_selectors.py",
    ),
    "media": (
        "unit/services/media",
        "unit/storage/test_media_keys.py",
        "unit/api/test_media_queries.py",
        "unit/mcp/test_media_inputs.py",
        "integration/services/media",
        "integration/storage/media",
        "integration/database/test_media_operations.py",
        "integration/host/test_resource_imports.py",
        "contract/http/test_asset_uploads.py",
        "contract/http/test_assets.py",
        "contract/http/test_media_management.py",
        "contract/http/test_ser_import.py",
        "contract/mcp/test_media.py",
    ),
    "environment": (
        "unit/services/environment",
        "integration/services/environment",
        "integration/core/config",
        "contract/http/test_environment.py",
    ),
    "core": ("unit/core", "integration/core"),
    "database": ("unit/database", "integration/database"),
    "storage": ("unit/storage", "integration/storage"),
    "zarr": ("integration/storage/test_image_arrays.py",),
    "nodes": (
        "unit/nodes",
        "unit/services/nodes",
        "unit/host/test_node_localization.py",
        "integration/services/nodes",
        "integration/storage/nodes",
        "integration/host/test_node_registry.py",
        "integration/host/test_node_results.py",
        "integration/host/test_node_views.py",
        "contract/http/test_canvas_cache.py",
        "contract/http/test_node_render.py",
    ),
    "host": ("unit/host", "integration/host"),
    "runtime": ("integration/runtime", "contract/http/test_status.py"),
    "http": ("unit/api", "integration/api", "contract/http"),
    "mcp": ("unit/mcp", "integration/mcp", "contract/mcp"),
    "protocols": ("integration/protocols",),
}


@dataclass(frozen=True)
class Task:
    """A named command or pytest selection with an independent output directory."""

    name: str
    args: tuple[str, ...]
    tool: str = "pytest"


def merge_targets(targets: list[str]) -> tuple[str, ...]:
    """Keep explicit parents once, preserving distinct pytest nodes and parameter IDs."""
    unique = dict.fromkeys(targets)
    selected = []
    for target in unique:
        filename = target.partition("::")[0]
        if any(parent.as_posix() in unique for parent in Path(filename).parents):
            continue
        node, bracket, _ = target.partition("[")
        if bracket and node in unique:
            continue
        parts = node.split("::")
        if not any("::".join(parts[:end]) in unique for end in range(1, len(parts))):
            selected.append(target)
    return tuple(selected)


def resolve_test_path(base: Path, path: Path) -> Path:
    """Keep explicit selections within the checkout and out of independent workloads."""
    target = base / path
    if path.anchor or ".." in path.parts or WORKLOAD_MARKERS.intersection(part.lower() for part in path.parts):
        raise ValueError(f"invalid test path: {path}")
    if target.resolve() != target or not target.exists():
        raise ValueError(f"missing or redirected test path: {path}")
    return target


def python_target(value: str, *, allow_directory: bool) -> tuple[str, str]:
    """Validate the file part without treating pytest node IDs as filesystem paths."""
    filename, separator, node = value.partition("::")
    path = Path(filename)
    target = resolve_test_path(ROOT, path)
    suite = next((name for name, selection in ci_tests.SOFTWARE.items() if Path(selection[0]) in path.parents), "")
    if not suite and not any(Path(root) in path.parents for root in PUBLIC_ROOTS):
        raise ValueError(f"select a test below a supported test root: {value}")
    if target.is_dir():
        if not allow_directory or separator:
            raise ValueError(f"select a test file or node: {value}")
    elif not target.is_file() or not (path.match("test_*.py") or path.match("*_test.py")):
        raise ValueError(f"invalid pytest file: {value}")
    if separator:
        names, bracket, parameters = node.partition("[")
        if not all(name.isidentifier() for name in names.split("::")) or (bracket and not parameters.endswith("]")):
            raise ValueError(f"invalid pytest node: {value}")
    return suite, path.as_posix() + separator + node


def local_tasks(args: argparse.Namespace) -> list[Task]:
    """Create only requested Python and frontend jobs. Empty pytest arguments would collect the entire suite."""
    targets = [f"tests/{path}" for scope in args.scopes for path in SCOPES.get(scope, ())]
    software: dict[str, list[str]] = {name: [] for name in ci_tests.SOFTWARE}
    for value in args.include:
        suite, target = python_target(value, allow_directory=args.tier == "targeted")
        (software[suite] if suite else targets).append(target)
    tasks = [Task(args.tier, merge_targets(targets))] if targets else []
    for name, paths in software.items():
        if name in args.scopes:
            tasks.append(Task(name, tuple(ci_tests.selection(name))))
        elif paths:
            tasks.append(Task(name, merge_targets(paths)))
    if args.frontend:
        files = []
        for value in args.frontend:
            path = Path(value)
            target = resolve_test_path(ROOT / "src/frontend", path)
            in_frontend = path.is_relative_to("src") or path.is_relative_to("tests/integration")
            if not in_frontend or not target.is_file() or not path.name.endswith(".test.ts"):
                raise ValueError(f"invalid frontend test file: {value}")
            files.append(path.as_posix())
        tasks.append(Task("frontend", ("test", *dict.fromkeys(files)), "pnpm"))
    return tasks


def project_checks() -> list[Task]:
    """Mirror the regular quality, frontend and bundle checks without installing dependencies."""
    return [
        Task("lock", ("lock", "--check", "--offline"), "uv"),
        Task("ruff", ("-m", "ruff", "check", "src/astrophoto", "src/astrophoto_software", "tests", "scripts", "__init__.py"), "python"),
        Task("format", ("-m", "ruff", "format", "--check", "src/astrophoto", "src/astrophoto_software", "tests"), "python"),
        Task("architecture", ("scripts/check_architecture.py",), "python"),
        Task("i18n", ("scripts/check_i18n.py",), "python"),
        Task("standards", ("scripts/check_standards.py",), "python"),
        Task("policy", ("scripts/check_policy.py", "--base", "HEAD"), "python"),
        Task("metadata", ("scripts/release.py", "check"), "python"),
        Task("typecheck", ("typecheck",), "pnpm"),
        Task("test-types", ("typecheck:test",), "pnpm"),
        Task("lint", ("lint",), "pnpm"),
        *(Task(project, ("test", "--project", project), "pnpm") for project in ("node", "component", "browser")),
        Task("build", ("build",), "pnpm"),
    ]


def plan(argv: list[str]) -> tuple[argparse.Namespace, list[Task]]:
    """Require an explicit tier and never escalate an empty or unknown scope to full."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "tier", choices=("quick", "targeted", "public", "full"), help="C1 files/nodes, C2 modules or paths, C3 public or full"
    )
    parser.add_argument("scopes", nargs="*", help="targeted only: " + ", ".join((*SCOPES, *ci_tests.SOFTWARE)))
    parser.add_argument(
        "--include",
        action="append",
        default=[],
        metavar="FILE[::NODE]",
        help="Repeat for pytest targets. Only targeted accepts directories.",
    )
    parser.add_argument("--frontend", action="append", default=[], metavar="src/...test.ts")
    parser.add_argument("--serial", action="store_true", help="Use the unsplit public suite for public/full.")
    parser.add_argument("--plan", action="store_true", help="Print the plan without collecting tests or writing files.")
    args = parser.parse_args(argv)
    if args.tier in ("quick", "targeted"):
        if args.serial:
            parser.error("--serial is only for public/full")
        if args.tier == "quick" and args.scopes:
            parser.error("quick accepts only explicit files or pytest nodes")
        for scope in args.scopes:
            if scope not in SCOPES and scope not in ci_tests.SOFTWARE:
                parser.error(f"unknown module: {scope}")
        try:
            tasks = local_tasks(args)
        except ValueError as error:
            parser.error(str(error))
        if not tasks:
            parser.error("select --include or --frontend, or specify a module for targeted")
        return args, tasks

    if args.scopes or args.include or args.frontend:
        parser.error("public/full do not accept local selections")
    if args.serial:
        tasks = [Task("all", tuple(ci_tests.selection("all")))]
    else:
        tasks = [Task("inventory", ("--collect-only", *ci_tests.selection("all")))]
        tasks.extend(Task(group, tuple(ci_tests.selection(group))) for group in ("core", "business"))
    if args.tier == "full":
        tasks.extend(Task(suite, tuple(ci_tests.selection(suite))) for suite in ci_tests.SOFTWARE)
        tasks.extend(project_checks())
    return args, tasks


def command(task: Task, directory: Path) -> list[str]:
    """Use this interpreter for every test process and leave the daily frontend output alone."""
    if task.tool == "pytest":
        ignored = [f"--ignore-glob=*/{name}/*" for name in sorted(WORKLOAD_MARKERS)]
        return [sys.executable, "-m", "scripts.pytest_worker", str(directory), *task.args, *ignored]
    if task.tool == "python":
        return [sys.executable, *task.args]
    if task.tool == "uv":
        return [str(Path.home() / ".local/bin/uv.exe"), *task.args]
    pnpm = shutil.which("pnpm.ps1", mode=os.F_OK)
    if not pnpm:
        raise FileNotFoundError("pnpm.ps1 is required for local frontend checks")
    result = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", pnpm, "-C", "src/frontend", *task.args]
    if task.name == "build":
        result.extend(("--outDir", str(directory / "bundle")))
    if task.args[0] == "test":
        result.extend(("--reporter=default", "--reporter=json", f"--outputFile.json={directory / 'vitest.json'}"))
    return result


def check_bundle(directory: Path) -> None:
    """Fail on missing, extra or changed frontend output without overwriting js/."""
    actual = directory / "bundle"
    expected = ROOT / "js"
    for name in ("main.js", "assets/main.css"):
        if not (actual / name).is_file() or not (actual / name).stat().st_size:
            raise ValueError(f"Missing or empty output: {name}")
    built_files = {path.relative_to(actual) for path in actual.rglob("*") if path.is_file()}
    tracked_files = {path.relative_to(expected) for path in expected.rglob("*") if path.is_file()}
    if different_files := built_files ^ tracked_files:
        raise ValueError(f"Bundle differs: {min(different_files)}")
    for relative in sorted(built_files):
        if (actual / relative).read_bytes() != (expected / relative).read_bytes():
            raise ValueError(f"Bundle differs: {relative}")


def run_task(task: Task, output: Path) -> dict:
    """Run one process, preserving its log, wall time and failure even if another suite passes."""
    started = time.perf_counter()
    directory = output / task.name
    directory.mkdir()
    print(f"[{task.name}] started", flush=True)
    result = {"name": task.name, "exit": 1}
    try:
        args = command(task, directory)
        result["command"] = args
        with (directory / "output.log").open("wb") as log, TemporaryDirectory(prefix=f"ap-{task.name}-") as temp:
            env = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1")
            if task.tool == "pytest":
                env.update(PYTEST_DEBUG_TEMPROOT=temp, HYPOTHESIS_STORAGE_DIRECTORY=str(directory / "hypothesis"))
                for variable in ("ASTROPHOTO_DATA_HOME", "ASTROPHOTO_MCP_PORT"):
                    env.pop(variable, None)
            code = subprocess.run(args, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=False).returncode
        if task.tool == "pytest" and (directory / "pytest.json").exists():
            data = json.loads((directory / "pytest.json").read_text(encoding="utf-8"))
            result.update(collected=len(data["collected"]), **data["counts"])
        elif task.tool == "pytest" and not code:
            raise ValueError("Missing pytest results")
        if task.tool == "pnpm" and task.args[0] == "test" and (directory / "vitest.json").is_file():
            data = json.loads((directory / "vitest.json").read_text(encoding="utf-8"))
            result.update(
                passed=data["numPassedTests"], failed=data["numFailedTests"], skipped=data["numPendingTests"] + data["numTodoTests"]
            )
        elif task.tool == "pnpm" and task.args[0] == "test" and not code:
            raise ValueError("Missing Vitest results")
        if task.name == "build" and not code:
            check_bundle(directory)
        result["exit"] = code
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result["error"] = str(error)
    result["seconds"] = round(time.perf_counter() - started, 3)
    print(f"[{task.name}] exit={result['exit']} {result['seconds']}s {result.get('error', '')}", flush=True)
    return result


def check_partition(reference: list[str], core: list[str], business: list[str]) -> None:
    """Require exact coverage, including parameter cases, with no duplicates."""
    combined = Counter(core + business)
    expected = Counter(reference)
    if not core or not business or combined != expected or len(expected) != len(reference):
        missing = list(expected - combined)[:3]
        extra = list(combined - expected)[:3]
        raise ValueError(f"Invalid public split: missing={missing}, extra={extra}, empty or duplicate IDs are not allowed")


def write_timings(tasks: list[Task], output: Path) -> None:
    """Export per-case timings, leaving discovery and process startup in the wall time."""
    with (output / "timings.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(("suite", "file", "test", "outcome", "setup", "call", "teardown", "seconds"))
        for task in tasks:
            folder = output / task.name
            if task.name == "inventory":
                continue
            if (folder / "pytest.json").exists():
                data = json.loads((folder / "pytest.json").read_text(encoding="utf-8"))
                for nodeid, record in data["results"].items():
                    path, _, name = nodeid.partition("::")
                    phases = record["seconds"]
                    writer.writerow(
                        (
                            task.name,
                            path,
                            name,
                            record["outcome"],
                            phases.get("setup"),
                            phases.get("call"),
                            phases.get("teardown"),
                            sum(phases.values()),
                        )
                    )
            if (folder / "vitest.json").exists():
                data = json.loads((folder / "vitest.json").read_text(encoding="utf-8"))
                for file in data["testResults"]:
                    path = Path(file["name"]).relative_to(ROOT).as_posix()
                    for case in file["assertionResults"]:
                        millis = case.get("duration")
                        seconds = millis / 1000 if millis is not None else None
                        writer.writerow((task.name, path, case["fullName"], case["status"], None, None, None, seconds))


def run_plan(tasks: list[Task], output: Path) -> int:
    """Run complementary public groups together and record every independent result."""
    started = time.perf_counter()
    output.mkdir(parents=True)
    print(f"Report: {output}", flush=True)
    results = []
    coverage = None
    public_seconds = None
    remaining = list(tasks)
    if remaining[0].name == "inventory":
        inventory, *workers = remaining[:3]
        remaining = remaining[3:]
        results.append(run_task(inventory, output))
        if results[0]["exit"] == 0:
            with ThreadPoolExecutor(max_workers=2) as pool:
                results.extend(pool.map(run_task, workers, (output, output)))
            try:
                collected = {
                    task.name: json.loads((output / task.name / "pytest.json").read_text(encoding="utf-8"))["collected"]
                    for task in (inventory, *workers)
                }
                check_partition(collected["inventory"], collected["core"], collected["business"])
                coverage = {name: len(ids) for name, ids in collected.items()}
                print(f"Verified public collection: {coverage}", flush=True)
            except (OSError, ValueError, KeyError) as error:
                results.append({"name": "coverage", "exit": 1, "error": str(error)})
                print(error, file=sys.stderr)
        else:
            results.extend({"name": task.name, "exit": None, "blocked_by": inventory.name} for task in workers)
        public_seconds = round(time.perf_counter() - started, 3)
    elif remaining[0].name == "all":
        results.append(run_task(remaining.pop(0), output))
        public_seconds = results[0]["seconds"]
    results.extend(run_task(task, output) for task in remaining)
    try:
        write_timings(tasks, output)
    except (OSError, ValueError, KeyError) as error:
        results.append({"name": "timings", "exit": 1, "error": str(error)})
    failed = [row["name"] for row in results if row["exit"]]
    elapsed = round(time.perf_counter() - started, 3)
    counts = {field: sum(row.get(field, 0) for row in results) for field in ("passed", "failed", "skipped", "incomplete")}
    summary = {
        "seconds": elapsed,
        "public_seconds": public_seconds,
        "public_partition": coverage,
        "failed_tasks": failed,
        "counts": counts,
        "tasks": results,
    }
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Elapsed {elapsed}s. Tests: {counts}. Failed tasks: {failed or 'none'}")
    return int(bool(failed))


def main(argv: list[str]) -> int:
    """Preview a selection or run it with the existing host interpreter."""
    args, tasks = plan(argv)
    if args.plan:
        for task in tasks:
            print(task.name, task.tool, *task.args)
        return 0
    if Path(sys.executable).resolve() != (ROOT.parents[1] / ".venv/Scripts/python.exe").resolve():
        raise SystemExit("Run from the ComfyUI host environment.")
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8]
    return run_plan(tasks, ROOT / ".artifact/reports/tests" / run_id)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
