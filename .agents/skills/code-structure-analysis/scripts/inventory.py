"""Collect live source structure with non-line AST metrics."""

import json
import subprocess
from collections import defaultdict
from pathlib import Path

import python_ast

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
WEB = {".ts", ".mts", ".js", ".mjs", ".vue"}
SOURCE_SUFFIXES = WEB | {".py"}


def git(*args):
    """Query the active working tree without loading application code."""
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf8")


def sources():
    """Yield tracked and unignored source files inside the repository root."""
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    for name in sorted(set(names)):
        path = ROOT / name
        if path.suffix not in SOURCE_SUFFIXES or name.startswith(("js/", ".artifact/", ".agents/notes/")):
            continue
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT):
            yield name, path


def measure(row):
    """Count lexical children and direct resolved calls for structural analysis."""
    groups = defaultdict(list)
    for function in row["functions"]:
        groups[function["parent"]].append(function)
    for function in row["functions"]:
        children = groups.get(function["id"], [])
        function.update(
            children=len(children),
            named_children=sum(not child["anonymous"] for child in children),
            fanout=len({call["target"] for call in function["calls"] if "target" in call}),
            call_sites=len(function["calls"]),
        )
    row.update(
        function_count=len(row["functions"]),
        nested_function_count=sum(bool(function["parent"]) for function in row["functions"]),
        max_params=max((function["params"] for function in row["functions"]), default=0),
        max_nesting_depth=max((function["depth"] for function in row["functions"]), default=0),
        max_children=max((function["children"] for function in row["functions"]), default=0),
        max_fanout=max((function["fanout"] for function in row["functions"]), default=0),
    )


def collect():
    """Parse source files into live symbol, call and complexity data."""
    rows, web = {}, {}
    for name, path in sources():
        raw = path.read_bytes()
        row = rows[name] = dict(language=path.suffix[1:], functions=[], top=[], classes=[], class_count=0)
        try:
            source = raw.decode("utf-8-sig")
            if path.suffix == ".py":
                row.update(python_ast.analyze(name, source))
            elif path.suffix in WEB:
                web[name] = source
        except (SyntaxError, UnicodeError, ValueError) as error:
            row["error"] = str(error)
    if web:
        for name, data in analyze_web(web).items():
            rows[name].update(data)
    python_ast.resolve(rows)
    for row in rows.values():
        measure(row)
    return rows


def analyze_web(web):
    """Send only workspace source text to the installed TypeScript and Vue parsers."""
    result = subprocess.run(
        ["node", str(HERE / "typescript.mjs")],
        input=json.dumps(web),
        stdout=subprocess.PIPE,
        encoding="utf8",
        cwd=ROOT,
        check=True,
    )
    return json.loads(result.stdout)


def errors(rows):
    """Return syntax failures keyed by repository-relative path."""
    return {name: row["error"] for name, row in rows.items() if "error" in row}
