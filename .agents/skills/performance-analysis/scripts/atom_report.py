"""Build the single-epoch views and source coverage offline. One folder represents one flow."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

TYPES = frozenset(
    """
COMPUTE MEMORY_ALLOC MEMORY_COPY DATA_CONVERT DATA_LAYOUT SERIALIZATION VALIDATION
FILE_READ FILE_WRITE FILE_SYNC FILE_METADATA FILE_MANAGEMENT DB_READ DB_WRITE DB_TRANSACTION
HTTP IPC SCHEDULING QUEUE_WAIT LOCK_WAIT ASYNC_WAIT INITIALIZATION
UI_STATE UI_RENDER UI_WAIT AUTOMATION EXTERNAL UNATTRIBUTED
""".split()
)
KEY = ("type", "stage", "module", "name", "kind")
METRICS = ("calls", "self_ms", "total_ms", "max_self_ms", "avg_self_ms", "bytes", "errors", "critical", "location")
TIMELINE = (
    "id",
    "parent_id",
    "link_id",
    "start_ms",
    "end_ms",
    "total_ms",
    "self_ms",
    *KEY,
    "issue",
    "location",
    "pid",
    "tid",
    "lane",
    "bytes",
    "status",
    "critical",
)


def ms(ns):
    return round(ns / 1e6, 6)


def account(events, wall):
    """Only deduct contained intervals on a single thread and logical lane."""
    if not isinstance(wall, int) or wall <= 0 or not events:
        raise ValueError("Missing wall time or events")
    events.sort(key=lambda e: (e["start_ns"], -e["end_ns"]))
    stacks = defaultdict(list)
    seen = set()
    cursor = uncovered = 0
    for e in events:
        lo, hi = e["start_ns"], e["end_ns"]
        if not all(isinstance(n, int) for n in (lo, hi)) or not 0 <= lo <= hi <= wall:
            raise ValueError(("Invalid interval", e))
        if not e["id"] or e["id"] in seen or e["type"] not in TYPES:
            raise ValueError(("Duplicate ID or unknown type", e))
        if any(e.get(k) in (None, "") for k in (*KEY[:-1], "location", "pid", "tid", "lane", "status")):
            raise ValueError(("Missing attribution", e))
        if e.get("critical", "unknown") not in ("yes", "no", "unknown"):
            raise ValueError(("Invalid critical path label", e))
        if e.get("bytes") is not None and (not isinstance(e["bytes"], int) or e["bytes"] < 0):
            raise ValueError(("Invalid byte count", e))
        seen.add(e["id"])
        uncovered += max(0, lo - cursor)
        cursor = max(cursor, hi)
        stack = stacks[e["pid"], e["tid"], e["lane"]]
        while stack and stack[-1]["end_ns"] <= lo:
            stack.pop()
        parent = stack[-1] if stack else None
        if parent and hi > parent["end_ns"]:
            raise ValueError(("Crossing intervals on one lane", parent["id"], e["id"]))
        parent_id = parent["id"] if parent else ""
        if e.get("parent_id", parent_id) != parent_id:
            raise ValueError(("Invalid local parent", e))
        if parent:
            parent["self_ns"] -= hi - lo
        e.update(parent_id=parent_id, self_ns=hi - lo, start_ms=ms(lo), end_ms=ms(hi), total_ms=ms(hi - lo))
        e.setdefault("critical", "unknown")
        stack.append(e)
    for e in events:
        e["self_ms"] = ms(e["self_ns"])
    return uncovered + wall - cursor


def aggregate(events, keys):
    groups = defaultdict(list)
    for e in events:
        groups[tuple(e[k] for k in keys)].append(e)
    result = []
    for key, items in groups.items():
        own = sum(x["self_ns"] for x in items)
        sizes = [x["bytes"] for x in items if x.get("bytes") is not None]
        result.append(
            dict(zip(keys, key, strict=True))
            | dict(
                calls=len(items),
                self_ms=ms(own),
                total_ms=ms(sum(x["end_ns"] - x["start_ns"] for x in items)),
                max_self_ms=ms(max(x["self_ns"] for x in items)),
                avg_self_ms=ms(own / len(items)),
                bytes=sum(sizes) if sizes else None,
                errors=sum(x["status"] != "ok" for x in items),
                critical="/".join(sorted({x["critical"] for x in items})),
                location=" | ".join(sorted({x["location"] for x in items})) if len(keys) > 1 else "",
            )
        )
    return sorted(result, key=lambda r: (-r["self_ms"], *(r[k] for k in keys)))


LEAVES = {"ATOMIC", "EXTERNAL"}
KINDS = LEAVES | {"COMPOSITE", "UNATTRIBUTED", "SCOPE", "OBSERVER"}


def prepare(folder, files):
    """Start an unreviewed plan from the Python and frontend source inventories."""
    sites = []
    seen = set()
    for path in files:
        with path.open(encoding="utf-8-sig") as source:
            for line in source:
                if not line.strip():
                    continue
                row = json.loads(line)
                site = {k: row[k] for k in ("name", "location", "column", "scope", "op")}
                site["location"] = f"{site['location']}:{site['column']}"
                key = site["name"], site["location"]
                if key in seen:
                    raise ValueError(("Duplicate source operation", key))
                seen.add(key)
                sites.append(dict(site, kind="UNATTRIBUTED", reason="", expected=None))
    if not sites:
        raise ValueError("Empty source inventory")
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "boundaries.json").open("x", encoding="utf-8") as f:
        json.dump({"reviewed": False, "sites": sites}, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"draft_sites": len(sites)}))


def reconcile(folder, meta, events):
    """Check independent call-site expectations, never infer leaves from durations."""
    path = folder / "boundaries.json"
    manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    sites = {}
    for site in manifest.get("sites", []):
        key = site["name"], site["location"]
        expected = site.get("expected")
        if key in sites or not all(key) or site["kind"] not in KINDS:
            raise ValueError(("Invalid or duplicate site", key))
        if expected is not None and (type(expected) is not int or expected < 0):
            raise ValueError(("Invalid expected count", key))
        sites[key] = site

    groups = defaultdict(list)
    parents = {event["parent_id"] for event in events if event["parent_id"]}
    for event in events:
        groups[event["name"], event["location"]].append(event)
    coverage = []
    for key in sorted(sites.keys() | groups.keys()):
        site, items = sites.get(key, {}), groups[key]
        kind = site.get("kind", "UNATTRIBUTED")
        expected, reason = site.get("expected"), site.get("reason", "")
        issues = []
        if not site:
            issues.append("unlisted")
        elif not str(reason or "").strip():
            issues.append("missing_evidence")
        if expected is None:
            issues.append("unknown_count")
        elif expected != len(items):
            issues.append("count_mismatch")
        if items and kind in {"COMPOSITE", "UNATTRIBUTED"}:
            issues.append("needs_breakdown")
        if kind == "ATOMIC" and any(x["id"] in parents for x in items):
            issues.append("has_children")
        if kind == "SCOPE" and any(x["id"] not in parents or x["self_ns"] for x in items):
            issues.append("unexplained_scope")
        if kind in LEAVES and any(x["type"] in {"AUTOMATION", "UNATTRIBUTED"} for x in items):
            issues.append("not_a_leaf")
        issue = "|".join(issues)
        for item in items:
            item.update(kind=kind, issue=issue)
        coverage.append(
            dict(
                name=key[0],
                location=key[1],
                kind=kind,
                expected=expected,
                observed=len(items),
                self_ms=ms(sum(x["self_ns"] for x in items)) if items else None,
                issue=issue,
                reason=reason,
            )
        )
    meta["source_reviewed"] = manifest.get("reviewed") is True
    meta["site_count"] = len(coverage)
    meta["gap_sites"] = sum(bool(row["issue"]) for row in coverage)
    meta["ranked_events"] = sum(is_leaf(e) for e in events)
    meta["atom_complete"] = bool(
        meta["source_reviewed"]
        and not meta["gap_sites"]
        and meta["ranked_events"]
        and meta["complete"] is True
        and not meta["uncovered_ms"]
    )
    return coverage


def is_leaf(event):
    return event["kind"] in LEAVES and not event["issue"]


def read(folder):
    meta = json.loads((folder / "epoch.json").read_text(encoding="utf-8"))
    if not meta.get("epoch") or not meta.get("flow") or not meta.get("conditions"):
        raise ValueError("Missing epoch, flow or conditions")
    with (folder / "events.jsonl").open(encoding="utf-8") as log:
        events = [json.loads(line) for line in log if line.strip()]
    meta["uncovered_ms"] = ms(account(events, meta["wall_ns"]))
    meta["wall_ms"] = ms(meta["wall_ns"])
    meta["event_count"] = len(events)
    meta["errors"] = sum(e["status"] != "ok" for e in events)
    meta.setdefault("complete", False)
    return meta, events, reconcile(folder, meta, events)


def differences(meta, hot, prior):
    if not prior:
        return [{"change": "no_baseline"}]
    old, events, _ = read(prior)
    if old["epoch"] == meta["epoch"] or any(old[k] != meta[k] for k in ("flow", "conditions")):
        return [{"change": "incompatible"}]
    if any(m.get("verified") is not True or m["errors"] or not m["atom_complete"] for m in (meta, old)):
        return [{"change": "unverified"}]

    def index(rows):
        return {tuple(r[k] for k in KEY): r for r in rows}

    before, after = index(aggregate(filter(is_leaf, events), KEY)), index(hot)
    rows = [
        {"change": "wall", "previous_ms": old["wall_ms"], "current_ms": meta["wall_ms"], "delta_ms": ms(meta["wall_ns"] - old["wall_ns"])}
    ]
    for key in sorted(before.keys() | after.keys()):
        a, b = before.get(key, {}), after.get(key, {})
        rows.append(
            dict(zip(KEY, key, strict=True))
            | dict(
                change="added" if not a else "removed" if not b else "matched",
                previous_ms=a.get("self_ms"),
                current_ms=b.get("self_ms"),
                delta_ms=round(b.get("self_ms", 0) - a.get("self_ms", 0), 6),
                previous_calls=a.get("calls", 0),
                current_calls=b.get("calls", 0),
                delta_calls=b.get("calls", 0) - a.get("calls", 0),
            )
        )
    return rows


def report(folder, prior=None):
    meta, events, coverage = read(folder)
    leaves = [e for e in events if is_leaf(e)]
    types = aggregate(leaves, ("type",))
    rank = {r["type"]: i for i, r in enumerate(types)}
    hot = aggregate(leaves, KEY)
    if sum(e["self_ns"] for e in events) != sum(e["end_ns"] - e["start_ns"] for e in events if not e["parent_id"]):
        raise ValueError("Self-time accounting failed")
    diff = differences(meta, hot, prior)

    def write(name, fields, items):
        with (folder / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=("epoch", "flow", *fields), extrasaction="ignore")
            writer.writeheader()
            writer.writerows(dict(r, epoch=meta["epoch"], flow=meta["flow"]) for r in items)

    write("timeline", TIMELINE, events)
    write("coverage", ("name", "location", "kind", "expected", "observed", "self_ms", "issue", "reason"), coverage)
    write("type_summary", ("type", *METRICS[:-1]), types)
    write("type_details", (*KEY, *METRICS), sorted(hot, key=lambda r: rank[r["type"]]))
    write("hotspots", (*KEY, *METRICS), hot)
    write("diff", ("change", *KEY, "previous_ms", "current_ms", "delta_ms", "previous_calls", "current_calls", "delta_calls"), diff)
    summary = {
        **meta,
        "leaf_self_ms": ms(sum(e["self_ns"] for e in leaves)),
        "self_sum_ms": ms(sum(e["self_ns"] for e in events)),
        "diff": diff[0]["change"],
        "previous": str(prior.name) if prior else None,
    }
    (folder / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "epoch",
                    "flow",
                    "event_count",
                    "wall_ms",
                    "uncovered_ms",
                    "errors",
                    "atom_complete",
                    "ranked_events",
                    "gap_sites",
                    "diff",
                )
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--previous", type=Path)
    options.add_argument("--prepare", nargs="+", type=Path, metavar="SITES.jsonl")
    args = parser.parse_args()
    if args.prepare:
        prepare(args.folder, args.prepare)
    else:
        report(args.folder, args.previous)
