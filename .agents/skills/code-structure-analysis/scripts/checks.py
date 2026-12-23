"""Evaluate source budgets and isolate edits from unchanged historical findings."""

import re
from collections import defaultdict

from roles import RULES


def changed(symbols, previous):
    """Match identical bodies by qualified name, independent of callback position."""

    def key(symbol):
        """Remove the source offsets embedded in anonymous labels."""
        name = re.sub(r"<(callback|lambda)@[^>]+>", r"<\1>", symbol["name"])
        return name, symbol.get("digest"), symbol.get("role"), symbol.get("named_children")

    remaining = defaultdict(list)
    for s in reversed(previous):
        if s.get("digest"):
            remaining[key(s)].append(s)
    for s in symbols:
        matches = remaining[key(s)]
        yield s, matches.pop() if matches else None


def finding(metric, value, level, symbol=None, limit=None):
    """Attach the owning symbol and the crossed threshold for independent review."""
    label = f"{symbol['name']}@{symbol['start']} " if symbol else ""
    return dict(subject=label + metric, metric=metric, value=value, level=level, limit=limit)


def exceeds(metric, value, limits, symbol=None):
    """Apply strict upper bounds. Equality is within the lower severity band."""
    recommended, maximum = limits[-2:]
    if value > maximum:
        yield finding(metric, value, 2, symbol, maximum)
    elif value > recommended:
        yield finding(metric, value, 1, symbol, recommended)


def function_checks(f):
    """Check each action directly without transferring its cost to the container."""
    role = f["role"]
    if role == "suite":
        return
    yield from exceeds("self_length", f["self_length"], RULES["functions"][role], f)
    if role == "container":
        yield from exceeds("length", f["length"], RULES["container_span"], f)
    for metric in ("depth", "params", "fanout"):
        yield from exceeds(metric, f[metric], RULES["complexity"][metric], f)
    key = "container_children" if role == "container" else "children"
    yield from exceeds(key, f["named_children"], RULES["complexity"][key], f)
    if f["requires_doc"] and not f.get("doc"):
        yield finding("function_doc", 0, 0, f)
    if role not in {"test", "probe", "registration"} and not f["anonymous"] and not f["depth"] and not f["children"]:
        if f["length"] <= RULES["short"]["function_at_most"] and f["call_sites"] == f["fanout"] == 1:
            yield finding("short_function", f["length"], 1, f, RULES["short"]["function_at_most"])


def short_file(row):
    """Flag isolated small units, leaving unresolved consumers for manual verification."""
    if row["kind"] not in {"business", "web", "host", "composable", "workflow", "adapter"}:
        return False
    if row["physical_lines"] >= RULES["short"]["file_below"] or len(row["consumers"]) > RULES["short"]["max_consumers"]:
        return False
    main = sum(not f["anonymous"] and not f["parent"] and "." not in f["name"] for f in row["functions"])
    return main + row.get("class_count", 0) == 1


def file_changed(row, old, delta):
    """Detect replacement of a whole module even if the only visible edits are inside declarations."""
    if delta > 0 or row["kind"] != old.get("kind") or row.get("top_digest") != old.get("top_digest"):
        return True
    previous = old.get("functions") or old.get("classes", [])
    current = row.get("functions") or row.get("classes", [])
    return bool(previous or current) and not any(match for _, match in changed(current, previous))


def checks(row, delta, old):
    """Keep file-level and declaration-level obligations independent."""
    kind = row["kind"]
    if kind not in RULES["files"]:
        return
    if file_changed(row, old, delta):
        yield from exceeds("physical_lines", row["physical_lines"], RULES["files"][kind])
    if short_file(row):
        yield finding("short_file", row["physical_lines"], 1, limit=RULES["short"]["file_below"])
    yield from exceeds("growth_lines", delta, RULES["growth"])
    for block, size in row.get("blocks", {}).items():
        if size > old.get("blocks", {}).get(block, 0) or row.get("block_digests", {}).get(block) != old.get("block_digests", {}).get(block):
            yield from exceeds(f"vue_{block}", size, RULES["vue"][block])
    if not row.get("file_doc") and (not old or old.get("file_doc") or "file_doc" not in old):
        yield finding("file_doc", 0, 0)
    for cls, previous in changed(row.get("classes", []), old.get("classes", [])):
        if previous is None and not cls.get("doc"):
            yield finding("class_doc", 0, 0, cls)
    for f, previous in changed(row["functions"], old.get("functions", [])):
        if previous is None:
            yield from function_checks(f)
        elif f["role"] == "container" and f["length"] > previous["length"]:
            yield from exceeds("length", f["length"], RULES["container_span"], f)


def rank(row, delta, old=None):
    """Keep structural findings above documentation backlog in the same file."""
    return sorted(checks(row, delta, old or {}), key=lambda v: (-v["level"], -v["value"], v["subject"]))


def required(findings):
    """Require resolution or a documented exception for hard limits and missing docs."""
    return any(v["level"] == 0 or (v["level"] == 2 and v["metric"] != "growth_lines") for v in findings)
