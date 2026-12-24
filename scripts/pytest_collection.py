"""Detect real workload tests selected by the repository's default pytest command."""

import ast
import fnmatch
import shlex
import tomllib
from pathlib import Path

WORKLOAD_MARKERS = frozenset({"e2e", "live", "performance", "stress"})
OFFLINE_MARKERS = frozenset({"offline", "unit"})
WORKLOAD_DIRECTORIES = frozenset({"e2e", "performance"})
DEFAULT_PYTHON_FILES = ("test_*.py", "*_test.py")
DEFAULT_NORECURSEDIRS = (".git", "__pycache__", ".pytest_cache", "build", "dist", "node_modules", "venv", ".venv")


def _path_under(path: str, prefix: str) -> bool:
    """Return whether a relative path is the prefix directory or below it."""
    prefix = prefix.replace("\\", "/").removeprefix("./").rstrip("/") or "."
    return prefix == "." or path == prefix or path.startswith(prefix + "/")


def _option_list(value: object, fallback: tuple[str, ...]) -> tuple[str, ...]:
    """Normalize an ini_options value that may be a string or an array."""
    if isinstance(value, str):
        return tuple(value.split())
    return tuple(value) if isinstance(value, list) and all(isinstance(item, str) for item in value) else fallback


def load_pytest_config(root: Path) -> dict[str, object]:
    """Read default pytest collection, ignore and marker options from pyproject.toml."""
    path = root / "pyproject.toml"
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    options = data.get("tool", {}).get("pytest", {}).get("ini_options", {})
    if not isinstance(options, dict):
        options = {}
    config: dict[str, object] = {
        "testpaths": _option_list(options.get("testpaths"), (".",)),
        "python_files": _option_list(options.get("python_files"), DEFAULT_PYTHON_FILES),
        "norecursedirs": _option_list(options.get("norecursedirs"), DEFAULT_NORECURSEDIRS),
        **_parse_collection_options(str(options.get("addopts", ""))),
    }
    return config


def _parse_collection_options(addopts: str) -> dict[str, object]:
    """Parse both assignment and separate-value forms of pytest selection flags."""
    filters: dict[str, list[str]] = {"--ignore": [], "--ignore-glob": []}
    markexpr = None
    tokens = iter(shlex.split(addopts))
    for token in tokens:
        key, separator, value = token.partition("=")
        if key not in filters and key not in {"-m", "--markexpr"}:
            continue
        if not separator:
            value = next(tokens, None)
            if value is None:
                break
        if key in filters:
            filters[key].append(value)
        else:
            markexpr = value
    return {"ignores": tuple(filters["--ignore"]), "ignore_globs": tuple(filters["--ignore-glob"]), "markexpr": markexpr}


def _collected_by_default(rel: str, config: dict[str, object]) -> bool:
    """Return whether pytest's configured default invocation would select a file."""
    parts = rel.split("/")
    return (
        any(_path_under(rel, path) for path in config["testpaths"])
        and not any(fnmatch.fnmatchcase(part, pattern) for part in parts[:-1] for pattern in config["norecursedirs"])
        and any(fnmatch.fnmatchcase(parts[-1], pattern) for pattern in config["python_files"])
        and not any(_path_under(rel, item) or fnmatch.fnmatchcase(rel, item) for item in config["ignores"])
        and not any(fnmatch.fnmatchcase(rel, pattern) for pattern in config["ignore_globs"])
    )


def _markers(expression: ast.expr) -> frozenset[str]:
    """Extract pytest marker names from one expression or a marker list."""
    if isinstance(expression, (ast.List, ast.Tuple, ast.Set)):
        return frozenset().union(*(_markers(item) for item in expression.elts))
    node = expression.func if isinstance(expression, ast.Call) else expression
    if isinstance(node, ast.Attribute):
        owner = node.value
        is_mark = (isinstance(owner, ast.Name) and owner.id == "mark") or (isinstance(owner, ast.Attribute) and owner.attr == "mark")
        if is_mark:
            return frozenset({node.attr})
    return frozenset()


def _module_markers(tree: ast.Module) -> frozenset[str]:
    """Collect markers assigned to the conventional module-level pytestmark."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(target, ast.Name) and target.id == "pytestmark" for target in targets):
                names.update(_markers(node.value) if node.value else ())
    return frozenset(names)


def _first_test_line(tree: ast.Module) -> int:
    """Return the first test function line, or line 1 when none exists."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            return node.lineno
    return 1


def _eval_marker(node: ast.expr, active: frozenset[str]) -> bool:
    """Evaluate the boolean subset of pytest marker expressions."""
    if isinstance(node, ast.Name):
        return node.id in active
    if isinstance(node, ast.Constant) and isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _eval_marker(node.operand, active)
    if isinstance(node, ast.BoolOp):
        values = [_eval_marker(value, active) for value in node.values]
        if isinstance(node.op, ast.And):
            return all(values)
        if isinstance(node.op, ast.Or):
            return any(values)
    raise ValueError("unsupported pytest marker expression")


def _markexpr_excludes(expression: object, markers: frozenset[str]) -> bool:
    """Return whether the configured default marker expression excludes active markers."""
    return isinstance(expression, str) and not _eval_marker(ast.parse(expression, mode="eval").body, markers)


def find_default_workload(rel: str, tree: ast.Module, config: dict[str, object]) -> int | None:
    """Apply TEST004 using explicit workload paths and markers without guessing test behavior."""
    if not _collected_by_default(rel, config):
        return None
    module = _module_markers(tree)
    markexpr = config["markexpr"]
    in_workload_directory = any(part in WORKLOAD_DIRECTORIES for part in rel.split("/")[:-1])
    whole_file_offline = bool(module & OFFLINE_MARKERS) and not bool(module & WORKLOAD_MARKERS)
    if in_workload_directory and not whole_file_offline and not (module & WORKLOAD_MARKERS and _markexpr_excludes(markexpr, module)):
        return _first_test_line(tree)
    if module & WORKLOAD_MARKERS and not _markexpr_excludes(markexpr, module):
        return _first_test_line(tree)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            markers = module | frozenset().union(*(_markers(item) for item in node.decorator_list))
            if markers & WORKLOAD_MARKERS and not _markexpr_excludes(markexpr, markers):
                return node.lineno
    return None
