"""Progressive experiment controller. Scenarios supply measured events and validation."""

import argparse
import json
import math
import re
import shutil
from collections import defaultdict

from perf_compare import check_coverage, compare, read, save, validated
from perf_resources import intervals

METRICS = {
    "latency": "ms",
    "memory": "peak_bytes",
    "disk": "io_bytes",
    "transfer": "transfer_bytes",
    "cpu": "cpu_ms",
    "gpu": "gpu_ms",
    "throughput": "ms_per_unit",
    "ui": "blocked_ms",
}


def union_ms(events):
    cursor = -1
    total = 0
    for e in sorted(events, key=lambda e: e["start"]):
        if e["end"] < e["start"]:
            raise ValueError(e["id"])
        total += max(0, e["end"] - max(cursor, e["start"]))
        cursor = max(cursor, e["end"])
    return total / 1e6


def aggregate(events, expanded):
    groups = defaultdict(list)
    for e in events:
        groups[e["id"]].append(e)
    result = []
    for key, group in groups.items():
        first = group[0]
        parent = key.rpartition(".")[0]
        if parent and (parent not in groups or (parent not in expanded and groups[parent][0]["status"] != "expanded")):
            raise ValueError(f"Unplanned child: {key}")
        row = dict(
            id=key,
            parent=parent,
            type=first["type"],
            location=first["location"],
            status="expanded" if key in expanded else first["status"],
            start=min(e["start"] for e in group),
            calls=len(group),
            ms=sum(e["end"] - e["start"] for e in group) / 1e6 if first.get("serial") else union_ms(group),
            max_ms=max((e["end"] - e["start"]) / 1e6 for e in group),
        )
        for field in ("io_bytes", "transfer_bytes", "cpu_ms", "peak_bytes", "copy_bytes", "gpu_ms", "blocked_ms", "units"):
            if all(e.get(field) is not None for e in group):
                row[field] = (max if field == "peak_bytes" else sum)(e[field] for e in group)
        if row.get("units"):
            row["ms_per_unit"] = row["ms"] / row["units"]
        result.append(row)
    return sorted(result, key=lambda r: r["start"])


def select(rows, objective, ratio, epoch=None):
    metric = METRICS[objective]
    eligible = []
    excluded = {}
    for r in rows:
        if r["status"] not in {"expandable", "unresolved"}:
            excluded[r["id"]] = r["status"]
        elif r.get(metric) is None:
            excluded[r["id"]] = "missing_metric"
        else:
            eligible.append(r)
    eligible.sort(key=lambda r: (-r[metric], r["id"]))
    k = math.ceil(len(eligible) * ratio)
    return dict(
        epoch=epoch,
        metric=metric,
        unit="bytes" if metric.endswith("bytes") else "ms/unit" if metric == "ms_per_unit" else "ms",
        ratio=ratio,
        basis="Measured operation cost, not a causal critical path",
        candidates=len(eligible) + list(excluded.values()).count("missing_metric"),
        n=len(eligible),
        k=k,
        targets=[r["id"] for r in eligible[:k]],
        ranking=[
            dict(
                id=r["id"],
                parent=r["parent"],
                score=r[metric],
                location=r["location"],
                boundary=r["type"],
                action="Measure child operations up to src call boundary",
            )
            for r in eligible
        ],
        excluded=excluded,
        exhausted=not eligible and not {"missing_metric", "failed", "unavailable", "mixed"}.intersection(excluded.values()),
    )


def verify(previous, rows, targets):
    ids = {r["id"] for r in rows}
    if lost := {r["id"] for r in previous if r["status"] != "observer"} - ids:
        raise ValueError(f"Lost boundaries: {lost}")
    old = {r["id"] for r in previous}
    hits = {
        t: [
            r["id"]
            for r in rows
            if r["parent"] == t
            and r["id"] not in old
            and r["calls"]
            and r["status"] not in {"observer", "automation", "mixed", "failed", "unavailable"}
        ]
        for t in targets
    }
    if (previous and not hits) or not all(hits.values()):
        raise ValueError(f"No new measurements: {hits}")
    return hits


def render(folder):
    meta = read(folder / "epoch.json")
    rows = read(folder / "tree.json")
    queue = read(folder / "next.json")
    lines = [
        f"# {folder.name} · {meta['wall_ms']:.2f} ms",
        "",
        f"Automation: {meta.get('automation_ms', 'N/A')} ms. Remaining: {meta.get('remaining_ms', 'N/A')} ms.",
        "",
        "```text",
    ]

    def walk(parent, depth):
        for row in rows:
            if row["parent"] == parent:
                lines.append("  " * depth + f"{row['id'].split('.')[-1]} {row['ms']:.3f} ms ×{row['calls']} {row['status']}")
                walk(row["id"], depth + 1)

    walk("", 0)
    lines.extend(
        [
            "```",
            "",
            f"Candidates {queue.get('candidates', 'N/A')} · Ranked {queue['n']} · Selected {queue['k']} · " + ", ".join(queue["targets"]),
            "",
            "|Process|PID|Samples|Max gap ms|Tail gap ms|Start MiB|Peak MiB|Growth MiB|End MiB|CPU ms|Read bytes|Write bytes|",
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for s in meta["resources"]:
        lines.append(
            f"|{s['role']}|{s['pid']}|{s['samples']}|{s['max_gap_ms']:.2f}|{s.get('tail_gap_ms', 'N/A')}|"
            f"{s['start'] / 2**20:.2f}|{s['peak'] / 2**20:.2f}|{s['growth'] / 2**20:.2f}|{s['end'] / 2**20:.2f}|"
            f"{s['cpu_ms']:.2f}|{s['read']}|{s['write']}|"
        )
    lines.extend(
        [
            "",
            "## Host windows (sampled; concurrent activity included)",
            "",
            "|Stage|Samples|Peak growth MiB|CPU ms|Read bytes|Write bytes|",
            "|---|---|---|---|---|---|",
        ]
    )
    for r in rows:
        if w := r.get("host_window"):
            lines.append(f"|{r['id']}|{w['samples']}|{w['growth'] / 2**20:.2f}|{w['cpu_ms']:.2f}|{w['read']}|{w['write']}|")
    hot = read(folder / "hotspots.json")
    lines.extend(["", "## Terminal operations only", "", "|Type|ms|", "|---|---|"])
    lines.extend(f"|{k}|{v:.3f}|" for k, v in hot["terminal_ms"].items())
    lines.extend(["", "Intervals may overlap across lanes. RSS is sampled per process. See hotspots.json and validation.json."])
    (folder / "tree.md").write_text("\n".join(lines) + "\n", encoding="utf8")


def finish(folder, previous, targets, expanded, config):
    validated(folder)
    events = [json.loads(line) for line in (folder / "events.jsonl").read_text(encoding="utf8").splitlines()]
    rows = aggregate(events, expanded)
    hits = verify(previous, rows, targets)
    check_coverage(rows, expanded)
    samples = [json.loads(line) for line in (folder / "resources.jsonl").read_text().splitlines()]
    meta = read(folder / "epoch.json")
    meta.update(hits=hits, resources=intervals(samples, meta["begin"], meta["end"]))
    if not any(s["role"] == "host" for s in meta["resources"]):
        raise ValueError("Missing host samples")
    for r in rows:
        if not r["parent"]:
            window = intervals(samples, r["start"], r["start"] + round(r["ms"] * 1e6))
            r["host_window"] = next((s for s in window if s["role"] == "host"), None)
    queue = select(rows, config["objective"], config["ratio"], folder.name)
    leaves = sorted((r for r in rows if r["status"] in {"atomic", "external"}), key=lambda r: -r["ms"])
    by_type = defaultdict(float)
    for r in leaves:
        by_type[r["type"]] += r["ms"]
    save(folder / "hotspots.json", dict(terminal_ms=dict(sorted(by_type.items(), key=lambda i: -i[1])), details=leaves))
    save(folder / "epoch.json", meta)
    save(folder / "tree.json", rows)
    save(folder / "next.json", queue)
    render(folder)
    return queue


def set_progress(config, queue):
    count = config["completed_expansions"]
    if config.get("baseline"):
        reason = "comparison"
    elif queue["exhausted"]:
        reason = "exhausted"
    elif not queue["targets"]:
        reason = "incomplete"
    elif count >= config["budget"]:
        reason = "budget"
    else:
        reason = "continue"
    config.update(
        targets=queue["targets"],
        reason=reason,
        ready=reason != "continue",
        decision_ready=reason == "exhausted" or (reason == "budget" and count >= 3),
    )


def progress(config):
    return {
        k: config.get(k, 0)
        for k in (
            "valid",
            "completed_expansions",
            "budget",
            "inherited",
            "recoveries",
            "recalculations",
            "reason",
            "decision_ready",
            "targets",
        )
    }


def experiment(root, name):
    """Resolve an experiment name within the project performance directory."""
    if not name or not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise ValueError("Expected an experiment name")
    path = root / ".artifact/performance" / name
    if path.resolve().parent != path.parent.resolve():
        raise ValueError("Invalid experiment path")
    return path


def baseline(root, name, index, flow):
    base = experiment(root, name)
    state = read(base / "state.json")
    if state["flow"] != flow:
        raise ValueError("Wrong scenario")
    if index is None:
        index = state["valid"] - 1
    if not 0 <= index < state["valid"]:
        raise ValueError("No valid baseline at this epoch")
    folder = base / f"epoch-{index:03d}"
    validated(folder)
    return folder, state, index


def check_plan(expanded):
    planned = set(expanded)
    if len(planned) != len(expanded):
        raise ValueError("Duplicate probe")
    for key in planned:
        if "." in key and key.rpartition(".")[0] not in planned:
            raise ValueError(f"Missing probe parent: {key}")


def inherit(base, scenario, args, src, old, index):
    source = src.parent
    contract = read(source / "contract.json")
    if contract != scenario.contract():
        raise ValueError("Input changed")
    if old["objective"] not in getattr(scenario, "objectives", METRICS):
        raise ValueError("Unsupported inherited objective")
    if args.objective and args.objective != old["objective"] or args.top and args.top != old["ratio"]:
        raise ValueError("Cannot change inherited ranking")
    expanded = read(src / "plan.json")["expanded"]
    check_plan(expanded)
    check_coverage(read(src / "tree.json"), expanded)
    ref = dict(name=source.name, epoch=index)
    config = dict(
        flow=scenario.name,
        objective=old["objective"],
        ratio=old["ratio"],
        expanded=expanded,
        targets=[],
        valid=0,
        budget=0,
        ready=False,
        origin=ref,
    )
    if args.command == "extend":
        if old.get("baseline") or (expanded and not index):
            raise ValueError("Cannot count a comparison as an expansion")
        prior = []
        for i in range(index + 1):
            original = source / f"epoch-{i:03d}"
            validated(original)
            plan = read(original / "plan.json")
            check_plan(plan["expanded"])
            if plan["expanded"] != prior + plan["targets"] or (not i and plan["targets"]):
                raise ValueError("Broken inherited plan")
            prior = plan["expanded"]
            if i:
                hits = read(original / "epoch.json")["hits"]
                if not plan["targets"] or not all(hits.get(k) for k in plan["targets"]):
                    raise ValueError("Unverified inherited expansion")
        config.update(valid=index + 1, inherited=index + 1, completed_expansions=index, budget=index + args.expansions, last=src.name)
    else:
        if hasattr(scenario, "rebuild") and "automation_ms" not in read(src / "epoch.json"):
            raise ValueError("Normalize legacy timing with extend before comparison")
        config["baseline"] = ref
    base.mkdir(parents=True)
    save(base / "contract.json", contract)
    if args.command == "extend":
        for i in range(index + 1):
            folder = base / f"epoch-{i:03d}"
            folder.mkdir()
            for f in (source / folder.name).iterdir():
                if f.is_file() and f.suffix in {".json", ".jsonl", ".md"}:
                    shutil.copyfile(f, folder / f.name)
        last = base / src.name
        meta = read(last / "epoch.json")
        if "automation_ms" not in meta and hasattr(scenario, "rebuild"):
            scenario.rebuild(last, expanded)
            # Historical client windows included automation. Rebuild the diagnostic
            # frontier only; the original hit ledger still proves the expansions.
            queue = finish(last, [], [], expanded, config)
            updated = read(last / "epoch.json")
            updated["hits"] = meta.get("hits", {})
            save(last / "epoch.json", updated)
        else:
            queue = select(read(last / "tree.json"), config["objective"], config["ratio"], last.name)
            save(last / "next.json", queue)
            render(last)
        set_progress(config, queue)
    save(base / "state.json", config)
    return config


def cli(root, scenario):
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["init", "run", "resume", "next", "report", "compare", "recalculate", "extend", "compare-run"])
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--objective", choices=METRICS)
    parser.add_argument("--top", type=float)
    parser.add_argument("--expansions", type=int)
    parser.add_argument("--from", dest="source")
    parser.add_argument("--baseline")
    parser.add_argument("--epoch", type=int)
    parser.add_argument("--runs", type=int, choices=[1], default=1)
    args = parser.parse_args()
    cmd = args.command
    if args.expansions is not None and cmd not in ("init", "extend"):
        parser.error("Use --expansions with init or extend")
    if args.expansions is None:
        args.expansions = 3
    if args.objective and args.objective not in getattr(scenario, "objectives", METRICS):
        parser.error("Unsupported objective for scenario")
    if cmd not in ("init", "extend", "compare-run") and (args.objective or args.top is not None):
        parser.error("Cannot change an existing experiment")
    if (args.top is not None and not 0 < args.top <= 1) or args.expansions < 0:
        parser.error("Invalid ratio or budget")
    if (cmd == "extend") != bool(args.source) or (args.baseline and cmd not in ("compare", "compare-run")):
        parser.error("Use --from for extend and --baseline for comparisons")
    if cmd == "compare-run" and not args.baseline or args.epoch is not None and not (args.source or args.baseline):
        parser.error("Missing baseline")
    base = experiment(root, args.experiment)
    state = base / "state.json"
    if cmd == "init":
        contract = scenario.contract()
        base.mkdir(parents=True)
        save(base / "contract.json", contract)
        save(
            state,
            dict(
                flow=scenario.name,
                objective=args.objective or "latency",
                ratio=args.top or 0.30,
                budget=args.expansions,
                valid=0,
                expanded=[],
                targets=[],
                ready=False,
            ),
        )
        return
    if cmd in ("extend", "compare-run"):
        src, old, index = baseline(root, args.source or args.baseline, args.epoch, scenario.name)
        config = inherit(base, scenario, args, src, old, index)
        if cmd == "extend":
            print(progress(config))
            return
        cmd = "run"
    config = read(state)
    if config["flow"] != scenario.name:
        raise ValueError("Wrong scenario")
    n = config["valid"]
    last = base / f"epoch-{n - 1:03d}"
    if cmd in ("next", "report", "compare"):
        if not n:
            raise ValueError("No completed run")
        if cmd == "report":
            render(last)
            print(progress(config))
            print((last / "tree.md").read_text(encoding="utf8"))
        elif cmd == "next":
            print(read(last / "next.json"))
        elif args.baseline:
            src, _, _ = baseline(root, args.baseline, args.epoch, scenario.name)
            if src.resolve() == last.resolve():
                raise ValueError("Cannot compare an epoch to itself")
            compare(src, last)
            print((last / "comparison.md").read_text(encoding="utf8"))
        else:
            for i in range(n):
                f = base / f"epoch-{i:03d}"
                print(f.name, read(f / "epoch.json")["wall_ms"], "ms", len(read(f / "tree.json")), "operations")
        return
    recalc = cmd == "recalculate"
    if recalc:
        if not n or (base / f"epoch-{n:03d}").exists():
            raise ValueError("No completed epoch or unfinished attempt pending")
        n -= 1
    elif config["ready"] or (n and not config["targets"]):
        raise ValueError("Finished or no measurable targets")
    folder = base / f"epoch-{n:03d}"
    if read(base / "contract.json") != scenario.contract():
        raise ValueError("Input changed")
    if recalc:
        plan = read(folder / "plan.json")
    else:
        plan = dict(expanded=config["expanded"] + config["targets"], targets=config["targets"])
    expanded = plan["expanded"]
    check_plan(expanded)
    if cmd == "run":
        if folder.exists():
            raise ValueError("Unfinished attempt: inspect evidence and use resume")
        scenario.preflight(expanded)
        folder.mkdir()
        save(folder / "plan.json", plan)
        config["attempts"] = config.get("attempts", 0) + 1
        config["pending"] = folder.name
        save(state, config)
        scenario.run(folder, expanded)
    else:
        if read(folder / "plan.json") != plan:
            raise ValueError("Plan changed")
        scenario.recover(folder, expanded)
        key = "recalculations" if recalc else "recoveries"
        config[key] = config.get(key, 0) + 1
    prior = read(base / f"epoch-{n - 1:03d}/tree.json") if n else []
    queue = finish(folder, prior, plan["targets"], expanded, config)
    config.pop("pending", None)
    config.update(valid=n + 1, completed_expansions=n, expanded=expanded, last=folder.name)
    set_progress(config, queue)
    save(state, config)
    print(progress(config))
    if ref := config.get("baseline"):
        src, _, _ = baseline(root, ref["name"], ref["epoch"], scenario.name)
        try:
            compare(src, folder)
        except (ValueError, OSError):
            config["reason"] = "comparison_failed"
            save(state, config)
            raise
        print((folder / "comparison.md").read_text(encoding="utf8"))
    else:
        print((folder / "tree.md").read_text(encoding="utf8"))
