"""Coverage matrix: independent denominator versus scenario mappings and report evidence."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from benchmark.support.reporting import write_json

from .mapping import COVERAGE

EXCLUDED_REPORT_NAMES = {
    "manifest.json",
    "selftest.json",
    "selftest-v2.json",
}

PRIMARY_GROUPS = (
    ("business_modules", "已实现公共业务模块"),
    ("http_routes", "HTTP 路由"),
    ("mcp_operations", "MCP 操作与入口"),
    ("services", "公开业务 Service"),
    ("file_operations", "关键文件操作"),
    ("task_types", "后台任务类型"),
    ("frontend", "前端页面与核心操作"),
    ("internal_nodes", "关键内部节点"),
)


def _group_of(category: str) -> str:
    if category in {"mcp_public_entries", "mcp_skills"}:
        return "mcp_operations"
    if category in {"frontend_pages", "frontend_operations"}:
        return "frontend"
    return category


def _inventory_rows(inventory: dict[str, Any]):
    for category, key in (
        ("business_modules", "business_modules"),
        ("http_routes", "http_routes"),
        ("mcp_operations", "mcp_operations"),
        ("mcp_operations", "mcp_public_entries"),
        ("mcp_operations", "mcp_skills"),
        ("services", "services"),
        ("file_operations", "file_operations"),
        ("task_types", "task_types"),
        ("frontend", "frontend_pages"),
        ("frontend", "frontend_operations"),
        ("internal_nodes", "internal_nodes"),
    ):
        for item in inventory.get(key, []):
            yield category, key, item


def load_reports(directory: Path) -> list[dict[str, Any]]:
    reports: list[dict[str, Any]] = []
    if not directory.is_dir():
        return reports
    for path in sorted(directory.rglob("*.json")):
        if path.name in EXCLUDED_REPORT_NAMES or path.name.endswith((".trace.json", ".trace-comparison.json", "raw.json")):
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf8"))
        except (OSError, ValueError):
            continue
        if (
            isinstance(payload, dict)
            and payload.get("schema_version") == 1
            and isinstance(payload.get("scenario"), str)
            and isinstance(payload.get("rows"), list)
        ):
            payload["_path"] = path.as_posix()
            reports.append(payload)
    return reports


def _report_valid(report: dict[str, Any], current_code: dict[str, Any]) -> tuple[bool, str]:
    scoped = current_code.get("scoped") or {}
    layer = report.get("layer")
    if isinstance(scoped, dict) and layer in scoped and isinstance(report.get("code_scoped"), dict):
        expected = scoped[layer]
        actual = report["code_scoped"]
    else:
        expected = {key: value for key, value in current_code.items() if key != "scoped"}
        actual = report.get("code")
    if actual != expected:
        return False, "stale"
    validation = report.get("validation") or {}
    if not validation.get("passed"):
        return False, "failed_validation"
    rows = report.get("rows") or []
    if not rows or any(row.get("failed") or row.get("validation_passed") is False for row in rows):
        return False, "failed_row"
    return True, "passed"


def _metric_present(rows: list[dict[str, Any]], metric: str) -> bool:
    for row in rows:
        if metric in row and row[metric] is not None:
            return True
        load = row.get("load")
        if isinstance(load, dict) and metric in load and load[metric] is not None:
            return True
    return False


def _node_evidence(rows: list[dict[str, Any]], matcher: dict[str, Any]) -> bool:
    spans = tuple(matcher.get("spans") or ())
    actions = tuple(matcher.get("sql_actions") or ())
    tables = tuple(matcher.get("sql_tables") or ())
    metrics = tuple(matcher.get("metrics") or ())
    for row in rows:
        profile = row.get("profile")
        if isinstance(profile, dict):
            functions = profile.get("functions") or {}
            if spans and any(isinstance(functions.get(name), dict) and functions[name].get("calls", 0) > 0 for name in spans):
                return True
            database = profile.get("database") or {}
            statement_actions = database.get("statement_actions") or {}
            if actions and any(statement_actions.get(action, 0) > 0 for action in actions):
                return True
            active_tables = database.get("tables") or {}
            if tables and all(
                any(info.get("calls", 0) > 0 for group in active_tables.get(table, {}).values() for info in group) for table in tables
            ):
                return True
        if metrics and any(_metric_present([row], metric) for metric in metrics):
            return True
    return False


def build_matrix(
    inventory: dict[str, Any],
    scenario_ids: set[str],
    reports: list[dict[str, Any]],
    current_code: dict[str, Any],
    *,
    mapping: dict[str, dict[str, tuple[str, ...]]] | None = None,
) -> dict[str, Any]:
    mapping = mapping or COVERAGE
    by_scenario: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for report in reports:
        by_scenario[report["scenario"]].append(report)
    rows: list[dict[str, Any]] = []
    inventory_keys: dict[str, set[str]] = defaultdict(set)
    for _category, subcategory, item in _inventory_rows(inventory):
        inventory_keys[subcategory].add(str(item.get("key", "")))
    for category, subcategory, item in _inventory_rows(inventory):
        key = str(item.get("key", ""))
        mapped = tuple(mapping.get(subcategory, mapping.get(category, {})).get(key, ()))
        missing_scenarios = sorted(set(mapped) - scenario_ids)
        candidate_reports = [report for scenario in mapped if scenario in scenario_ids for report in by_scenario.get(scenario, [])]
        valid_reports: list[dict[str, Any]] = []
        stale_reports: list[dict[str, Any]] = []
        failed_reports: list[dict[str, Any]] = []
        for report in candidate_reports:
            valid, reason = _report_valid(report, current_code)
            if valid:
                valid_reports.append(report)
            elif reason == "stale":
                stale_reports.append(report)
            else:
                failed_reports.append(report)
        smoke_valid = [report for report in valid_reports if report.get("scale") == "smoke"]
        standard_valid = [report for report in valid_reports if report.get("scale") == "standard"]
        profile_valid = [report for report in valid_reports if report.get("mode") == "profile"]
        trace_valid = [report for report in valid_reports if report.get("mode") == "trace"]
        observable: bool | None = None
        if subcategory == "internal_nodes":
            matcher = item.get("evidence") or {}
            observable = any(_node_evidence(report.get("rows") or [], matcher) for report in valid_reports)
        if not mapped:
            status = "not_mapped"
        elif missing_scenarios:
            status = "invalid_mapping"
        elif failed_reports and not valid_reports:
            status = "failed"
        elif valid_reports:
            status = "passed"
        elif stale_reports:
            status = "stale"
        else:
            status = "mapped_not_run"
        rows.append(
            {
                "group": _group_of(category),
                "subcategory": category,
                "key": key,
                "layer": item.get("layer"),
                "description": item.get("description"),
                "source": item.get("source"),
                "scenarios": list(mapped),
                "missing_scenarios": missing_scenarios,
                "script_covered": bool(mapped) and not missing_scenarios,
                "status": status,
                "smoke_passed": bool(smoke_valid),
                "standard_passed": bool(standard_valid),
                "profile_passed": bool(profile_valid),
                "trace_passed": bool(trace_valid),
                "node_observable": observable,
                "evidence": [report["_path"] for report in valid_reports],
                "stale_evidence": [report["_path"] for report in stale_reports],
                "failed_evidence": [report["_path"] for report in failed_reports],
            }
        )

    summary = []
    for group, title in PRIMARY_GROUPS:
        group_rows = [row for row in rows if row["group"] == group]
        denominator = len(group_rows)
        script = sum(1 for row in group_rows if row["script_covered"])
        smoke = sum(1 for row in group_rows if row["smoke_passed"])
        standard = sum(1 for row in group_rows if row["standard_passed"])
        nodes = [row for row in group_rows if row["subcategory"] == "internal_nodes"]
        observable = sum(1 for row in nodes if row["node_observable"])
        summary.append(
            {
                "group": group,
                "title": title,
                "denominator": denominator,
                "script_covered": script,
                "script_rate": round(script / denominator, 4) if denominator else None,
                "smoke_passed": smoke,
                "smoke_rate": round(smoke / denominator, 4) if denominator else None,
                "standard_passed": standard,
                "standard_rate": round(standard / denominator, 4) if denominator else None,
                "node_denominator": len(nodes),
                "node_observable": observable,
                "node_rate": round(observable / len(nodes), 4) if nodes else None,
            }
        )
    gaps = [
        {"group": row["group"], "key": row["key"], "status": row["status"]}
        for row in rows
        if row["status"] != "passed" or (row["subcategory"] == "internal_nodes" and not row["node_observable"])
    ]
    stale_mappings: list[dict[str, str]] = []
    for subcategory, entries in mapping.items():
        for key in entries:
            if key not in inventory_keys.get(subcategory, set()):
                group = _group_of(subcategory)
                stale_mappings.append({"group": group, "key": key, "status": "stale_mapping"})
    gaps.extend(stale_mappings)
    return {
        "schema_version": 1,
        "code": current_code,
        "summary": summary,
        "rows": rows,
        "gaps": gaps,
        "stale_mappings": stale_mappings,
        "overall": {
            "denominator": len(rows),
            "script_covered": sum(1 for row in rows if row["script_covered"]),
            "smoke_passed": sum(1 for row in rows if row["smoke_passed"]),
            "standard_passed": sum(1 for row in rows if row["standard_passed"]),
            "node_denominator": sum(1 for row in rows if row["subcategory"] == "internal_nodes"),
            "node_observable": sum(1 for row in rows if row["node_observable"]),
            "complete": not gaps,
        },
    }


def matrix_markdown(matrix: dict[str, Any]) -> str:
    lines = [
        "# Benchmark coverage matrix",
        "",
        f"- Commit: `{matrix['code'].get('commit')}`",
        f"- Worktree: `{matrix['code'].get('worktree_fingerprint')}`",
        f"- Complete: `{matrix['overall']['complete']}`",
        "",
        "| Group | Denominator | Script | Smoke pass | Standard pass | Nodes observable |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in matrix["summary"]:
        lines.append(
            f"| {item['title']} | {item['denominator']} | {item['script_covered']} ({item['script_rate']}) | "
            f"{item['smoke_passed']} ({item['smoke_rate']}) | {item['standard_passed']} ({item['standard_rate']}) | "
            f"{item['node_observable']}/{item['node_denominator']} ({item['node_rate']}) |"
        )
    lines.extend(["", "## Gaps", "", "| Group | Stable key | Status |", "| --- | --- | --- |"])
    for gap in matrix["gaps"][:250]:
        lines.append(f"| {gap['group']} | `{gap['key']}` | {gap['status']} |")
    if len(matrix["gaps"]) > 250:
        lines.append(f"| ... | {len(matrix['gaps']) - 250} more | see coverage.json |")
    return "\n".join(lines) + "\n"


def write_coverage(
    output_dir: Path,
    inventory: dict[str, Any],
    matrix: dict[str, Any],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "inventory.json", inventory)
    write_json(output_dir / "coverage.json", matrix)
    (output_dir / "coverage.md").write_text(matrix_markdown(matrix), encoding="utf8")


def coverage_self_test() -> None:
    inventory = {
        "business_modules": [{"key": "b", "source": "test"}],
        "http_routes": [{"key": "GET /r", "source": "test"}],
        "mcp_operations": [{"key": "c.op", "source": "test"}],
        "mcp_public_entries": [],
        "mcp_skills": [],
        "services": [{"key": "s.m", "source": "test"}],
        "file_operations": [{"key": "f", "source": "test"}],
        "task_types": [{"key": "t", "source": "test"}],
        "frontend_pages": [],
        "frontend_operations": [{"key": "ui", "source": "test"}],
        "internal_nodes": [
            {
                "key": "n",
                "layer": "database",
                "source": "test",
                "evidence": {"spans": ["probe.span"]},
            }
        ],
    }
    mapping = {key: {item["key"]: ("s1",) for item in value} for key, value in inventory.items()}
    code = {"commit": "c1", "dirty": False, "worktree_fingerprint": "w1"}
    report = {
        "schema_version": 1,
        "scenario": "s1",
        "mode": "profile",
        "scale": "smoke",
        "code": code,
        "validation": {"passed": True},
        "rows": [
            {
                "failed": False,
                "validation_passed": True,
                "profile": {"functions": {"probe.span": {"calls": 1}}},
            }
        ],
        "_path": "fresh.json",
    }
    baseline = build_matrix(inventory, {"s1"}, [report], code, mapping=mapping)
    assert baseline["overall"]["complete"] is True

    unmapped = {**inventory, "http_routes": [*inventory["http_routes"], {"key": "GET /extra", "source": "test"}]}
    diagnosed = build_matrix(unmapped, {"s1"}, [report], code, mapping=mapping)
    assert any(gap["key"] == "GET /extra" and gap["status"] == "not_mapped" for gap in diagnosed["gaps"])

    missing_node = {
        **inventory,
        "internal_nodes": [{**inventory["internal_nodes"][0], "evidence": {"spans": ["missing.span"]}}],
    }
    diagnosed = build_matrix(missing_node, {"s1"}, [report], code, mapping=mapping)
    assert any(row["key"] == "n" and row["node_observable"] is False for row in diagnosed["rows"])

    removed_operation = {
        **inventory,
        "mcp_operations": [],
        "mcp_public_entries": [],
        "mcp_skills": [],
    }
    diagnosed = build_matrix(removed_operation, {"s1"}, [report], code, mapping=mapping)
    assert any(gap["status"] == "stale_mapping" for gap in diagnosed["gaps"])

    stale = build_matrix(inventory, {"s1"}, [{**report, "code": {**code, "worktree_fingerprint": "old"}}], code, mapping=mapping)
    assert any(row["status"] == "stale" for row in stale["rows"])

    failed = build_matrix(
        inventory,
        {"s1"},
        [{**report, "validation": {"passed": False}, "rows": [{**report["rows"][0], "failed": True}]}],
        code,
        mapping=mapping,
    )
    assert any(row["status"] == "failed" for row in failed["rows"])
