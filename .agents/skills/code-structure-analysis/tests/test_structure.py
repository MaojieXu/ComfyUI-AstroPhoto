"""End-to-end contracts for structure metrics, without importing application code."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import call_tree
    import inventory
    import python_ast
    import rotation
finally:
    sys.path.pop(0)


def python_files(**sources):
    """Build an isolated project without executing the fixture source."""
    rows = {path: python_ast.analyze(path, text) for path, text in sources.items()}
    python_ast.resolve(rows)
    for name, row in rows.items():
        row.update(physical_lines=len(sources[name].splitlines()), blank_lines=sum(not line.strip() for line in sources[name].splitlines()))
        inventory.fingerprint_symbols(row, sources[name])
        inventory.measure(row)
    return rows


def test_closure_cycle_and_shared_calls():
    rows = python_files(
        **{
            "src/main.py": """from .shared import leaf as call_leaf
def run():
    def inner():
        run()
        call_leaf()
    inner()
    call_leaf()
    inner()
""",
            "src/shared.py": "def leaf():\n    return 1\n",
        }
    )
    f = rows["src/main.py"]["functions"][0]
    assert (f["length"], f["self_length"], f["children"], f["call_sites"]) == (7, 4, 1, 3)
    graph = call_tree.graph(rows)
    for mode, expected in [("definition", 7), ("file", 7), ("project", 9)]:
        result = call_tree.tree(*graph, [(f["id"], 1)], mode)
        assert result["reachable_length"] == expected
    text = "\n".join(result["lines"])
    assert "x2" in text and "[cycle]" in text and "[reference]" in text


def test_classes_and_boundaries():
    row = python_files(
        **{
            "app.py": """import os
import numpy as np
from comfy import run
# doc
class A:
    def a(self):
        'Description'
        self.b()
        os.getcwd()
        np.zeros()
        run()
        factory.operation()

    async def b(self):
        pass
"""
        }
    )["app.py"]
    calls = row["functions"][0]["calls"]
    assert [c["kind"] for c in calls] == ["project", "stdlib", "external", "host", "unresolved"]
    assert (row["comment_lines"], row["docstring_lines"], row["import_lines"]) == (1, 1, 3)


def test_direction_totals_docs_and_boundaries():
    rows = python_files(
        **{
            "src/a.py": """from pathlib import Path
def leaf(p: Path):
    '''Check local paths.

    Details.
    '''
    if not p.is_absolute():
        return False
    return bool(p)
def consumer(p):
    return leaf(p) and leaf(p)
register(check=consumer)
""",
            "src/b.py": "from a import consumer\ndef other(p):\n    return consumer(p)\n",
        }
    )
    nodes, children = call_tree.graph(rows)
    leaf, consumer = rows["src/a.py"]["functions"]
    assert leaf["doc"] == "Check local paths."
    assert "guard length=2" in "\n".join(call_tree.assessment(leaf))
    root = [(leaf["id"], 1)]
    down = call_tree.tree(nodes, children, root, "project")
    assert down["calls"] == {"stdlib": 2}
    assert "p.is_absolute" not in "\n".join(down["lines"])
    assert "p.is_absolute" in "\n".join(call_tree.tree(nodes, children, root, "project", details=True)["lines"])
    up = call_tree.tree(nodes, children, root, "project", "up")
    assert up["totals"][consumer["id"]] == 4 and up["reachable_length"] == 12
    assert up["sites"] == 3 and call_tree.tree(nodes, children, root, "file", "up")["reachable_length"] == 10
    assert "check=consumer" in call_tree.references(rows, up["totals"])[0]
    assert call_tree.length(nodes, up["totals"].keys() | down["totals"].keys()) == 12


def test_web():
    sources = {
        "src/frontend/src/demo.ts": "/** Read one value. */\nexport function leaf() { return 1 }",
        "src/frontend/src/View.vue": """<template><button @click="run">Click</button></template>
<script setup lang="ts">
import { leaf } from './demo'
const run = () => {
  const nested = () => leaf()
  nested()
}
</script>
<style>.a { color: red }</style>""",
        "src/frontend/src/broken.ts": "function (",
        "src/frontend/src/empty.vue": "<template><p>Hi</p></template>",
        "src/frontend/src/example.mjs": "/** Sample output. */\nexport const sample = () => 3",
    }
    rows = inventory.analyze_web(sources)
    assert "error" in rows["src/frontend/src/broken.ts"]
    assert rows["src/frontend/src/example.mjs"]["functions"][0]["doc"] == "Sample output."
    assert rows["src/frontend/src/demo.ts"]["functions"][0]["doc"] == "Read one value."
    row = rows["src/frontend/src/View.vue"]
    row.update(physical_lines=9, blank_lines=0)
    inventory.fingerprint_symbols(row, sources["src/frontend/src/View.vue"])
    inventory.measure(row)
    outer, inner = row["functions"]
    assert (outer["start"], outer["length"], outer["self_length"]) == (4, 4, 3)
    assert row["top"][0]["target"] == outer["id"]
    assert inner["calls"][0]["target"] == rows["src/frontend/src/demo.ts"]["functions"][0]["id"]
    assert outer["calls"][0]["target"] == inner["id"]


def test_thresholds_and_recheck():
    row = dict(physical_lines=200, language="py", kind="business", functions=[], file_doc="Main.", digest="v1")
    assert not rotation.rank(row, 50)
    row["physical_lines"] = 320
    assert rotation.rank(row, 0)[0]["level"] == 1
    row["physical_lines"] = 321
    data = {"files": {"a.py": row}}
    assert not rotation.queue(data, {}, {}, [], {"stamp": "before", "files": {}})
    item = rotation.queue(data, {}, {}, [])[0]
    assert item["findings"][0]["level"] == 2
    state = {"a.py": dict(item, rules=inventory.RULES, status="retained", reason="Shared cleanup")}
    assert rotation.queue(data, {}, state, [])[0]["status"] == "retained"
    row["digest"] = "v2"
    assert rotation.queue(data, {}, state, [])[0]["status"] == "recheck"


def test_diff_and_stale(tmp_path, monkeypatch):
    p = tmp_path / "a.py"
    p.write_text("different")
    monkeypatch.setattr(inventory, "sources", lambda: [("a.py", p)])
    old = {"a.py": {"physical_lines": 4, "digest": "v1"}}
    new = {"b.py": {"physical_lines": 5, "digest": "v2"}}
    changes = inventory.diff(new, old)
    assert changes["a.py"]["growth_lines"] == -4
    assert changes["b.py"]["growth_lines"] == 5
    with pytest.raises(ValueError, match="Source changed"):
        inventory.verify(dict(files=old, version=inventory.VERSION, rules=inventory.RULES))


def test_decision_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(rotation, "OUT", tmp_path)
    monkeypatch.setattr(rotation, "ROOT", tmp_path)
    monkeypatch.setattr(rotation, "verify", lambda data: None)
    p = tmp_path / "example.py"
    p.write_bytes(b"test")
    row = dict(physical_lines=800, language="py", kind="business", functions=[], digest=inventory.hashlib.sha256(b"test").hexdigest())
    inventory.save(tmp_path / "before.json", dict(stamp="before", files={}))
    inventory.save(tmp_path / "latest.json", dict(stamp="now", rules=inventory.RULES, errors={}, changes={}, files={"example.py": row}))
    monkeypatch.setattr(sys, "argv", ["rotation.py", "--fast", "--check"])
    with pytest.raises(SystemExit) as exc:
        rotation.main()
    assert exc.value.code == 1
    sys.argv.extend(["--decide", str(p), "--status", "planned", "--reason", "Shared cleanup"])
    with pytest.raises(SystemExit) as exc:
        rotation.main()
    assert exc.value.code == 2
    sys.argv[-3] = "retained"
    rotation.main()
    assert inventory.read(tmp_path / "fast.json")["example.py"]["status"] == "retained"
    assert not (tmp_path / "rotation.json").exists()
    sys.argv[1:] = ["--fast", "--check"]
    rotation.main()
    inventory.save(tmp_path / "before.json", dict(stamp="different", files={}))
    with pytest.raises(SystemExit) as exc:
        rotation.main()
    assert exc.value.code == 1
