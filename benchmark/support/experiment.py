"""Run resumable, bounded experiments using the existing single-run CLI."""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

from .catalog import load_scenarios
from .experiment_report import analyze, group_rows, render, spread
from .reporting import git_identity, system_environment, write_json

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS = ROOT / ".artifact/benchmark/experiments"


def _name(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", value):
        raise argparse.ArgumentTypeError("Use 1-80 ASCII letters, digits, underscores or hyphens")
    return value


def add_experiment_parser(commands) -> None:
    parser = commands.add_parser("experiment", help="Measure a baseline, named steps and a final comparison")
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("start", "measure", "report", "discard"):
        sub = actions.add_parser(action)
        sub.add_argument("--name", required=True, type=_name)
        if action == "start":
            sub.add_argument("--scenario", required=True)
            sub.add_argument("--scale")
            sub.add_argument("--seed", type=int, default=20261219)
            sub.add_argument("--max-runs", type=int, choices=(3, 5, 7), default=7)
            sub.add_argument("--threshold", type=float, default=15.0, help="Allowed range / median in percent")
        if action in ("measure", "discard"):
            sub.add_argument("--step", type=_name, required=True)
        sub.set_defaults(handler=command_experiment)


def _save(root: Path, manifest: dict[str, Any]) -> None:
    temp = root / "manifest.tmp"
    write_json(temp, manifest)
    temp.replace(root / "manifest.json")


def _configuration(args: argparse.Namespace) -> dict[str, Any]:
    scenario = next((s for s in load_scenarios() if s.id == args.scenario), None)
    if scenario is None or "benchmark" not in scenario.modes:
        raise ValueError("Select one registered benchmark scenario")
    scale = args.scale or next((s for s in ("small", "small-100", "smoke") if s in scenario.scales), None)
    if scale not in scenario.scales:
        raise ValueError(f"Choose an explicit scale from {sorted(scenario.scales)}")
    if not math.isfinite(args.threshold) or args.threshold < 0:
        raise ValueError("Threshold must be finite and nonnegative")
    return {
        "scenario": scenario.id,
        "scale": scale,
        "parameters": scenario.scales[scale],
        "seed": args.seed,
        "profile": "profile" in scenario.modes,
        "max_runs": args.max_runs,
        "threshold": args.threshold,
    }


def _environment(root: Path) -> dict[str, Any]:
    env = system_environment(
        "SQLAlchemy",
        "astropy",
        "numpy",
        "fitsio",
        "Pillow",
        "psutil",
        "aiohttp",
        "fastmcp",
        "rawpy",
        "tifffile",
        "imagecodecs",
        target=root,
    )
    if env.get("disk"):
        env["disk"].pop("free_bytes", None)
    return env


def _collect(root: Path, state: dict, step: dict, mode: str, count: int) -> dict:
    config = state["config"]
    folder = root / step["name"] / f"{mode}-{uuid4().hex[:10]}"
    if not folder.resolve().is_relative_to(root):
        raise ValueError("Step directory outside experiment")
    cmd = [
        sys.executable,
        str(ROOT / "benchmark/run.py"),
        "run",
        "--scenario",
        config["scenario"],
        "--scale",
        config["scale"],
        "--mode",
        mode,
        "--seed",
        str(config["seed"]),
        "--runs",
        str(count),
        "--warmup",
        "1" if mode == "benchmark" else "0",
        "--output-dir",
        str(folder),
    ]
    subprocess.run(cmd, cwd=ROOT, check=True)
    path = folder / f"{config['scenario']}.{mode}.json"
    if git_identity() != step["code"]:
        raise ValueError("Worktree changed during measurement")
    return {"path": path.relative_to(root).as_posix(), "rounds": count, "mode": mode}


def _load(root: Path, config: dict, step: dict, item: dict) -> dict:
    path = (root / item["path"]).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Run path outside experiment")
    data = json.loads(path.read_text(encoding="utf8"))
    mode = item["mode"]
    if (
        data["code"] != step["code"]
        or data["scenario"] != config["scenario"]
        or data["scale"] != config["scale"]
        or data["mode"] != mode
        or data["protocol"]["rounds"] != item["rounds"]
        or data["protocol"]["warmup_runs"] != int(mode == "benchmark")
        or data["load"]["cache_state"] != ("warm-after-first-trial" if mode == "benchmark" else "cold-or-script-defined")
        or data["protocol"]["instrumentation"] != (mode == "profile")
        or data["load"]["seed"] != config["seed"]
        or data["load"]["scale_parameters"] != config["parameters"]
    ):
        raise ValueError(f"Changed workload or evidence: {item['path']}")
    return data


def _measure(root: Path, state: dict, name: str) -> None:
    config = state["config"]
    steps = state["steps"]
    code = git_identity()
    if not code.get("commit") or _environment(root) != state["environment"]:
        raise ValueError("Missing Git identity or changed environment. Start a new experiment.")
    step = next((s for s in steps if s["name"].casefold() == name.casefold()), None)
    if step is None:
        if not steps and name != "baseline":
            raise ValueError("Run start to establish a baseline")
        if steps and not steps[-1]["complete"]:
            raise ValueError(f"Resume or discard {steps[-1]['name']} before measuring a new step")
        step = {"name": name, "code": code, "runs": [], "complete": False}
        steps.append(step)
        _save(root, state)
    elif step["code"] != code:
        raise ValueError("Step belongs to another revision. Restore it to resume, or choose a new step for changed code.")
    if step["complete"]:
        print(f"Reusing completed step {name}")
        return
    reports = [_load(root, config, step, item) for item in step["runs"]]
    while True:
        times, profile = group_rows(reports)
        rounds = sum(item["rounds"] for item in step["runs"] if item["mode"] == "benchmark")
        noisy = any(spread(rows) > config["threshold"] for rows in times.values())
        if not rounds or (noisy and rounds < config["max_runs"]):
            mode, count = "benchmark", 2 if rounds else 3
        elif config["profile"] and not profile:
            mode, count = "profile", 1
        else:
            step["complete"] = True
            _save(root, state)
            return
        print(f"{name}: {mode}, +{count} rounds", flush=True)
        item = _collect(root, state, step, mode, count)
        reports.append(_load(root, config, step, item))
        group_rows(reports)
        step["runs"].append(item)
        _save(root, state)


def _discard(root: Path, state: dict, name: str) -> None:
    """Exclude one step without deleting its evidence or weakening revision checks."""
    steps = state["steps"]
    for index, step in enumerate(steps):
        if step["name"].casefold() == name.casefold():
            if index == 0 and step["complete"]:
                raise ValueError("A completed baseline is immutable. Choose a new experiment name.")
            state.setdefault("discarded", []).append(steps.pop(index))
            _save(root, state)
            return
    raise ValueError("Unknown step")


def command_experiment(args: argparse.Namespace) -> int:
    root = EXPERIMENTS / args.name
    try:
        if root.is_symlink() or root.is_junction() or root.resolve().parent != EXPERIMENTS.resolve():
            raise ValueError("Invalid experiment directory")
        path = root / "manifest.json"
        if args.action == "start":
            config = _configuration(args)
            if not path.exists():
                root.mkdir(parents=True, exist_ok=False)
                _save(root, {"version": 1, "config": config, "environment": _environment(root), "steps": []})
        state = json.loads(path.read_text(encoding="utf8"))
        if state["version"] != 1:
            raise ValueError("Unsupported experiment manifest")
        if args.action == "start" and state["config"] != config:
            raise ValueError("Experiment settings differ. Choose another name.")
        if args.action == "discard":
            _discard(root, state, args.step)
            if not state["steps"]:
                print("Incomplete baseline discarded. Repeat start.")
                return 0
        elif args.action != "report":
            _measure(root, state, "baseline" if args.action == "start" else args.step)
        if not state["steps"] or not all(step["complete"] for step in state["steps"]):
            raise ValueError("Experiment incomplete. Resume the unfinished step.")
        results = []
        for step in state["steps"]:
            reports = [_load(root, state["config"], step, item) for item in step["runs"]]
            results.append(analyze(state["config"], step, reports))
        render(root, state, results)
        print(f"Experiment: {root / 'report.md'}")
        return 0
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Experiment not comparable: {exc}", file=sys.stderr)
        return 2
