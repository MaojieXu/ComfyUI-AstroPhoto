"""Contracts for live syntax metrics and call graph traversal."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import call_tree
    import inventory
    import python_ast
finally:
    sys.path.pop(0)


def python_files(**sources):
    """Build an isolated project without executing the fixture source."""
    rows = {path: python_ast.analyze(path, text) for path, text in sources.items()}
    python_ast.resolve(rows)
    for row in rows.values():
        inventory.measure(row)
    return rows


def test_closure_cycle_shared_calls_and_ast_metrics():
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
    function = rows["src/main.py"]["functions"][0]
    assert (
        function["params"],
        function["depth"],
        function["children"],
        function["named_children"],
        function["fanout"],
        function["call_sites"],
    ) == (0, 0, 1, 1, 2, 3)
    assert rows["src/main.py"]["max_fanout"] == 2
    graph = call_tree.graph(rows)
    for mode, expected in [("definition", 2), ("file", 2), ("project", 3)]:
        result = call_tree.tree(*graph, [(function["id"], 1)], mode)
        assert result["functions"] == expected
    text = "\n".join(result["lines"])
    assert "x2" in text and "[cycle]" in text and "[reference]" in text


def test_classes_and_boundaries():
    row = python_files(
        **{
            "app.py": """import os
import numpy as np
from comfy import run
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
    assert [call["kind"] for call in calls] == ["project", "stdlib", "external", "host", "unresolved"]
    assert row["class_count"] == 1 and row["function_count"] == 2
    assert row["max_params"] == 0 and row["max_nesting_depth"] == 0


def test_direction_sections_resolution_and_boundaries():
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
    assert "guard x1" in "\n".join(call_tree.assessment(leaf))
    root = [(leaf["id"], 1)]
    down = call_tree.tree(nodes, children, root, "project", "down")
    assert down["functions"] == 1 and down["calls"] == {"stdlib": 2}
    assert "p.is_absolute" not in "\n".join(down["lines"])
    assert "p.is_absolute" in "\n".join(call_tree.tree(nodes, children, root, "project", "down", details=True)["lines"])
    up = call_tree.tree(nodes, children, root, "project", "up")
    assert up["functions"] == 3 and up["sites"] == 3 and up["calls"] == {"project": 3}
    assert consumer["id"] in up["reached"]
    file_up = call_tree.tree(nodes, children, root, "file", "up")
    assert file_up["functions"] == 2 and file_up["sites"] == 2
    assert any("check=consumer" in reference for reference in call_tree.references(rows, up["reached"]))


def test_web_script_and_template_call_graph():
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
    inventory.measure(row)
    outer, inner = row["functions"]
    assert (outer["start"], outer["params"], outer["children"], outer["named_children"]) == (4, 0, 1, 1)
    assert row["top"][0]["target"] == outer["id"]
    assert inner["calls"][0]["target"] == rows["src/frontend/src/demo.ts"]["functions"][0]["id"]
    assert outer["calls"][0]["target"] == inner["id"]


def test_python_parameters_nesting_and_lexical_children():
    row = python_files(
        **{
            "src/store.py": """'''Store values.'''
class Store:
    '''Own values.'''
    @property
    def total(self):
        return 1
    @classmethod
    def make(cls, /, value, *, flag=False):
        '''Build a value.'''
        if value:
            for item in range(value):
                while flag:
                    flag = False
        return value
    @staticmethod
    def build(first, *items, flag=False, **options):
        if first:
            callback = lambda item: item
            callback(first)
        return options
"""
        }
    )["src/store.py"]
    total, make, build, callback = row["functions"]
    assert total["getter"] and total["params"] == 0
    assert (make["params"], make["depth"]) == (2, 3)
    assert (build["params"], build["depth"], build["children"], build["named_children"]) == (4, 1, 1, 0)
    assert callback["anonymous"] and callback["parent"] == build["id"]
    assert (row["max_params"], row["max_nesting_depth"], row["max_children"], row["max_fanout"]) == (4, 3, 1, 0)


def test_shadowed_import_is_not_a_resolved_call():
    rows = python_files(
        **{
            "a.py": "def leaf(): pass",
            "b.py": "from a import leaf\ndef call(leaf): return leaf()",
            "c.py": "from a import leaf\ndef call(): return leaf()",
        }
    )
    assert rows["b.py"]["functions"][0]["calls"][0]["kind"] == "unresolved"
    call = rows["c.py"]["functions"][0]["calls"][0]
    assert call["kind"] == "project" and call["target"] == rows["a.py"]["functions"][0]["id"]


def test_cli_directions_without_report_files(monkeypatch, capsys):
    rows = python_files(
        **{
            "src/a.py": "def leaf():\n    return 1\ndef caller():\n    return leaf()\n",
            "src/b.py": "from a import caller\ndef outer():\n    return caller()\n",
        }
    )
    monkeypatch.setattr(call_tree.inventory, "collect", lambda: rows)
    monkeypatch.setattr(call_tree.inventory, "errors", lambda files: {})
    for direction, expected in [("down", 1), ("up", 3), ("both", 3)]:
        monkeypatch.setattr(
            sys,
            "argv",
            ["call_tree.py", "--function", "leaf", "--mode", "project", "--direction", direction],
        )
        call_tree.main()
        output = capsys.readouterr().out
        assert f"Union functions={expected}" in output
        assert "params=0 depth=0" in output
        if direction == "both":
            assert "\ndown\n" in output and "\nup\n" in output
    monkeypatch.setattr(sys, "argv", ["call_tree.py", "--function", "leaf", "--direction", "sideways"])
    with pytest.raises(SystemExit) as exc:
        call_tree.main()
    assert exc.value.code == 2
