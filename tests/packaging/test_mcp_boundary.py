"""MCP sources must consume the public host API, not extension internals."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MCP = ROOT / "mcp/src/astrophoto_mcp"
TOOLS = MCP / "tools"
PRIVATE_INDEX = MCP / "runtime/task_origins.py"


def _imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                yield item.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def test_mcp_sources_do_not_import_extension_or_business_modules():
    paths = list(MCP.rglob("*.py"))
    assert paths
    for path in paths:
        for module in _imports(path):
            assert module != "astrophoto" and not module.startswith("astrophoto."), f"{path}: {module}"
            assert module != "extension" and not module.startswith("extension."), f"{path}: {module}"


def test_only_the_mcp_owned_task_index_uses_sqlite():
    paths = list(MCP.rglob("*.py"))
    assert PRIVATE_INDEX.is_file()
    for path in paths:
        for module in _imports(path):
            if module == "sqlite3" or module.startswith("sqlalchemy"):
                assert path == PRIVATE_INDEX, f"{path}: {module}"
