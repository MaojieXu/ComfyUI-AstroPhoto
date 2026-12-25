"""Check AstroPhoto architecture and test boundaries with Python's AST."""

from __future__ import annotations

import argparse
import ast
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple

if __package__:
    from .pytest_collection import find_default_workload, load_pytest_config
else:
    from pytest_collection import find_default_workload, load_pytest_config

ROOT = Path(__file__).resolve().parents[1]
UPPER = tuple(f"astrophoto.{name}" for name in "api app database domain host mcp nodes runtime schemas services storage tests".split())
DATABASE_PREFIXES = ("astrophoto.database", "sqlalchemy", "psycopg", "psycopg2", "sqlite3")
PROTOCOL_LAYERS = ("astrophoto.api", "astrophoto.mcp")
SERVICE_FORBIDDEN = (*PROTOCOL_LAYERS, "astrophoto.host")
WINDOWS_ADAPTER = "src/astrophoto/core/filesystem/_windows.py"
WINDOWS_ATTRIBUTES = {"windll", "WinDLL", "winerror", "st_file_attributes", "FILE_ATTRIBUTE_REPARSE_POINT"}


class Violation(NamedTuple):
    """One architecture or test-boundary finding."""

    rule: str
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        """Render the rule, location and correction advice."""
        return f"{self.rule} {self.path}:{self.line}: {self.message}"


def _under(module: str, *prefixes: str) -> bool:
    """Return whether a module is one of the prefixes or descends from one."""
    return any(module == prefix or module.startswith(prefix + ".") for prefix in prefixes)


def _module_names(rel: str) -> tuple[str, str]:
    """Return the dotted module and package names for a source file."""
    parts = rel.removesuffix(".py").removeprefix("src/").split("/")
    is_package = parts[-1] == "__init__"
    module = ".".join(parts[:-1] if is_package else parts)
    return module, module if is_package else ".".join(parts[:-1])


def _forbidden_imports(tree: ast.AST, package: str, forbidden: Callable[[str], bool]) -> list[tuple[int, str]]:
    """Find all imports in a module, including nested scopes, accepted by a predicate."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names if forbidden(alias.name))
        elif isinstance(node, ast.ImportFrom):
            parts = package.split(".") if package and node.level else []
            if node.level:
                if node.level > len(parts) + 1:
                    continue
                parts = parts[: len(parts) - node.level + 1]
            if node.module:
                parts.extend(node.module.split("."))
            base = ".".join(parts)
            if base and forbidden(base):
                found.append((node.lineno, base))
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                target = f"{base}.{alias.name}" if base else alias.name
                if forbidden(target):
                    found.append((node.lineno, target))
                    break
    return sorted(found)


def _is_software_product(path: str) -> bool:
    """Return whether a file is production Software code rather than tooling or registration."""
    parts = path.split("/")
    return parts[:2] == ["src", "astrophoto_software"] and "tests" not in parts[2:] and parts[-1] not in {"bundle.py", "registry.py"}


def _source_matches(rel: str, source: str) -> bool:
    """Return whether a file belongs to a rule's source scope."""
    if source == "portable-core":
        return rel.startswith("src/astrophoto/core/") and rel != WINDOWS_ADAPTER
    if source == "software":
        return _is_software_product(rel)
    if source == "software-nodes":
        return _is_software_product(rel) and rel.split("/")[3:4] == ["nodes"]
    return rel.startswith(source)


_RULES = {
    "ARCH001": ("src/astrophoto/core/", (*UPPER, "astrophoto_software"), "core imports business/host; move contracts into core"),
    "ARCH002": ("src/astrophoto/domain/", PROTOCOL_LAYERS, "domain imports protocol; move values to core/adapters"),
    "ARCH003": ("src/astrophoto/database/repositories/", ("astrophoto.services",), "repository imports service; move logic to services"),
    "ARCH004": ("src/astrophoto/services/", SERVICE_FORBIDDEN, "service imports host/API; inject dependencies"),
    "ARCH005": ("software", DATABASE_PREFIXES, "Software imports database; use injected services or node API"),
    "ARCH006": ("software-nodes", ("astrophoto.host",), "node imports host; declare behavior through public node API"),
    "ARCH007": ("src/astrophoto/nodes/", ("astrophoto_software",), "node framework imports Software; invert registration dependency"),
    "ARCH008": (
        "portable-core",
        ("_winapi", "msvcrt", "winreg", "ntpath", "ctypes.wintypes", "ctypes.windll", "ctypes.WinDLL"),
        f"move Windows access to {WINDOWS_ADAPTER}",
    ),
    "ARCH009": (
        "src/astrophoto/core/config/",
        ("socket", "sqlalchemy", "psycopg", "embedded_postgres", "zarr", "numcodecs"),
        "move driver options and runtime probes to the owning database or storage adapter",
    ),
    "ARCH010": (
        "src/astrophoto/nodes/",
        (
            "astrophoto.api",
            "astrophoto.database",
            "astrophoto.host",
            "astrophoto.mcp",
            "astrophoto.services",
            "astrophoto.storage",
            "astropy",
            "comfy_api",
            "torch",
        ),
        "move runtime, host, storage, Software and external image-library imports out of the public node SDK",
    ),
    "ARCH011": (
        "software",
        (
            "astrophoto.api",
            "astrophoto.app",
            "astrophoto.domain",
            "astrophoto.mcp",
            "astrophoto.runtime",
            "astrophoto.schemas",
            "astrophoto.services",
            "astrophoto.storage",
        ),
        "Software production code must use astrophoto.nodes instead of framework internals",
    ),
    "ARCH012": (
        "src/astrophoto/nodes/",
        ("_winapi", "ctypes", "msvcrt", "ntpath", "winreg"),
        "move platform-specific imports to the owning execution or Software adapter",
    ),
}


def _windows_attributes(tree: ast.AST) -> list[tuple[int, str]]:
    """Recognize direct attribute reads and optional Windows attribute lookups."""
    found = []
    for node in ast.walk(tree):
        name = node.attr if isinstance(node, ast.Attribute) else None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"getattr", "hasattr"}:
            if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
                name = node.args[1].value
        if name in WINDOWS_ATTRIBUTES:
            found.append((node.lineno, name))
    return found


def _architecture_violations(rel: str, tree: ast.AST) -> list[Violation]:
    """Apply dependency and platform rules to one parsed module."""
    _, package = _module_names(rel)
    violations = [
        Violation(code, rel, line, f"{advice} (forbidden import {target!r}).")
        for code, (source, forbidden, advice) in _RULES.items()
        if _source_matches(rel, source)
        for line, target in _forbidden_imports(tree, package, lambda module, p=forbidden: _under(module, *p))
    ]
    if _source_matches(rel, "portable-core"):
        for line, name in _windows_attributes(tree):
            violations.append(Violation("ARCH008", rel, line, f"{_RULES['ARCH008'][2]} ({name})."))
        if rel != "src/astrophoto/core/filesystem/__init__.py":
            for line, target in _forbidden_imports(tree, package, lambda name: name == "astrophoto.core.filesystem._windows"):
                violations.append(Violation("ARCH008", rel, line, f"use filesystem.local_filesystem_driver instead of {target}"))
    return violations


def _is_test_filename(name: str) -> bool:
    """Return whether a filename looks like a pytest module or conftest."""
    return name == "conftest.py" or name.startswith("test_") or name.endswith("_test.py")


def _test_boundary_violations(rel: str, tree: ast.AST) -> list[Violation]:
    """Apply TEST001-TEST003 to one parsed module."""
    module, package = _module_names(rel)
    parts = rel.split("/")

    def other_test(target: str) -> bool:
        """Distinguish sibling test imports from shared support modules."""
        return target != module and "tests" in target.split(".")[:-1] and _is_test_filename(target.rsplit(".", 1)[-1])

    def concrete(target: str) -> bool:
        """Permit the generic registry while excluding software-specific imports."""
        return target.startswith("astrophoto_software.") and target.split(".")[1] != "registry"

    def integration(target: str) -> bool:
        """Recognize integration helpers in either test tree."""
        return bool(re.search(r"(?:^|\.)tests\.integration(?:\.|$)", target))

    checks = (
        (
            "tests" in parts[:-1] or _is_test_filename(parts[-1]),
            other_test,
            "TEST001",
            "test imports another test module; move helpers out",
        ),
        (rel.startswith("tests/"), concrete, "TEST002", "public tests import concrete Software; move case to its tests"),
        (re.search(r"(?:^|/)tests/unit(?:/|$)", rel), integration, "TEST003", "unit tests import integration fixtures; move helpers out"),
    )
    return [
        Violation(code, rel, line, f"{message} ({target!r}).")
        for applies, forbidden, code, message in checks
        if applies
        for line, target in _forbidden_imports(tree, package, forbidden)
    ]


TEST004_MESSAGE = (
    "real workload test is selected by pytest's default collection; move it outside testpaths or use a non-test "
    "filename, or exclude its workload marker in default addopts. Offline probe unit tests may use "
    "pytest.mark.unit/offline."
)


def check_repository(root: Path = ROOT) -> list[Violation]:
    """Check all Python sources and tests below a repository root."""
    root = Path(root).resolve()
    paths = sorted([*root.glob("src/**/*.py"), *root.glob("tests/**/*.py")], key=lambda path: path.relative_to(root).as_posix())
    config = load_pytest_config(root)
    violations: list[Violation] = []
    for path in paths:
        rel = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        violations.extend(_architecture_violations(rel, tree))
        violations.extend(_test_boundary_violations(rel, tree))
        if line := find_default_workload(rel, tree, config):
            violations.append(Violation("TEST004", rel, line, TEST004_MESSAGE))
    return sorted(violations, key=lambda item: (item.path, item.line, item.rule, item.message))


def main(argv: Sequence[str] | None = None) -> int:
    """Run the architecture checker and return a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=ROOT)
    root = parser.parse_args(argv).root.resolve()
    if not root.is_dir():
        parser.error(f"repository root does not exist: {root}")
    violations = check_repository(root)
    for violation in violations:
        print(violation)
    return int(bool(violations))


if __name__ == "__main__":
    raise SystemExit(main())
