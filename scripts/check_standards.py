"""Check layered Python names and documentation, including untracked files."""

import argparse
import ast
import json
import sys
from dataclasses import asdict
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.standards.baseline import read_legacy_signatures, remaining_findings
from scripts.standards.diagnostics import Diagnostic
from scripts.standards.docstrings import check_docstrings
from scripts.standards.source import inspect_python_source

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("src/astrophoto", "src/astrophoto_software", "tests", "__init__.py")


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


def main(argv=None):
    """Return zero only for successful checks with no unapproved findings."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", action="append", type=Path)
    parser.add_argument("--rule", help="Rule family or exact rule ID")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--include-legacy", action="store_true")
    args = parser.parse_args(argv)
    if args.rule and args.rule not in {
        "NAM",
        "DOC",
        "ENG",
        "ENG001",
        *(f"DOC{i:03}" for i in range(1, 9)),
        *(f"NAM{i:03}" for i in range(1, 44)),
    }:
        parser.error("Unknown rule family")
    try:
        paths = python_sources(ROOT, args.path)
        findings = inspect_sources(ROOT, paths)
        if not args.include_legacy:
            findings = remaining_findings(findings, read_legacy_signatures(ROOT))
        results = [v for v in findings if not args.rule or v.rule.startswith((args.rule, "ENG"))]
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.format == "json":
        print(json.dumps({"files": len(paths), "errors": [asdict(v) for v in results]}))
    else:
        for result in results:
            print(result)
        print(f"{len(paths)} Python files, {len(results)} violations")
    return int(bool(results))


if __name__ == "__main__":
    raise SystemExit(main())
