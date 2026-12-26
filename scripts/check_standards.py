"""Check layered Python names and documentation, including untracked files."""

import argparse
import ast
import json
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.standards.diagnostics import Diagnostic
from scripts.standards.docstrings import check_docstrings
from scripts.standards.source import inspect_python_source

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("src/astrophoto", "src/astrophoto_software", "tests", "__init__.py")
RULES = {
    "NAM": range(1, 44),
    "DOC": (*range(1, 11), 15),
    "ENG": (1,),
    "SEM": range(1, 5),
    "UNT": (1,),
    "DBN": range(1, 6),
    "TYP": range(1, 4),
    "ARR": (1, 2),
    "API": range(1, 5),
}


def python_sources(root, paths):
    """Use the same source scope in local and CI runs."""
    selected = set()
    for value in paths or SOURCES:
        path = (root / value).resolve()
        if not path.is_relative_to(root) or not path.exists():
            raise ValueError(f"Missing or outside workspace: {value}")
        for item in [path] if path.is_file() else path.rglob("*.py"):
            relative = item.relative_to(root)
            if item.suffix == ".py" and "__pycache__" not in relative.parts and not item.is_symlink():
                selected.add(relative.as_posix())
    if not selected:
        raise ValueError("No Python sources selected")
    return sorted(selected)


def inspect_sources(root, paths):
    """Parse each module once and dispatch independent checks."""
    for path in paths:
        try:
            tree = ast.parse((root / path).read_text(encoding="utf-8-sig"), filename=path)
        except SyntaxError as error:
            yield Diagnostic(path, error.lineno or 1, "ENG001", "<module>", error.msg)
            continue
        yield from inspect_python_source(path, tree)
        yield from check_docstrings(path, tree)


def module_counts(paths, results):
    """Count selected files and diagnostics by source module or test suite."""
    modules = {}
    owners = {}
    for path in paths:
        parts = path.split("/")
        owner = "/".join(parts[: 3 if parts[0] == "src" else 2])
        owners[path] = modules.setdefault(owner, Counter())
        owners[path]["files"] += 1
    for finding in results:
        owners[finding.path][finding.rule[:3]] += 1
    return modules


def main(argv=None):
    """Return zero only for successful checks with no findings."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", action="append", type=Path)
    parser.add_argument("--rule", help="Rule family or exact rule ID")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--summary", action="store_true", help="Only show totals by rule and evidence")
    parser.add_argument("--list-files", action="store_true", help="List every selected source, including files without diagnostics")
    args = parser.parse_args(argv)
    if (
        args.rule
        and args.rule not in RULES
        and args.rule not in {f"{family}{number:03}" for family, numbers in RULES.items() for number in numbers}
    ):
        parser.error("Unknown rule family")
    if args.list_files and (args.rule or args.summary):
        parser.error("--list-files accepts only --path and --format")
    try:
        paths = python_sources(ROOT, args.path)
        if args.list_files:
            print(json.dumps(paths) if args.format == "json" else "\n".join(paths))
            return 0
        findings = inspect_sources(ROOT, paths)
        results = sorted(
            (v for v in findings if not args.rule or v.rule.startswith((args.rule, "ENG"))),
            key=lambda v: (v.path, v.line, v.rule, v.symbol),
        )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    totals = dict(sorted(Counter(f"{v.rule}/{v.evidence}" for v in results).items()))
    if args.format == "json":
        report = {"files": len(paths), "counts": totals, "violations": len(results)}
        if args.summary:
            report["modules"] = module_counts(paths, results)
        else:
            report["errors"] = [asdict(v) for v in results]
        print(json.dumps(report))
    else:
        if not args.summary:
            for result in results:
                print(result)
        if totals:
            print(" ".join(f"{key}={count}" for key, count in totals.items()))
        print(f"{len(paths)} Python files, {len(results)} violations")
    return int(bool(results))


if __name__ == "__main__":
    raise SystemExit(main())
