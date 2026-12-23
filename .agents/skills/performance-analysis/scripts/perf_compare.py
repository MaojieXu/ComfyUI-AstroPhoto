"""Offline evidence checks and paired, single-observation reports."""

import json
from collections import Counter


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def validated(folder):
    validation = read(folder / "validation.json")
    if not all(validation.get(k) is True for k in ("visible", "precision", "database", "source_unchanged")):
        raise ValueError("Failed business validation")
    return validation


def metrics(meta):
    values = {k: meta.get(k) for k in ("wall_ms", "automation_ms", "remaining_ms", "requests")}
    counts = Counter(p["role"] for p in meta["resources"])
    for p in meta["resources"]:
        role = p["role"]
        if counts[role] != 1:
            continue  # No reliable process pairing by PID or summed RSS.
        for field in ("growth", "peak", "net", "cpu_ms", "read", "write", "samples", "max_gap_ms", "tail_gap_ms"):
            values[f"{role}.{field}"] = p.get(field)
    return values


def check_coverage(rows, expanded):
    parents = {r["parent"] for r in rows if r["status"] not in {"automation", "observer", "mixed", "failed", "unavailable"} and r["calls"]}
    if missing := set(expanded) - parents:
        raise ValueError(f"Unverified probe coverage: {sorted(missing)}")


def compare(before, after):
    for name in ("contract.json", "state.json"):
        left, right = (read(f.parent / name) for f in (before, after))
        if name == "contract.json" and left != right:
            raise ValueError("Different contracts")
        if name == "state.json" and any(left[k] != right[k] for k in ("flow", "objective")):
            raise ValueError("Different flows or objectives")
    old, new = (read(f / "epoch.json") for f in (before, after))
    for field in ("platform", "python", "sample_interval_ms"):
        if old.get(field) != new.get(field):
            raise ValueError(f"Different measurement conditions: {field}")
    if ("automation_ms" in old) != ("automation_ms" in new):
        raise ValueError("Different timing boundaries")
    if old.get("conditions") and new.get("conditions") and new["conditions"] != old["conditions"]:
        raise ValueError("Different measurement conditions")
    plans = [read(f / "plan.json")["expanded"] for f in (before, after)]
    if set(plans[0]) != set(plans[1]):
        raise ValueError("Different probe plans")
    results = [validated(f) for f in (before, after)]
    for field in ("shape", "assets", "status", "source_kind", "output_bytes"):
        if results[0].get(field) != results[1].get(field):
            raise ValueError(f"Different output or source: {field}")
    a, b = (read(f / "tree.json") for f in (before, after))

    def boundaries(rows):
        return {r["id"]: r["type"] for r in rows if not r["parent"]}

    if boundaries(a) != boundaries(b):
        raise ValueError("Different top-level boundaries")
    ids = [{r["id"] for r in rows} for rows in (a, b)]
    for rows in (a, b):
        check_coverage(rows, plans[0])
    report = dict(
        baseline=f"{before.parent.name}/{before.name}",
        candidate=f"{after.parent.name}/{after.name}",
        validation=results,
        missing=sorted(ids[0] - ids[1]),
        added=sorted(ids[1] - ids[0]),
        metrics={},
    )
    if not old.get("conditions") or not new.get("conditions"):
        report["limitations"] = "Legacy evidence: runtime conditions only partially recorded."
    lines = [
        f"# {report['baseline']} → {report['candidate']}",
        "",
        "Single observation. Check changed boundaries before attribution. RSS and I/O in bytes.",
        "Validation passed for both runs. See comparison.json for scope.",
        report.get("limitations", ""),
        "",
        "|Metric|Before|After|Delta|Delta %|",
        "|---|---:|---:|---:|---:|",
    ]
    x, y = metrics(old), metrics(new)
    for key in dict.fromkeys([*x, *y]):
        u, v = x.get(key), y.get(key)
        delta = v - u if u is not None and v is not None else None
        percent = 100 * delta / u if delta is not None and u > 0 and not key.endswith(".net") else None
        values = dict(before=u, after=v, delta=delta, percent=percent)
        report["metrics"][key] = values
        cells = ["N/A" if n is None else str(round(n, 3)) for n in values.values()]
        lines.append("|" + key + "|" + "|".join(cells) + "|")
    for key in ("missing", "added"):
        lines.append(f"\n{key}: {', '.join(report[key]) or 'none'}")
    save(after / "comparison.json", report)
    (after / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    return report
