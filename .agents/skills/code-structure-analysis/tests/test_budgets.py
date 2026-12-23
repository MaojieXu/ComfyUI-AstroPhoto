"""Regression examples for policy selection, budgets and read-only baseline reports."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import checks
    import inventory
    import python_ast
    import roles
    import structure_report
finally:
    sys.path.pop(0)


def sample(path, source):
    """Apply the same parsing and policy steps as the collector to one fixture."""
    if path.endswith(".py"):
        row = python_ast.analyze(path, source)
        python_ast.resolve({path: row})
    else:
        row = inventory.analyze_web({path: source})[path]
    row.update(physical_lines=len(source.splitlines()), blank_lines=0)
    inventory.fingerprint_symbols(row, source)
    inventory.measure(row)
    roles.annotate({path: row})
    return row


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("src/astrophoto/__init__.py", "package"),
        ("src/astrophoto/core/config/storage.py", "declaration"),
        ("src/astrophoto/database/models/assets.py", "declaration"),
        ("src/astrophoto/database/schema.py", "business"),
        ("src/astrophoto/mcp/operations/assets_inputs.py", "declaration"),
        ("src/astrophoto/mcp/operations/media.py", "registration"),
        ("src/astrophoto/api/routes/assets.py", "registration"),
        ("src/astrophoto/services/media/imports/preview.py", "workflow"),
        ("src/astrophoto/nodes/file_source.py", "node"),
        ("src/astrophoto_software/siril/nodes/stretch/auto.py", "node"),
        ("src/astrophoto_software/siril/session.py", "adapter"),
        ("src/astrophoto_software/siril/tests/performance/trace.py", "probe"),
        ("src/astrophoto_software/siril/tests/unit/test_driver.py", "test"),
        ("src/frontend/src/api/media/mediaSchema.ts", "declaration"),
        ("src/frontend/src/features/model/regions.ts", "web"),
        ("src/frontend/src/host/adapter.ts", "host"),
        ("src/frontend/src/runtime/composables/useSync.ts", "composable"),
        ("src/frontend/src/AssetsPage.vue", "page"),
        ("src/frontend/src/components/Region.vue", "component"),
        ("src/frontend/src/composables/useFlow.test.ts", "test"),
        ("src/frontend/tests/performance/case.mts", "probe"),
        ("scripts/notes.md", "md"),
    ],
)
def test_file_roles(path, kind):
    assert roles.classify(path, {"functions": []}) == kind


def test_method_parameters_and_documentation():
    row = sample(
        "src/demo.py",
        """'Example module.'
class Test:
    'Store the input.'
    @property
    def total(self):
        return 2
    @classmethod
    def make(cls, /, value, *, flag):
        'Select by value.'
        return value
    @staticmethod
    def run(self):
        return self
def outer(self):
    return self
""",
    )
    assert row["file_doc"] == "Example module." and row["classes"][0]["doc"] == "Store the input."
    assert [f["params"] for f in row["functions"]] == [0, 2, 1, 1]
    assert [v["subject"] for v in checks.rank(row, 0)] == ["Test.run@11 function_doc", "outer@14 function_doc"]


def test_short_candidates_and_consumers():
    row = sample("src/demo.py", "def leaf(): return 7\ndef wrapper(): return leaf()\n")
    metrics = [v["metric"] for v in checks.rank(row, 0)]
    assert metrics.count("short_function") == 1 and "short_file" not in metrics
    unit = sample("src/item.py", "def leaf(): return 7")
    assert checks.short_file(unit)
    unit["consumers"] = ["a.py", "b.py"]
    assert not checks.short_file(unit)
    unit["consumers"] = ["a.py"]
    unit["physical_lines"] = 20
    assert not checks.short_file(unit)


def test_unchanged_long_function_is_not_charged_to_another_edit():
    source = "def legacy():\n" + "    pass\n" * 60 + "def edit():\n    'Return value.'\n    return 1"
    previous = sample("src/demo.py", source)
    edited = sample("src/demo.py", "\n" + source.replace("return 1", "return 2"))
    assert checks.rank(edited, 1, previous) == []
    changed = sample("src/demo.py", source.replace("pass", "return", 1))
    assert {v["metric"] for v in checks.rank(changed, 0, previous)} == {"function_doc", "self_length"}
    assert checks.required(checks.rank(changed, 0, previous))


def test_web_suite_and_nested_actions():
    row = sample(
        "src/frontend/src/demo.test.ts",
        """/** @file Test actions. */
/** State fixture. */
class State { get value() { return 1 } }
describe('real group', () => {
    it('large action', () => {
"""
        + "  run();\n" * 85
        + "})\n})",
    )
    getter, suite, case = row["functions"]
    assert row["file_doc"] == "Test actions." and row["classes"][0]["doc"] == "State fixture."
    assert getter["getter"] and suite["role"] == "suite" and case["role"] == "test"
    assert [v["metric"] for v in checks.rank(row, 0)] == ["self_length"]


def test_container_span_and_children_checked_independently():
    row = sample(
        "src/frontend/src/composables/useWork.ts",
        """export function useWork() {
  function start() {
"""
        + "    step()\n" * 250
        + "  }\n  const stop = () => 1\n  watch(() => 3)\n}",
    )
    parent, action, *_ = row["functions"]
    assert parent["role"] == "container" and parent["named_children"] == 2 and parent["children"] == 3
    assert parent["self_length"] == 3 and action["role"] == "ordinary"
    assert [v["metric"] for v in checks.function_checks(parent)] == ["length", "function_doc"]
    assert next(checks.function_checks(action))["level"] == 2


def test_inline_callbacks_do_not_relax_an_ordinary_function_budget():
    row = sample("src/frontend/src/host/demo.ts", "function handle() {\n" + "  xs.map(x => x + 1)\n" * 51 + "}")
    f = row["functions"][0]
    assert f["role"] == "ordinary" and f["self_length"] == 53
    assert next(checks.function_checks(f))["level"] == 2


def test_vue_sections_and_boundary():
    row = sample("src/frontend/src/Demo.vue", "<!-- @file Show a value. -->\n<template>test</template>")
    row["blocks"] = dict(script=220, template=121, style=80)
    assert [(v["metric"], v["level"]) for v in checks.rank(row, 0)] == [("vue_template", 2), ("vue_script", 1)]
    assert not checks.rank(row, 0, row)


def test_baseline_counts_and_history(tmp_path):
    path = "src/astrophoto/demo.py"
    row = sample(path, "def missing(): return 1")
    items = [dict(path=path, status="pending", kind=row["kind"], findings=checks.rank(row, 0))]
    data = dict(files={path: row}, stamp="example", commit="abc", dirty=True, version=3, errors={})
    structure_report.baseline(tmp_path, data, items)
    folder = tmp_path / "baselines/example"
    stats = inventory.read(folder / "summary.json")
    assert stats["scopes"]["product"]["L1"] == 1
    assert stats["functions"]["ordinary"] == dict(count=1, median=1, p95=1, maximum=1, below=1, above=0, over=0)
    assert stats["metrics"] == dict(short_file=1, file_doc=1, function_doc=1)
    assert inventory.read(folder / "ranking.json")["items"] == items
    assert not (tmp_path / "rotation.json").exists()


def test_rewriting_a_large_module_without_growth():
    old = sample("a.py", "x = 1\n" * 323)
    for count in (321, 323):
        new = sample("a.py", "x = 2\n" * count)
        assert checks.rank(new, count - 323, old)[0]["metric"] == "physical_lines"


def test_full_declaration_replacement_and_local_edit_have_different_scope():
    source = "'Module.'\n" + "".join(f"def read{i}():\n    'Read value.'\n    return {i}\n" for i in range(107))
    old = sample("a.py", source)
    partial = sample("a.py", source.replace("def read", "def write", 1))
    assert not checks.rank(partial, 0, old)
    replacement = sample("a.py", source.replace("def read", "def write").replace("return ", "return -"))
    issues = checks.rank(replacement, 0, old)
    assert [(v["metric"], v["level"]) for v in issues] == [("physical_lines", 2)]


def test_only_rewritten_vue_blocks_are_checked():
    def component(count, tag):
        """Vary only the template of an oversized component."""
        template = f"<{tag}/>\n" * count
        return sample("src/frontend/src/View.vue", "<template>\n" + template + "</template>\n<style>\n" + ".a{}\n" * 155 + "</style>")

    old, new = component(130, "i"), component(125, "b")
    assert [v["metric"] for v in checks.rank(new, -5, old)] == ["physical_lines", "vue_template"]


def test_editing_child_does_not_charge_untouched_owners():
    source = "class Store:\n    def outer(self):\n" + "        pass\n" * 51 + "        def child():\n            return 1"
    old = sample("a.py", source)
    child = sample("a.py", source.replace("return 1", "return 2"))
    assert [v["subject"] for v in checks.rank(child, 0, old)] == ["Store.outer.child@54 function_doc"]
    outer = sample("a.py", source.replace("pass", "x = 3", 1))
    assert {v["metric"] for v in checks.rank(outer, 0, old)} == {"self_length", "function_doc"}


def test_container_growth_checks_span_independently():
    source = "function useBox() {\n function run() {\n" + "  run()\n" * 243 + " }\n function a() {}\n function b() {}\n}"
    path = "src/frontend/src/composables/useBox.ts"
    old = sample(path, source)
    new = sample(path, source.replace("  run()", "  run()\n  run()\n  run()", 1))
    outer = [v for v in checks.rank(new, 2, old) if v["subject"].startswith("useBox@")]
    assert [(v["metric"], v["level"]) for v in outer] == [("length", 2)]


def test_inline_lambda_keeps_its_callers_line():
    row = sample("a.py", "def run(xs):\n" + "    xs.sort(key=lambda x: x.a)\n" * 51)
    f = row["functions"][0]
    assert f["self_length"] == 52 and f["named_children"] == 0
    assert checks.rank(row, 0)[0]["level"] == 2
    web = sample("src/frontend/src/a.ts", "function run() {\n  const s = '星'; xs.map(x => x + s)\n}")
    assert web["functions"][0]["self_length"] == 3


def test_suite_docs_agree_with_report():
    row = sample("src/frontend/src/demo.test.ts", "describe('a', function group() {})\ndescribe('b', () => {})")
    assert all(f["role"] == "suite" and not f["requires_doc"] for f in row["functions"])
    assert structure_report.counts({"x": row}, {})["function_total"] == 0


def test_shadowed_import_is_not_a_consumer():
    sources = {
        "a.py": "def leaf(): pass",
        "b.py": "from a import leaf\ndef call(leaf): return leaf()",
        "c.py": "from a import leaf\ndef call(): return leaf()",
    }
    rows = {name: python_ast.analyze(name, source) for name, source in sources.items()}
    python_ast.resolve(rows)
    for name, row in rows.items():
        row.update(physical_lines=len(sources[name].splitlines()), blank_lines=0)
        inventory.measure(row)
    roles.annotate(rows)
    assert rows["a.py"]["consumers"] == ["c.py"]
    assert rows["b.py"]["functions"][0]["calls"][0]["kind"] == "unresolved"
