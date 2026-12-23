"""Rank review candidates and require a decision for every finding in scope."""

import argparse
from pathlib import Path

from checks import rank, required
from inventory import OUT, ROOT, RULES, diff, read, save, verify
from structure_report import baseline, ranking

DECISIONS = ("reviewed", "planned", "optimized", "retained", "recheck")


def priority(item):
    """Sort structural risks ahead of churn and documentation-only findings."""
    findings = item["findings"]
    return (
        -findings[0]["level"],
        -sum(v["level"] == 2 for v in findings),
        -item["growth"],
        -sum(v["level"] == 1 for v in findings),
        item["path"],
    )


def queue(data, changes, state, paths, previous=None):
    """Reuse a decision only when scope, content, policy and findings still match."""
    result = []
    for name, row in data["files"].items():
        if paths and not any(name == p or name.startswith(p + "/") for p in paths):
            continue
        if previous and name not in changes:
            continue
        delta = changes.get(name, {}).get("growth_lines", 0)
        findings = rank(row, delta, previous["files"].get(name) if previous else None)
        if not findings:
            continue
        record = state.get(name)
        anchor = previous["stamp"] if previous else None
        item = dict(path=name, digest=row["digest"], findings=findings, growth=delta, anchor=anchor, kind=row["kind"])
        status = "pending"
        if record:
            matches = record.get("rules") == RULES and all(record.get(k) == v for k, v in item.items())
            status = record["status"] if matches else "recheck"
            if matches:
                item["reason"] = record["reason"]
        result.append(dict(**item, status=status))
    return sorted(result, key=priority)


def decide(parser, args, items):
    """Validate the decision and reject deferral of mandatory Fast findings."""
    path = args.decide.resolve().relative_to(ROOT).as_posix()
    item = next((x for x in items if x["path"] == path), None)
    if not item or not args.status or not (args.reason or "").strip():
        parser.error("Decision requires a candidate, status and nonempty reason")
    if args.fast and required(item["findings"]) and args.status not in ("retained", "recheck"):
        parser.error("Fix the violation and refresh, or document the specific exception with retained")
    item.update(status=args.status, reason=args.reason.strip())
    return item


def arguments():
    """Keep inventory-only and scoped review modes mutually exclusive."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fast", action="store_true")
    mode.add_argument("--baseline", action="store_true", help="Save the full inventory ranking without applying or recording decisions")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--decide", type=Path)
    parser.add_argument("--status", choices=DECISIONS)
    parser.add_argument("--reason")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.baseline and (args.paths or args.decide or args.check):
        parser.error("Baseline covers the entire project and does not process decisions")
    if args.fast and args.paths:
        parser.error("Fast checks the entire working delta. Use a scoped rotation for individual paths")
    return parser, args


def main():
    """Select the Fast delta, a scoped rotation, or a standalone full baseline."""
    parser, args = arguments()
    data = read(OUT / "latest.json")
    verify(data)
    if data["errors"]:
        parser.error("Resolve inventory parse failures")
    changes, before = data["changes"], None
    if args.fast:
        if not (OUT / "before.json").exists():
            parser.error("Missing pre-edit snapshot")
        before = read(OUT / "before.json")
        if before.get("errors") or before["stamp"] == data["stamp"]:
            parser.error("Require a clean pre-edit snapshot and a new inventory after editing")
        changes = diff(data["files"], before["files"])
    paths = [p.resolve().relative_to(ROOT).as_posix() for p in args.paths]
    if "." in paths:
        paths = []
    if any(not any(k == p or k.startswith(p + "/") for k in data["files"].keys() | changes.keys()) for p in paths):
        parser.error("Unrecognized scope")
    if args.baseline:
        items = queue(data, {}, {}, [])
        baseline(OUT, data, items)
        return
    statefile = OUT / ("fast.json" if args.fast else "rotation.json")
    state = read(statefile) if statefile.exists() else {}
    items = queue(data, changes, state, paths, before)
    if args.decide:
        item = decide(parser, args, items)
        state[item["path"]] = dict(**item, rules=RULES, stamp=data["stamp"])
        save(statefile, state)
    scoped = {k: v for k, v in changes.items() if not paths or any(k == p or k.startswith(p + "/") for p in paths)}
    publish(items, scoped, data["stamp"], args)


def publish(items, changes, stamp, args):
    """Show a short console preview but gate every candidate in the requested scope."""
    pending = [r for r in items if r["status"] in ("pending", "recheck")]
    status = "REVIEW_REQUIRED" if pending else "ASSESSED"
    summary = f"{status} files={len(items)} pending={len(pending)} changes={len(changes)} net={sum(c['growth_lines'] for c in changes.values()):+}"
    folder = OUT / "reports"
    ranking(folder, stamp, summary, items, "fast" if args.fast else "ranking")
    print(summary)
    for r in pending[: args.limit]:
        print(r["path"], r["findings"][0], len(r["findings"]), "findings")
    if args.check and pending:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
