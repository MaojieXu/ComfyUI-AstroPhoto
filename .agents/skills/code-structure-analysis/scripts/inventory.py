"""Collect reproducible, local-only source snapshots."""

import argparse
import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import python_ast
from ownership import fingerprint_symbols
from roles import RULES, WEB, annotate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = ROOT / ".artifact/code-structure"
VERSION = 3


def git(*args):
    """Query the active working tree without loading application code."""
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf8")


def read(path):
    """Read a local UTF-8 analysis artifact."""
    return json.loads(path.read_text(encoding="utf8"))


def save(path, data):
    """Publish each artifact only after its contents have been written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(f".{os.getpid()}.tmp")
    temp.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf8")
    temp.replace(path)


def sources():
    """Include tracked and new source files inside the project root."""
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    for name in sorted(set(names)):
        path = ROOT / name
        if path.suffix not in WEB | {".py", ".css", ".md", ".ps1"} or name.startswith(("js/", ".artifact/", ".agents/notes/")):
            continue
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT):
            yield name, path


def verify(data):
    """Reject stale source, rules or parser output before interpreting results."""
    if data["version"] != VERSION or data["rules"] != RULES:
        raise ValueError("Analyzer or rules changed. Refresh inventory.")
    current = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in sources()}
    if current != {k: r["digest"] for k, r in data["files"].items()}:
        raise ValueError("Source changed. Refresh inventory.")


def measure(row):
    """Count lexical children separately from their resolved outgoing calls."""
    groups = {}
    for f in row["functions"]:
        groups.setdefault(f["parent"], []).append(f)
    for f in row["functions"]:
        children = groups.get(f["id"], [])
        length = f["end"] - f["start"] + 1
        f.update(
            length=length,
            children=len(children),
            named_children=sum(not child["anonymous"] for child in children),
            fanout=len({c["target"] for c in f["calls"] if "target" in c}),
            call_sites=len(f["calls"]),
        )
    row.update(
        function_count=len(row["functions"]),
        nested_function_count=sum(bool(f["parent"]) for f in row["functions"]),
        max_function_lines=max((f["length"] for f in row["functions"]), default=0),
        max_nesting_depth=max((f["depth"] for f in row["functions"]), default=0),
    )
    if "comment_lines" in row:
        row["code_lines"] = row["physical_lines"] - row["blank_lines"] - row["comment_lines"] - row["docstring_lines"]


def collect():
    """Parse source and bind project references before assigning roles."""
    rows, web = {}, {}
    for name, path in sources():
        raw = path.read_bytes()
        row = rows[name] = dict(
            language=path.suffix[1:],
            digest=hashlib.sha256(raw).hexdigest(),
            functions=[],
            top=[],
            physical_lines=len(raw.splitlines()),
            blank_lines=0,
        )
        try:
            source = raw.decode("utf-8-sig")
            row["blank_lines"] = sum(not line.strip() for line in source.splitlines())
            if path.suffix == ".py":
                row.update(python_ast.analyze(name, source))
                fingerprint_symbols(row, source)
            elif path.suffix in WEB:
                web[name] = source
        except (SyntaxError, UnicodeError, ValueError) as e:
            row["error"] = str(e)
    if web:
        for name, data in analyze_web(web).items():
            rows[name].update(data)
            fingerprint_symbols(rows[name], web[name])
    python_ast.resolve(rows)
    for row in rows.values():
        measure(row)
    annotate(rows)
    return rows


def analyze_web(web):
    """Send only workspace source text to the installed TypeScript and Vue parsers."""
    result = subprocess.run(
        ["node", str(HERE / "typescript.mjs")], input=json.dumps(web), stdout=subprocess.PIPE, encoding="utf8", cwd=ROOT, check=True
    )
    return json.loads(result.stdout)


def diff(rows, before):
    """Calculate signed line deltas, including added and removed paths."""
    changes = {}
    for name in sorted(rows.keys() | before.keys()):
        a, b = before.get(name, {}), rows.get(name, {})
        if a.get("digest") != b.get("digest"):
            changes[name] = dict(
                status="added" if not a else "deleted" if not b else "modified",
                growth_lines=b.get("physical_lines", 0) - a.get("physical_lines", 0),
            )
    return changes


def report(rows, changes):
    """List each source with its budget, whole span and maximum own length."""
    lines = [
        "# Source inventory",
        "",
        "|File|Role|Lines|Code|Functions|Max span|Max self|Delta|",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, r in sorted(rows.items(), key=lambda pair: -pair[1]["physical_lines"]):
        delta = changes.get(name, {}).get("growth_lines", 0)
        longest = max((f["self_length"] for f in r["functions"]), default=0)
        lines.append(
            f"|{name}|{r['kind']}|{r['physical_lines']}|{r.get('code_lines', '-')}|"
            f"{r['function_count']}|{r['max_function_lines']}|{longest}|{delta:+}|"
        )
    return "\n".join(lines)


def main():
    """Save a timestamped snapshot and optionally anchor Fast to its contents."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", action="store_true", help="Capture the starting working tree for Fast")
    parser.add_argument("--against", type=Path, help="Compare with an existing snapshot")
    args = parser.parse_args()
    latest = OUT / "latest.json"
    previous = args.against or latest
    old = read(previous) if previous.exists() else None
    if args.against and not old:
        parser.error("Unknown snapshot")
    rows = collect()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    changes = diff(rows, old["files"]) if old else {}
    for name, row in rows.items():
        row["growth_lines"] = (
            changes[name]["growth_lines"] if name in changes else (old["files"][name].get("growth_lines", 0) if old else 0)
        )
    errors = {k: v["error"] for k, v in rows.items() if "error" in v}
    data = dict(
        version=VERSION,
        stamp=stamp,
        commit=git("rev-parse", "HEAD").strip(),
        dirty=bool(git("status", "--porcelain")),
        rules=RULES,
        files=rows,
        changes=changes,
        errors=errors,
        previous=old["stamp"] if old else None,
    )
    if not (OUT / "baseline.json").exists():
        save(OUT / "baseline.json", data)
    if args.before:
        save(OUT / "before.json", data)
    save(OUT / "snapshots" / f"{stamp}.json", data)
    save(OUT / "reports/inventory.md", report(rows, changes))
    save(OUT / "reports/changes.json", changes)
    save(latest, data)
    print(stamp, len(rows), "files", len(changes), "changed", len(errors), "errors")
    for lang in sorted({r["language"] for r in rows.values()}):
        group = [r for r in rows.values() if r["language"] == lang]
        print(lang, len(group), sum(r["physical_lines"] for r in group), sum(r["function_count"] for r in group))
    if errors:
        print(errors)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
