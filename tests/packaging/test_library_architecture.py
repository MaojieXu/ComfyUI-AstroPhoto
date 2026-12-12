"""Keep the HTTP, business and transaction boundaries of the two libraries visible."""

import ast
from functools import partial
from importlib.util import resolve_name
import inspect
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
DOMAINS = (ROOT / "src/astrophoto/assets", ROOT / "src/astrophoto/equipment")


def domain_files(pattern="*.py"):
    return (path for domain in DOMAINS for path in domain.rglob(pattern))


def syntax(paths):
    for path in sorted(paths):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Call, ast.Import, ast.ImportFrom)):
                yield path.relative_to(ROOT), node


def imported_names(path, node):
    if isinstance(node, ast.Import):
        return [item.name for item in node.names]
    if isinstance(node, ast.ImportFrom):
        package = ".".join(path.parent.parts)
        module = resolve_name("." * node.level + (node.module or ""), package)
        return [f"{module}.{item.name}" for item in node.names]
    return ()


def test_registered_library_handlers_have_no_database_dependency():
    from astrophoto.api.routes import route_specs

    routes = route_specs(SimpleNamespace(processing_bundle=None))
    paths = set()
    for spec in routes:
        if spec.typed:
            action = spec.action.func if isinstance(spec.action, partial) else spec.action
            paths.add(Path(inspect.getfile(inspect.unwrap(action))).resolve())

    persistence = tuple(
        ".".join(path.relative_to(ROOT).with_suffix("").parts) + "." for path in domain_files()
        if path.stem.rsplit("_", 1)[-1] in {"queries", "writes"}
    )
    violations = []
    for path, node in syntax(paths):
        for name in imported_names(path, node):
            if (name + ".").startswith(("astrophoto.database.", "sqlalchemy.", "sqlite3.", *persistence)):
                violations.append(f"{path}:{node.lineno} imports {name}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "session":
            violations.append(f"{path}:{node.lineno} opens a database session")
    assert not violations, "\n".join(violations)


def test_business_modules_are_independent_of_aiohttp():
    violations = []
    for path, node in syntax(path for path in domain_files() if path.name != "routes.py"):
        for name in imported_names(path, node):
            if (name + ".").startswith("aiohttp."):
                violations.append(f"{path}:{node.lineno} imports {name}")
    assert not violations, "\n".join(violations)


def test_domain_sql_mutations_are_in_writers():
    violations = []
    for path, node in syntax(path for path in domain_files() if not path.stem.endswith("writes")):
        for name in imported_names(path, node):
            if name.startswith("sqlalchemy.") and name.rsplit(".", 1)[-1] in {"insert", "update", "delete"}:
                violations.append(f"{path}:{node.lineno} imports {name}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            receiver = node.func.value
            if isinstance(receiver, ast.Name) and receiver.id == "session" and node.func.attr in {
                "add", "add_all", "delete", "merge", "flush",
            }:
                violations.append(f"{path}:{node.lineno} calls {ast.unparse(node.func)}")
    assert not violations, "\n".join(violations)


def test_writes_use_the_callers_transaction():
    violations = []
    for path, node in syntax(domain_files("*writes.py")):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in {"session", "begin", "begin_nested", "commit", "rollback"}:
                violations.append(f"{path}:{node.lineno} calls {ast.unparse(node.func)}")
    assert not violations, "\n".join(violations)


def sqlite_imports(paths):
    """Report sqlite or SQLAlchemy imports in the given modules, naming each module once."""
    problems = []
    paths = list(paths)
    if not paths:
        return ["no MCP module was scanned"]
    for path in paths:
        try:
            name = path.relative_to(ROOT)
        except ValueError:
            name = path.name
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [item.name for item in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue
            for module in names:
                if module.partition(".")[0] in {"sqlite3", "sqlalchemy"}:
                    problems.append(f"{name}:{node.lineno} imports {module}")
    return problems


def test_the_mcp_layer_keeps_no_database_of_its_own(tmp_path):
    """Import tasks are persisted by the business library; MCP must not reopen an index."""
    mcp = ROOT / "src/astrophoto/mcp"
    modules = sorted(path for path in mcp.rglob("*.py") if "__pycache__" not in path.parts)
    assert modules and sqlite_imports(modules) == []
    counter = tmp_path / "index.py"
    counter.write_text("from sqlalchemy import select\nfrom sqlite3.dbapi2 import connect\n", encoding="utf-8")
    assert sqlite_imports([counter]) == ["index.py:1 imports sqlalchemy", "index.py:2 imports sqlite3.dbapi2"]
