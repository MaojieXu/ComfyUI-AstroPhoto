"""Keep the MCP process a protocol adapter over one shared business service."""

import ast
import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MCP_ROOT = ROOT / "src/astrophoto/mcp"

# Packages the MCP process reaches only through the service injected by its bound host.
BUSINESS_PACKAGES = (
    "astrophoto.assets",
    "astrophoto.database",
    "astrophoto.equipment",
    "astrophoto.host.bootstrap",
    "astrophoto.nodes",
    "astrophoto.storage",
    "astrophoto.workflow",
)
# Pure configuration and value types the protocol layer may import directly.
ALLOWED_MCP_IMPORTS = frozenset({
    "astrophoto.core.config",
    "astrophoto.core.equipment_fields",
    "astrophoto.core.error_catalog",
    "astrophoto.core.errors",
})
ENTRY_POINTS = frozenset({"usage_guide", "list_tool_categories", "list_category_tools", "call_tool"})
CLIENT_BINDINGS = frozenset({"client", "api", "transport", "PublicHTTP", "HTTPSession", "httpx", "CanvasClient", "WorkflowClient"})
LEASE_CALLS = frozenset({"storage_request", "run_in_executor", "to_thread", "commit", "rollback"})
# Every business call belongs to the injected host service; MCP owns no index, lease or worker.
LEASE_ALLOWED = frozenset()

# Layers whose imports must stay below the business domains they serve.
LAYER_RULES = (
    ("src/astrophoto/database", ("astrophoto.assets", "astrophoto.equipment", "astrophoto.nodes", "astrophoto.workflow")),
    ("src/astrophoto/storage", ("astrophoto.system.operations",)),
)

TOOL_STEP = {
    "node_preview": "12", "node_decide": "12",
    **{name: "10" for name in ("workflow_canvases", "workflow_file_get", "workflow_inspect", "workflow_patch",
                               "workflow_replace", "workflow_save_as", "node_update")},
    "equipment_update": "11", "equipment_group_update": "11",
    "equipment_get": "01",
    **{name: "02" for name in (
        "equipment_list", "equipment_deletion_impact", "equipment_create", "equipment_delete",
        "equipment_group_list", "equipment_group_get", "equipment_group_deletion_impact",
        "equipment_group_create", "equipment_group_delete",
    )},
    **{name: "04" for name in (
        "library_list", "library_get", "library_update", "library_deletion_impact", "library_remove",
        "library_remove_subframe", "library_list_subframes", "library_inspect_folder",
        "library_find_calibration", "library_find_import_calibration", "library_bind_calibration",
        "library_unbind_calibration", "library_batch_calibration",
    )},
    **{name: "05" for name in ("library_import", "library_add_subframes", "library_import_status")},
    **{name: "06" for name in (
        "project_list", "project_get", "project_create", "project_update", "project_delete",
        "project_create_folders", "project_add_assets", "project_update_node", "project_remove_node",
        "project_impact",
    )},
    **{name: "07" for name in (
        "canvas_list_sessions", "canvas_get", "canvas_find_nodes", "node_search", "node_describe",
        "canvas_command_status", "canvas_list_subgraphs", "canvas_open_subgraph",
        "node_inspect", "node_compare",
    )},
    **{name: "08" for name in (
        "workflow_list", "workflow_get", "workflow_new", "workflow_open", "workflow_save",
        "workflow_rename", "workflow_delete", "workflow_import", "workflow_run", "workflow_status",
        "workflow_cancel", "artifact_get",
    )},
}
# Cumulative direct-call count after each delivered step. Never derived from a successful match.
MIGRATION_PROGRESS = {"00": 0, "01": 1, "02": 10, "03": 10, "04": 23, "05": 26, "06": 36, "07": 47, "08": 59, "09": 59,
                      "10": 67, "11": 69, "12": 69}
MIGRATED_THROUGH = "12"


def display(path):
    """Name a scanned file relative to the repository, or by name for a synthetic one."""
    try:
        return path.relative_to(ROOT)
    except ValueError:
        return path.name


def python_files(root=MCP_ROOT):
    """Return every MCP module, so an empty scan cannot pass as a clean one."""
    return sorted(path for path in root.rglob("*.py") if "__pycache__" not in path.parts)


def module_imports(path, root=ROOT / "src"):
    """Yield (line, module) for absolute, relative and name-from imports."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    try:
        package = path.relative_to(root).with_suffix("").parts[:-1]
    except ValueError:
        package = (path.parent.name,)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                depth = node.level - 1
                base = ".".join(package[:len(package) - depth] + ((base,) if base else ()))
            if base:
                yield node.lineno, base
                for alias in node.names:
                    if alias.name != "*":
                        yield node.lineno, f"{base}.{alias.name}"


def import_violations(files, *, business=BUSINESS_PACKAGES, allowed=ALLOWED_MCP_IMPORTS):
    """Report business imports and astrophoto imports outside the protocol allow list."""
    problems = []
    files = list(files)
    if not files:
        return ["no MCP module was scanned"]
    for path in files:
        for line, module in module_imports(path):
            if module == "astrophoto" or module.startswith("astrophoto.mcp"):
                continue
            if not module.startswith("astrophoto."):
                continue
            if any(module == name or module.startswith(name + ".") for name in business):
                problems.append(f"{display(path)}:{line} imports business package {module}")
            elif any(module == entry or module.startswith(entry + ".") or entry.startswith(module + ".")
                     for entry in allowed):
                continue
            else:
                problems.append(f"{display(path)}:{line} imports {module} outside the protocol allow list")
    return problems


def layer_violations(files, forbidden, *, root=ROOT / "src"):
    """Report an import that points from a lower layer back into a higher one."""
    problems = []
    files = list(files)
    if not files:
        return ["no module was scanned"]
    for path in files:
        for line, module in module_imports(path, root=root):
            if any(module == name or module.startswith(name + ".") for name in forbidden):
                problems.append(f"{display(path)}:{line} imports {module}")
    return problems


def layer_files(layer):
    """Return every module of one package, so an empty scan cannot pass as a clean one."""
    return sorted((ROOT / layer).rglob("*.py"))


def tool_bodies(files):
    """Map each registered tool name to its source, line and referenced names."""
    bodies = {}
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        helpers = {item.name: item for item in tree.body
                   if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))}
        aliases = {item.asname: item.name for stmt in ast.walk(tree)
                   if isinstance(stmt, (ast.ImportFrom, ast.Import)) for item in stmt.names if item.asname}
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith("register_"):
                continue
            for inner in node.body:
                if isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    names = set()
                    pending = [inner]
                    while pending:
                        for item in ast.walk(pending.pop()):
                            if not isinstance(item, ast.Name) or item.id in names:
                                continue
                            names.add(item.id)
                            names.add(aliases.get(item.id, item.id))
                            if item.id in helpers:
                                pending.append(helpers[item.id])
                    bodies[inner.name] = (path, inner.lineno, names)
    return bodies


def client_violations(bodies, migrated):
    """Report migrated tools that still pass the old HTTP client or lookup binding."""
    problems = []
    for name in sorted(migrated):
        if name not in bodies:
            problems.append(f"{name} has no registered tool body")
            continue
        path, line, names = bodies[name]
        passed = names & CLIENT_BINDINGS
        if passed:
            problems.append(f"{display(path)}:{line} {name} still passes {sorted(passed)}")
    return problems


def lease_violations(files, *, allowed=LEASE_ALLOWED):
    """Report storage leases, database sessions and thread hand-offs owned by MCP."""
    problems = []
    files = list(files)
    if not files:
        return ["no MCP module was scanned"]
    for path in files:
        try:
            key = path.relative_to(MCP_ROOT).as_posix()
        except ValueError:
            key = path.as_posix()
        for line, module in module_imports(path):
            if module.partition(".")[0] not in {"sqlite3", "sqlalchemy"}:
                continue
            if (key, module.split(".")[0]) not in allowed:
                problems.append(f"{display(path)}:{line} imports {module}")
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        aliases = {item.asname: item.name for stmt in ast.walk(tree) if isinstance(stmt, ast.ImportFrom)
                   for item in stmt.names if item.asname}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            function = node.func
            called = function.attr if isinstance(function, ast.Attribute) else getattr(function, "id", None)
            called = aliases.get(called, called)
            if called in LEASE_CALLS and (key, called) not in allowed:
                problems.append(f"{display(path)}:{node.lineno} calls {called}()")
            elif called == "session" and any(keyword.arg == "transaction" for keyword in node.keywords):
                problems.append(f"{display(path)}:{node.lineno} opens a database session")
    return problems


def registry_violations(registered, plan, migrated):
    """Report disagreement between the registered tools and the migration plan."""
    problems = []
    for name in sorted(migrated - set(registered)):
        problems.append(f"migration plan marks {name} as migrated but it is not registered")
    for name in sorted(set(registered) - set(plan)):
        problems.append(f"{name} is registered without a migration step")
    return problems


def migrated_tools(through=MIGRATED_THROUGH, plan=TOOL_STEP):
    """Return the tools whose owning step has been delivered."""
    return {name for name, step in plan.items() if step <= through}


def registered_tools():
    """Discover the business tools and entry points the offline factory serves."""
    from fastmcp import Client

    from astrophoto.mcp.server import create_server

    async def discover():
        server = create_server("http://127.0.0.1:1")
        async with Client(server) as client:
            entries = {tool.name for tool in await client.list_tools()}
            business = set()
            categories = (await client.call_tool("list_tool_categories", {})).data["categories"]
            for category in categories:
                page = await client.call_tool("list_category_tools", {"category": category["name"]})
                business.update(tool["name"] for tool in page.data["tools"])
            return business, entries

    return asyncio.run(discover())


def test_mcp_does_not_import_business_implementations():
    problems = import_violations(python_files())
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("layer,forbidden", LAYER_RULES)
def test_lower_layers_do_not_import_their_callers(layer, forbidden):
    problems = layer_violations(layer_files(layer), forbidden)
    assert not problems, "\n".join(problems)


def test_the_database_layer_loads_no_business_module_in_a_clean_process():
    script = (
        "import sys; sys.path.insert(0, 'src'); import astrophoto.database.manager; "
        "print('\\n'.join(sorted(name for name in sys.modules if name.startswith("
        "('astrophoto.assets', 'astrophoto.equipment', 'astrophoto.nodes', 'astrophoto.workflow')))))"
    )
    result = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


def test_mcp_does_not_manage_leases_or_threads():
    problems = lease_violations(python_files())
    assert not problems, "\n".join(problems)


def test_migrated_tools_do_not_hold_http_clients():
    bodies = tool_bodies(python_files())
    assert set(bodies) == set(TOOL_STEP) | ENTRY_POINTS, "the tool body scan does not match the registered names"
    problems = client_violations(bodies, migrated_tools())
    assert not problems, "\n".join(problems)


def test_registered_tools_match_the_migration_plan():
    business, entry_points = registered_tools()
    assert entry_points == ENTRY_POINTS, f"discovery entry points changed: {sorted(entry_points ^ ENTRY_POINTS)}"
    inventory = json.loads((ROOT / "docs/api/inventory.json").read_text(encoding="utf-8"))
    inventoried = {tool["name"] for tools in inventory["mcp"]["local"].values() for tool in tools}
    migrated = migrated_tools()
    assert inventoried == set(TOOL_STEP), f"the public inventory disagrees with the plan: {sorted(inventoried ^ set(TOOL_STEP))}"
    assert business == set(TOOL_STEP), f"the live registry disagrees with the plan: {sorted(business ^ set(TOOL_STEP))}"
    assert migrated == business, f"tools excluded from direct-service checks: {sorted(business - migrated)}"
    assert len(migrated) == MIGRATION_PROGRESS[MIGRATED_THROUGH]
    assert registry_violations(business, TOOL_STEP, migrated) == []


@pytest.mark.parametrize("case", [
    "business_import", "unknown_import", "empty_scan", "client", "session", "commit", "lease_empty", "missing_tool",
    "layer_business", "layer_moved_scheduler", "layer_empty", "layer_relative",
])
def test_the_gates_reject_a_violation(case, tmp_path):
    if case in {"business_import", "unknown_import", "empty_scan"}:
        module = "astrophoto.storage.runtime" if case == "business_import" else "astrophoto.core.secrets"
        if case == "empty_scan":
            problems = import_violations(python_files(tmp_path))
            assert problems == ["no MCP module was scanned"]
        else:
            source = tmp_path / "module.py"
            source.write_text(f"from {module} import thing\n", encoding="utf-8")
            problems = import_violations([source])
            assert problems and module in problems[0]
    elif case == "layer_business":
        source = tmp_path / "manager.py"
        source.write_text("from astrophoto.equipment.devices import writes\n", encoding="utf-8")
        problems = layer_violations([source], LAYER_RULES[0][1])
        assert problems and "astrophoto.equipment.devices" in problems[0]
    elif case == "layer_moved_scheduler":
        source = tmp_path / "operations.py"
        source.write_text("from astrophoto.system.operations import OperationScheduler\n", encoding="utf-8")
        problems = layer_violations([source], LAYER_RULES[1][1])
        assert problems and "astrophoto.system.operations" in problems[0]
    elif case == "layer_relative":
        package = tmp_path / "src/astrophoto/database"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text("", encoding="utf-8")
        source = package / "manager.py"
        source.write_text("from ..equipment.devices import writes\n", encoding="utf-8")
        problems = layer_violations([source], LAYER_RULES[0][1], root=tmp_path / "src")
        assert problems and "astrophoto.equipment.devices" in problems[0], problems
    elif case == "layer_empty":
        assert layer_violations(layer_files("src/astrophoto/nowhere"), ("astrophoto.equipment",)) == [
            "no module was scanned"]
    elif case == "client":
        source = tmp_path / "tool.py"
        source.write_text(
            "def register_equipment(server, client):\n"
            "    @server.tool()\n"
            "    async def equipment_get(name):\n"
            "        return await records.get_equipment(client, name=name)\n",
            encoding="utf-8",
        )
        problems = client_violations(tool_bodies([source]), {"equipment_get"})
        assert problems and "still passes ['client']" in problems[0]
    elif case == "session":
        source = tmp_path / "tool.py"
        source.write_text(
            "async def tool():\n    with db.session(transaction='write'):\n        return 1\n",
            encoding="utf-8",
        )
        problems = lease_violations([source])
        assert problems and "opens a database session" in problems[0]
    elif case == "commit":
        source = tmp_path / "tool.py"
        source.write_text("async def tool():\n    db.commit()\n", encoding="utf-8")
        problems = lease_violations([source])
        assert problems and "calls commit()" in problems[0]
    elif case == "lease_empty":
        assert lease_violations([]) == ["no MCP module was scanned"]
    else:
        problems = registry_violations({"equipment_get"}, TOOL_STEP, {"not_a_tool"})
        assert problems and "not_a_tool" in problems[0]


def test_sqlite_submodule_import_is_rejected(tmp_path):
    source = tmp_path / "index.py"
    source.write_text("from sqlite3.dbapi2 import connect\n", encoding="utf-8")
    assert any("imports sqlite3.dbapi2" in problem for problem in lease_violations([source]))


def test_indirect_client_and_aliased_worker_are_rejected(tmp_path):
    source = tmp_path / "indirect.py"
    source.write_text(
        "from asyncio import to_thread as submit\n"
        "import httpx as web\n"
        "async def fetch(): return await submit(web.get, 'equipment')\n"
        "def register_equipment(server):\n"
        "    async def equipment_get(): return await fetch()\n", encoding="utf-8")
    assert client_violations(tool_bodies([source]), {"equipment_get"})
    assert lease_violations([source])


def test_canvas_client_cannot_return_to_a_migrated_tool(tmp_path):
    source = tmp_path / "canvas.py"
    source.write_text(
        "from astrophoto.mcp.api.canvas import CanvasClient as Canvas\n"
        "def register_canvas_tools(server):\n"
        "    async def canvas_get(): return await Canvas('url').sessions()\n", encoding="utf-8")
    problems = client_violations(tool_bodies([source]), {"canvas_get"})
    assert problems and "still passes ['CanvasClient']" in problems[0]


def test_workflow_client_cannot_return_through_an_alias(tmp_path):
    source = tmp_path / "workflow.py"
    source.write_text(
        "from astrophoto.mcp.api.workflow import WorkflowClient as Old\n"
        "def register_workflow_tools(server):\n"
        "    async def workflow_status(): return await Old('url').status()\n", encoding="utf-8")
    problems = client_violations(tool_bodies([source]), {"workflow_status"})
    assert problems and "still passes ['WorkflowClient']" in problems[0]


def test_the_import_gate_accepts_the_real_tree():
    problems = import_violations(python_files())
    assert problems == []
    assert MCP_ROOT / "server.py" in python_files()
