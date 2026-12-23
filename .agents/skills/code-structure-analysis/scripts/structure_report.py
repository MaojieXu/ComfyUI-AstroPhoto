"""Write inspectable structure reports without updating rotation decisions."""

from collections import Counter, defaultdict

from inventory import RULES, save

LENGTH_METRICS = {"physical_lines", "self_length", "length"}


def ranking(folder, stamp, summary, items, name="ranking"):
    """Keep exact paths and findings available past the console preview."""
    lines = [summary, stamp]
    for r in items:
        lines.append(f"\n{r['path']} [{r['kind']}, {r['status']}]")
        for v in r["findings"]:
            limit = "" if v["limit"] is None else f" (threshold {v['limit']})"
            lines.append(f"  L{v['level']} {v['subject']} = {v['value']}{limit}")
        if "reason" in r:
            lines.append("  " + r["reason"])
    save(folder / f"{name}.md", "~~~text\n" + "\n".join(lines) + "\n~~~\n")
    save(folder / f"{name}.json", dict(stamp=stamp, summary=summary, items=items))


def scope(path, row):
    """Separate production, tests, probes, tooling and size-only inputs."""
    if row["kind"] not in RULES["files"]:
        return "size_only"
    if row["kind"] in {"test", "probe"}:
        return row["kind"]
    if path.startswith(("src/astrophoto/", "src/astrophoto_software/", "src/frontend/src/")) or path == "src/frontend/frontend-entry.ts":
        return "product"
    return "tooling"


def counts(rows, findings):
    """Count files once per highest severity and retain separate documentation denominators."""
    result = Counter(files=len(rows))
    for name, row in rows.items():
        functions = row["functions"]
        result.update(lines=row["physical_lines"], functions=len(functions))
        if row["kind"] not in RULES["files"]:
            continue
        result["below_min"] += row["physical_lines"] < RULES["files"][row["kind"]][0]
        result["named"] += sum(not f["anonymous"] for f in functions)
        for key, symbols in (("class", row["classes"]), ("function", [f for f in functions if f["requires_doc"]])):
            result[key + "_total"] += len(symbols)
            result[key + "_docs"] += sum(bool(s["doc"]) for s in symbols)
        result["file_docs"] += bool(row["file_doc"])
        issues = findings.get(name, [])
        result[f"L{issues[0]['level']}" if issues else "clear"] += 1
        strong = {v["metric"] for v in issues if v["level"] == 2}
        result["length_over"] += bool(strong & LENGTH_METRICS)
        result["complexity_over"] += bool(strong & RULES["complexity"].keys())
        result["vue_over"] += any(metric.startswith("vue_") for metric in strong)
        for metric in strong:
            result["over_" + metric] += 1
        for metric in {v["metric"] for v in issues}:
            result["files_" + metric] += 1
    return result


def groups(rows, findings, key):
    """Summarize disjoint slices of the same inventory."""
    parts = defaultdict(dict)
    for path, row in rows.items():
        parts[key(path, row)][path] = row
    return {label: counts(group, findings) for label, group in sorted(parts.items())}


def table(grouped):
    """Show separate columns for actionable alerts and documentation-only files."""
    lines = ["|范围|文件|物理行|函数|超常规上限|需评估|仅缺说明|无发现|", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, c in grouped.items():
        lines.append(f"|{name}|{c['files']}|{c['lines']}|{c['functions']}|{c['L2']}|{c['L1']}|{c['L0']}|{c['clear']}|")
    return lines


def metrics_table(stats):
    """Compare indicator breadth with hard-limit counts, deduplicated by path."""
    totals = stats["analyzed"]
    lines = ["|指标|发现|文件|其中超上限文件|", "|---|---:|---:|---:|"]
    for metric, number in sorted(stats["metrics"].items()):
        lines.append(f"|{metric}|{number}|{totals['files_' + metric]}|{totals['over_' + metric]}|")
    return lines


def function_groups(rows):
    """Report own-length distribution separately from container spans and test suites."""
    grouped = defaultdict(list)
    for row in rows.values():
        for f in row["functions"]:
            grouped[f["role"]].append(f["self_length"])
    result = {}
    for role, lengths in sorted(grouped.items()):
        lengths.sort()
        n = len(lengths)
        summary = dict(count=n, median=lengths[(n - 1) // 2], p95=lengths[(95 * n - 1) // 100], maximum=lengths[-1])
        if role in RULES["functions"]:
            lower, upper, maximum = RULES["functions"][role]
            summary.update(
                below=sum(v < lower for v in lengths), above=sum(v > upper for v in lengths), over=sum(v > maximum for v in lengths)
            )
        result[role] = summary
    return result


def function_table(grouped):
    """Show both ends of the suggested range without turning its minimum into a gate."""
    lines = ["|职责|函数|P50|P95|最长|低于建议|高于建议|其中超上限|", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for role, c in grouped.items():
        values = (str(c.get(k, "-")) for k in ("count", "median", "p95", "maximum", "below", "above", "over"))
        lines.append(f"|{role}|" + "|".join(values) + "|")
    return lines


def longest(rows):
    """Rank actions by own length and retain whole span for comparison."""
    functions = [
        (f["self_length"], path, f["start"], f["name"], f["length"])
        for path, row in rows.items()
        for f in row["functions"]
        if f["role"] != "suite"
    ]
    lines = ["|自身行数|跨度|函数|位置|", "|---:|---:|---|---|"]
    for own, path, line, name, span in sorted(functions, reverse=True)[:15]:
        lines.append(f"|{own}|{span}|`{name}`|`{path}:{line}`|")
    return lines


def summary(stamp, stats, production):
    """Render denominators, coverage and non-additive issue counts together."""
    totals = stats["analyzed"]
    lines = [
        "# 全项目结构基线",
        "",
        stamp,
        "",
        "每个文件只计最高等级。size_only 仅统计规模，未参与分级。历史缺口未核销。",
        "",
        *table(stats["scopes"]),
        "",
        "## 按文件职责",
        "",
        *table(stats["roles"]),
        "",
        "## 函数自身行数",
        "",
        *function_table(stats["functions"]),
        "",
        "## 各指标命中数",
        "",
        "同一文件可触发多项。每个指标内的文件已去重。",
        "",
        *metrics_table(stats),
    ]
    lines += ["", "## 职责说明覆盖", "", "|范围|文件|类|需说明的函数|", "|---|---:|---:|---:|"]
    for key, c in [("全项目", totals), ("生产代码", stats["scopes"].get("product", Counter()))]:
        lines.append(
            f"|{key}|{c['file_docs']}/{c['files']}|{c['class_docs']}/{c['class_total']}|{c['function_docs']}/{c['function_total']}|"
        )
    lines += [
        "",
        "## 生产函数按自身行数排序",
        "",
        *longest(production),
        "",
        "[完整排名](ranking.md) · [机器可读数据](summary.json) · [明细](ranking.json)",
    ]
    return "\n".join(lines) + "\n"


def baseline(root, data, items):
    """Freeze a complete current-state ranking alongside its original source snapshot."""
    rows, stamp = data["files"], data["stamp"]
    folder = root / "baselines" / stamp
    issues = {i["path"]: i["findings"] for i in items}
    code = {path: row for path, row in rows.items() if row["kind"] in RULES["files"]}
    product = {path: row for path, row in code.items() if scope(path, row) == "product"}
    stats = dict(
        stamp=stamp,
        commit=data["commit"],
        dirty=data["dirty"],
        version=data["version"],
        errors=data["errors"],
        scopes=groups(rows, issues, scope),
        roles=groups(code, issues, lambda _, r: r["kind"]),
        functions=function_groups(code),
        analyzed=counts(code, issues),
        metrics=Counter(v["metric"] for group in issues.values() for v in group),
    )
    save(folder / "summary.json", stats)
    save(folder / "summary.md", summary(stamp, stats, product))
    ranking(folder, stamp, "Full baseline, no decisions or historical growth", items)
    print(folder)
    print("files", len(rows), "analyzed", len(code), "ranked", len(items))
