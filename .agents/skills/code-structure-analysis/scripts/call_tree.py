"""Render exact source spans and conservative static edges."""

import argparse
import json
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from inventory import OUT, ROOT, read, save, verify


def graph(files):
    """Index function definitions and module-level calls, including template sites."""
    nodes, children = {}, defaultdict(list)
    for path, row in files.items():
        for f in row["functions"]:
            nodes[f["id"]] = dict(f, path=path)
            children[f["parent"]].append(f["id"])
        if row["top"]:
            key = path + ":<module>"
            nodes[key] = dict(id=key, path=path, name="<module/template>", start=0, end=-1, length=0, self_length=0, calls=row["top"])
    return nodes, children


def adjacency(nodes, children, mode, direction):
    """Build only the requested orientation and keep original call locations."""
    links = defaultdict(lambda: defaultdict(list))
    for key, f in nodes.items():
        if mode == "definition":
            for target in children[key]:
                links[key][target].append(nodes[target]["start"])
            continue
        for c in f["calls"]:
            dest = c.get("target")
            if not dest or (mode == "file" and nodes[dest]["path"] != f["path"]):
                continue
            source, target = (key, dest) if direction == "down" else (dest, key)
            links[source][target].append(c["line"])
    return links


def closure(links, roots):
    """Collect each reachable symbol once even across cycles."""
    todo = list(roots)
    seen = set()
    while todo:
        key = todo.pop()
        if key not in seen:
            seen.add(key)
            todo.extend(links.get(key, {}))
    return seen


def length(nodes, keys):
    """Merge physical source ranges independently in each file."""
    spans = defaultdict(set)
    for key in keys:
        f = nodes[key]
        spans[f["path"]].update(range(f["start"], f["end"] + 1))
    return sum(map(len, spans.values()))


def boundaries(f, nodes, mode, kinds, details):
    """Fold library calls without hiding unresolved or out-of-scope sites."""
    groups = Counter()
    for c in f["calls"]:
        kind = c["kind"]
        kinds[kind] += 1
        dest = c.get("target")
        if dest:
            if mode == "file" and nodes[dest]["path"] != f["path"]:
                groups[f"{c['name']} [{nodes[dest]['path']}]"] += 1
        elif details or kind == "unresolved":
            groups[f"L{c['line']} {c['name']} [{kind}]"] += 1
        else:
            groups[f"[{kind}]"] += 1
    return [label + (f" x{n}" if n > 1 else "") for label, n in groups.items()]


def tree(nodes, children, roots, mode, direction="down", details=False):
    """Render one direction. Each node total is independent of display order."""
    links = adjacency(nodes, children, mode, direction)
    seen, active = set(), set()
    kinds, output, totals = Counter(), [], {}
    stack = [(key, 0, None) for key, _ in reversed(roots)]
    while stack:
        key, depth, sites = stack.pop()
        if depth < 0:
            active.remove(key)
            continue
        f = nodes[key]
        indent = "  " * depth
        if key not in totals:
            totals[key] = length(nodes, closure(links, [key]))
        label = (
            f"{indent}{f['path']}:{f['start']}-{f['end']} -> {f['name']} length={f['length']} self={f['self_length']} total={totals[key]}"
        )
        if not f["length"]:
            label = f"{indent}{f['path']} <module/template> total={totals[key]}"
        if sites:
            label += f" x{len(sites)} L" + ",".join(map(str, sites))
        if key in seen:
            output.append(label + (" [cycle]" if key in active else " [reference]"))
            continue
        output.append(label)
        if f["length"]:
            output.append(indent + "  doc: " + (f.get("doc") or "[missing]"))
        seen.add(key)
        active.add(key)
        stack.append((key, -1, None))
        if mode != "definition" and direction == "down":
            output.extend(indent + "  " + line for line in boundaries(f, nodes, mode, kinds, details))
        for target, positions in reversed(list(links[key].items())):
            if direction == "up":
                kinds["project"] += len(positions)
            stack.append((target, depth + 1, positions))
    return dict(
        reachable_length=length(nodes, seen),
        functions=sum(bool(nodes[k]["length"]) for k in seen),
        calls=dict(kinds),
        resolved=kinds["project"],
        sites=sum(kinds.values()),
        lines=output,
        totals=totals,
    )


def codegraph(f, direction):
    """Keep index hints separate from verified AST totals."""
    operation = "callers" if direction == "up" else "callees"
    exe = shutil.which("codegraph")
    if not exe or not (ROOT / ".codegraph").is_dir():
        return "CodeGraph unavailable"
    name = f["name"].split(".")[-1]
    try:
        result = subprocess.check_output([exe, operation, name, "-f", f["path"], "-l", "100", "--json"], cwd=ROOT, timeout=20)
        for entry in json.loads(result)["definitions"]:
            d = entry["definition"]
            if d["filePath"] == f["path"] and d["startLine"] == f["start"] and d["name"] == name:
                return [f"{v['filePath']}:{v['startLine']} {v['name']}" for v in entry[operation]]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return "CodeGraph query failed"
    return "No matching indexed definition"


def assessment(f):
    """Produce evidence and questions for a source-based necessity decision."""
    lines = ["Blocks (outer statements; overlapping lines are not additive)"]
    for kind, start, end in f["blocks"]:
        names = [c["name"] for c in f["calls"] if start <= c["line"] <= end]
        lines.append(f"  L{start}-{end} {kind} length={end - start + 1} " + ", ".join(names))
    repeats = Counter(c["name"] for c in f["calls"] if c["name"] != "<dynamic>")
    lines.append("Repeated names (inspect operands): " + str({k: n for k, n in repeats.items() if n > 1}))
    lines.append("Review: consumers and intent / removal impact / replacement / merge / duplicate checks / protective boundaries")
    return lines


def references(files, selected):
    """List keyword references as review hints, never as executed edges."""
    return [
        f"Reference only: {path}:{ref['line']} {ref['keyword']}={ref['name']}"
        for path, row in files.items()
        for ref in row.get("references", [])
        if ref["target"] in selected
    ]


def arguments():
    """Validate command options before opening a snapshot."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, nargs="?")
    parser.add_argument("--function")
    parser.add_argument("--mode", choices=["file", "project", "definition"], default="file")
    parser.add_argument("--direction", choices=["down", "up", "both"], default="down")
    parser.add_argument("--details", action="store_true")
    parser.add_argument("--codegraph", action="store_true")
    args = parser.parse_args()
    if args.mode == "definition" and (args.direction != "down" or args.codegraph):
        parser.error("Definition view has no call direction or index hints")
    return parser, args


def main():
    """Run one scoped analysis and keep separate reports per direction."""
    parser, args = arguments()
    data = read(OUT / "latest.json")
    verify(data)
    if data["errors"]:
        parser.error("Resolve inventory errors first")
    nodes, children = graph(data["files"])
    path = args.file.resolve().relative_to(ROOT).as_posix() if args.file else None
    if path and path not in data["files"]:
        parser.error("File absent from inventory")
    selected = [
        f
        for f in nodes.values()
        if (not path or f["path"] == path) and f["length"] and (not args.function or args.function in (f["name"], f["id"]))
    ]
    if args.function and len(selected) != 1:
        parser.error("Select one unique name or id: " + str([f["id"] for f in selected[:10]]))
    if not args.function and (not path or args.codegraph):
        parser.error("Specify a file or --function. CodeGraph requires a function.")
    path = path or selected[0]["path"]
    roots = [(f["id"], 1) for f in selected if args.function or args.mode != "definition" or not f["parent"]]
    if not args.function and args.mode != "definition" and path + ":<module>" in nodes:
        roots.insert(0, (path + ":<module>", 1))
    header = f"{path} physical={data['files'][path]['physical_lines']} mode={args.mode} snapshot={data['stamp']}"
    output = [header]
    union = set()
    for direction in ["down", "up"] if args.direction == "both" else [args.direction]:
        result = tree(nodes, children, roots, args.mode, direction, args.details)
        totals = result.pop("totals")
        union.update(totals)
        section = [direction, *result.pop("lines"), json.dumps(result)]
        if direction == "up":
            section.extend(references(data["files"] if args.mode == "project" else {path: data["files"][path]}, totals))
        if args.codegraph:
            section.append("Index hints only: " + json.dumps(codegraph(selected[0], direction)))
        output.extend(section)
    output.append(f"Union length={length(nodes, union)}")
    if args.function:
        output.extend(assessment(selected[0]))
    report = "~~~text\n" + "\n".join(output) + "\n~~~\n"
    save(OUT / "reports" / f"call-tree-{args.direction}.md", report)
    save(OUT / "reports/call-tree.md", report)
    print("\n".join(output))


if __name__ == "__main__":
    main()
