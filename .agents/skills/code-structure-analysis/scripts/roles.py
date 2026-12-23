"""Assign structural budgets from scope and syntax, independently of measured length."""

import json
from collections import defaultdict
from pathlib import Path, PurePosixPath

RULES = json.loads(Path(__file__).with_name("rules.json").read_text(encoding="utf8"))
WEB = {".ts", ".mts", ".js", ".mjs", ".vue"}
TEST_NAMES = ("test_", "conftest.")
ADAPTERS = {"driver", "session", "workspace", "image_worker", "image_bridge"}


def classify(path, row):
    """Use path precedence to separate tests, node declarations and runtime services."""
    p = PurePosixPath(path)
    if p.suffix not in WEB | {".py"}:
        return p.suffix[1:]
    test = p.name.startswith(TEST_NAMES) or ".test." in p.name or ".spec." in p.name
    if test:
        return "test"
    if {"performance", "performance-analysis"} & set(p.parts) or p.name.startswith("benchmark_"):
        return "probe"
    if "tests" in p.parts:
        return "test"
    if p.name in {"__init__.py", "index.ts"} and not row["functions"] and not row.get("class_count"):
        return "package"
    if p.suffix == ".vue":
        return "page" if p.stem.endswith("Page") or "pages" in p.parts else "component"
    if path.startswith("src/astrophoto/nodes/") or (path.startswith("src/astrophoto_software/") and "nodes" in p.parts):
        return "node"
    if {"domain", "schemas", "contracts"} & set(p.parts) or "/core/config/" in path or "/database/models/" in path:
        return "declaration"
    if p.name.endswith(("types.ts", "Types.ts", "Schema.ts", ".d.ts", "_inputs.py")):
        return "declaration"
    if p.suffix == ".py":
        if "/api/routes/" in path or "/mcp/operations/" in path:
            return "registration"
        if path.startswith("src/astrophoto_software/") and p.stem in ADAPTERS:
            return "adapter"
        if path.startswith(("src/astrophoto/services/media/", "src/astrophoto/services/nodes/", "src/astrophoto/storage/")):
            return "workflow"
        return "business"
    if "composables" in p.parts:
        return "composable"
    return "host" if {"host", "runtime", "app"} & set(p.parts) else "web"


def function_role(path, kind, f):
    """Keep nested actions on their own budgets even inside factories and test suites."""
    if kind == "test":
        return "suite" if f.get("suite") else "test"
    if kind == "probe":
        return "probe"
    if kind == "registration" and not f["parent"] and f["children"]:
        return "registration"
    if kind in {"page", "component"}:
        return "event"
    if kind == "declaration":
        return "validation"
    if kind == "node":
        return "algorithm"
    if "/repositories/" in path:
        return "query"
    if not f["parent"] and not f["anonymous"]:
        if kind == "composable" and f["name"].startswith(("use", "provide")):
            return "container"
        factory = kind in {"composable", "host", "web"} or path.endswith("/host/nodes/factory.py")
        if factory and f["named_children"] > RULES["complexity"]["children"][0]:
            return "container"
    if kind in {"workflow", "adapter"}:
        return "workflow"
    return "ordinary"


def annotate(rows):
    """Count distinct resolved production callers by file, ignoring test-only references."""
    consumers = defaultdict(set)
    for path, row in rows.items():
        row["kind"] = kind = classify(path, row)
        for f in row["functions"]:
            f["role"] = function_role(path, kind, f)
            leaf = f["name"].rsplit(".", 1)[-1]
            test_case = kind == "test" and leaf.startswith("test_")
            f["requires_doc"] = not (f["anonymous"] or f["role"] == "suite" or test_case or f.get("getter"))
        if kind in {"test", "probe"}:
            continue
        calls = (c for owner in [*row["functions"], {"calls": row["top"]}] for c in owner["calls"])
        targets = {c["target"].split(":", 1)[0] for c in calls if "target" in c}
        for target in targets - {path}:
            consumers[target].add(path)
    for path, row in rows.items():
        row["consumers"] = sorted(consumers[path])
