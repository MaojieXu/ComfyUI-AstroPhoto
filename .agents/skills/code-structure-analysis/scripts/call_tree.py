"""Render call relationships and non-line AST metrics without writing reports."""

import argparse
import json
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import inventory


def graph(files):
    """Index function definitions and module-level calls, including template sites."""
    nodes, children = {}, defaultdict(list)
    for path, row in files.items():
        for function in row["functions"]:
            nodes[function["id"]] = dict(function, path=path)
            children[function["parent"]].append(function["id"])
        if row.get("top"):
            key = path + ":<module>"
            nodes[key] = dict(
                id=key,
                path=path,
                name="<module/template>",
                start=0,
                end=-1,
                calls=row["top"],
                module=True,
            )
    return nodes, children


def adjacency(nodes, children, mode, direction):
    """Build only the requested orientation and keep original call locations."""
    links = defaultdict(lambda: defaultdict(list))
    for key, function in nodes.items():
        if mode == "definition":
            for target in children[key]:
                links[key][target].append(nodes[target]["start"])
            continue
        for call in function["calls"]:
            dest = call.get("target")
            if not dest or (mode == "file" and nodes[dest]["path"] != function["path"]):
                continue
            source, target = (key, dest) if direction == "down" else (dest, key)
            links[source][target].append(call["line"])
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


def boundaries(function, nodes, mode, kinds, details):
    """Fold library calls without hiding unresolved or out-of-scope sites."""
    groups = Counter()
    for call in function["calls"]:
        kind = call["kind"]
        kinds[kind] += 1
        dest = call.get("target")
        if dest:
            if mode == "file" and nodes[dest]["path"] != function["path"]:
                groups[f"{call['name']} [{nodes[dest]['path']}]"] += 1
        elif details or kind == "unresolved":
            groups[f"L{call['line']} {call['name']} [{kind}]"] += 1
        else:
            groups[f"[{kind}]"] += 1
    return [label + (f" x{count}" if count > 1 else "") for label, count in groups.items()]


def label(function, indent, sites):
    """Format one symbol with non-line complexity metrics and call locations."""
    if function.get("module"):
        text = f"{indent}{function['path']} <module/template>"
    else:
        text = (
            f"{indent}{function['path']}:{function['start']}-{function['end']} -> {function['name']} "
            f"params={function['params']} depth={function['depth']} children={function['children']} "
            f"named={function['named_children']} fanout={function['fanout']} calls={function['call_sites']}"
        )
    if sites:
        text += f" x{len(sites)} L" + ",".join(map(str, sites))
    return text


def tree(nodes, children, roots, mode, direction="down", details=False):
    """Render one call direction and return its reachable symbols."""
    if direction not in {"down", "up"}:
        raise ValueError("tree direction must be down or up")
    links = adjacency(nodes, children, mode, direction)
    seen, active = set(), set()
    kinds, output = Counter(), []
    stack = [(key, 0, None) for key, _ in reversed(roots)]
    while stack:
        key, depth, sites = stack.pop()
        if depth < 0:
            active.remove(key)
            continue
        function = nodes[key]
        indent = "  " * depth
        text = label(function, indent, sites)
        if key in seen:
            output.append(text + (" [cycle]" if key in active else " [reference]"))
            continue
        output.append(text)
        if not function.get("module") and function.get("doc"):
            output.append(indent + "  doc: " + function["doc"])
        seen.add(key)
        active.add(key)
        stack.append((key, -1, None))
        if mode != "definition" and direction == "down":
            output.extend(indent + "  " + line for line in boundaries(function, nodes, mode, kinds, details))
        for target, positions in reversed(list(links[key].items())):
            if direction == "up":
                kinds["project"] += len(positions)
            stack.append((target, depth + 1, positions))
    return dict(
        reached=seen,
        functions=sum(not nodes[key].get("module") for key in seen),
        calls=dict(kinds),
        resolved=kinds["project"],
        sites=sum(kinds.values()),
        lines=output,
    )


def codegraph(function, direction):
    """Keep index hints separate from verified static AST results."""
    operation = "callers" if direction == "up" else "callees"
    executable = shutil.which("codegraph")
    if not executable or not (inventory.ROOT / ".codegraph").is_dir():
        return "CodeGraph unavailable"
    name = function["name"].split(".")[-1]
    try:
        result = subprocess.check_output(
            [executable, operation, name, "-f", function["path"], "-l", "100", "--json"],
            cwd=inventory.ROOT,
            timeout=20,
        )
        for entry in json.loads(result)["definitions"]:
            definition = entry["definition"]
            if definition["filePath"] == function["path"] and definition["startLine"] == function["start"] and definition["name"] == name:
                return [f"{value['filePath']}:{value['startLine']} {value['name']}" for value in entry[operation]]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return "CodeGraph query failed"
    return "No matching indexed definition"


def assessment(function):
    """Produce non-line metrics, AST block counts and review questions."""
    blocks = Counter(block[0] for block in function.get("blocks", []))
    repeated = Counter(call["name"] for call in function["calls"] if call["name"] != "<dynamic>")
    block_text = ", ".join(f"{name} x{count}" for name, count in sorted(blocks.items())) or "none"
    return [
        f"Metrics: params={function['params']} depth={function['depth']} children={function['children']} "
        f"named={function['named_children']} fanout={function['fanout']} calls={function['call_sites']}",
        f"AST blocks (outer statements): {block_text}",
        "Repeated names (inspect operands): " + str({name: count for name, count in repeated.items() if count > 1}),
        "Review: consumers and intent / removal impact / replacement / merge / duplicate checks / protective boundaries",
    ]


def references(files, selected):
    """List keyword references as review hints, never as executed edges."""
    return [
        f"Reference only: {path}:{ref['line']} {ref['keyword']}={ref['name']}"
        for path, row in files.items()
        for ref in row.get("references", [])
        if ref["target"] in selected
    ]


def arguments():
    """Validate command options before reading repository sources."""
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
    """Analyze current sources on demand and print the requested direction."""
    parser, args = arguments()
    files = inventory.collect()
    failures = inventory.errors(files)
    if failures:
        parser.error("Resolve source parse failures first: " + json.dumps(failures, ensure_ascii=False))
    nodes, children = graph(files)
    path = args.file.resolve().relative_to(inventory.ROOT).as_posix() if args.file else None
    if path and path not in files:
        parser.error("File absent from source set")
    selected = [
        function
        for function in nodes.values()
        if (not path or function["path"] == path)
        and not function.get("module")
        and (not args.function or args.function in (function["name"], function["id"]))
    ]
    if args.function and len(selected) != 1:
        parser.error("Select one unique name or id: " + str([function["id"] for function in selected[:10]]))
    if not args.function and (not path or args.codegraph):
        parser.error("Specify a file or --function. CodeGraph requires a function.")
    path = path or selected[0]["path"]
    roots = [(function["id"], 1) for function in selected if args.function or args.mode != "definition" or not function["parent"]]
    if not args.function and args.mode != "definition" and path + ":<module>" in nodes:
        roots.insert(0, (path + ":<module>", 1))
    output = [f"{path} mode={args.mode}"]
    union = set()
    for direction in ["down", "up"] if args.direction == "both" else [args.direction]:
        result = tree(nodes, children, roots, args.mode, direction, args.details)
        reached = result.pop("reached")
        union.update(reached)
        section = [direction, *result.pop("lines"), json.dumps(result)]
        if direction == "up":
            scoped = files if args.mode == "project" else {path: files[path]}
            section.extend(references(scoped, reached))
        if args.codegraph:
            section.append("Index hints only: " + json.dumps(codegraph(selected[0], direction)))
        output.extend(section)
    output.append(f"Union functions={sum(not nodes[key].get('module') for key in union)}")
    if args.function:
        output.extend(assessment(selected[0]))
    print("\n".join(output))


if __name__ == "__main__":
    main()
