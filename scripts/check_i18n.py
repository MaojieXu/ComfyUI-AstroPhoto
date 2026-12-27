"""Check bilingual resources and report new inline UI copy in production code."""

import argparse
import ast
import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = Path("scripts/i18n_baseline.json")
FRONTEND_LOCALES = Path("src/frontend/src/i18n/locales")
CORE_LOCALES = Path("src/astrophoto/core/i18n")
_HAN = re.compile(r"[\u3400-\u9fff]")
_PLACEHOLDER = re.compile(r"\{([A-Za-z_][\w.-]*)\}")
_UI_COPY = re.compile(
    r"""(?<![:\w-])(?:aria-label|title|placeholder|alt|tooltip|label)\s*=\s*["'][a-zA-Z]"""
    r"""|(?:\b(?:alert|confirm|notify|prompt)\s*\(|document\.title\s*=)\s*["']\w"""
    r"""|>\s*[a-zA-Z][a-zA-Z .!?-]*\s*</"""
)


def _resource_pairs(root: Path):
    """Pair frontend catalogs and every registered backend or Software namespace."""
    frontend = root / FRONTEND_LOCALES
    yield frontend / "en.json", frontend / "zh.json"
    core = root / CORE_LOCALES
    for folder in (core, *sorted((root / "src/astrophoto_software").glob("*/i18n"))):
        names = {p.relative_to(folder / lang) for lang in ("en", "zh-CN") for p in (folder / lang).rglob("*.json")}
        if folder == core:
            names.update((Path("dialogs.json"), Path("errors.json")))
        for name in sorted(names):
            yield folder / "en" / name, folder / "zh-CN" / name


def _check_resource_coverage(root: Path):
    """Require one bilingual resource mirror for every production node and bundle."""
    software_root = root / "src/astrophoto_software"
    if not software_root.is_dir():
        return
    for software_directory in sorted(path for path in software_root.iterdir() if path.is_dir()):
        nodes_directory = software_directory / "nodes"
        source_files = []
        if (software_directory / "bundle.py").is_file():
            source_files.append((software_directory / "bundle.py", Path("bundle.json")))
        if nodes_directory.is_dir():
            for source_file in sorted(nodes_directory.rglob("*.py")):
                relative_parts = source_file.relative_to(nodes_directory).parts
                if source_file.name == "__init__.py" or "tests" in relative_parts or "__pycache__" in relative_parts:
                    continue
                source_text = source_file.read_text(encoding="utf-8")
                if not (
                    re.search(r"(?m)^[A-Za-z_][A-Za-z0-9_]*\s*=\s*HostNodeDefinition\(", source_text)
                    or re.search(r"(?m)^[A-Za-z_][A-Za-z0-9_]*\s*=\s*SoftwareBundleDefinition\(", source_text)
                ):
                    continue
                source_files.append((source_file, source_file.relative_to(nodes_directory).with_suffix(".json")))
        for source_file, relative_resource in source_files:
            source_tree = ast.parse(source_file.read_text(encoding="utf-8"), filename=str(source_file))
            if any(
                isinstance(source_node, ast.Call) and getattr(source_node.func, "id", None) == "LocalizedTextValue"
                for source_node in ast.walk(source_tree)
            ) and "load_localized_node_catalog" not in source_file.read_text(encoding="utf-8"):
                continue
            for locale in ("en", "zh-CN"):
                resource_path = software_directory / "i18n" / locale / relative_resource
                if not resource_path.is_file():
                    yield (
                        f"I18N001 {resource_path.relative_to(root).as_posix()}:1: "
                        f"missing resource mirror for {source_file.relative_to(root).as_posix()}"
                    )


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicates before the JSON decoder can overwrite an earlier key."""
    result = {}
    for key, value in pairs:
        if not key.strip() or key in result:
            raise ValueError(f"empty or duplicate key {key!r}")
        result[key] = value
    return result


def _message_signatures(value: object, key: str = ""):
    """Compare named placeholders and message types without fixing translated list lengths."""
    if isinstance(value, dict):
        if not value:
            yield key, ("dict", frozenset())
            return
        for name, child in value.items():
            yield from _message_signatures(child, f"{key}.{name}" if key else name)
        return
    messages = value if isinstance(value, list) else [value]
    if not messages or any(not isinstance(item, str) or not item.strip() for item in messages):
        raise ValueError(f"empty or invalid message at {key!r}")
    yield key, (type(value), frozenset(_PLACEHOLDER.findall(" ".join(messages))))


def _read_catalog(path: Path) -> dict:
    """Load one UTF-8 message dictionary and check the resource structure."""
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(data, dict):
        raise ValueError("expected a message dictionary")
    return dict(_message_signatures(data))


def _check_resources(root: Path):
    """Emit resource errors with JSON locations or the offending key path."""
    for english, chinese in _resource_pairs(root):
        catalogs = []
        for path in (english, chinese):
            try:
                catalogs.append(_read_catalog(path))
            except (OSError, ValueError) as exc:
                line = getattr(exc, "lineno", 1)
                detail = exc.strerror if isinstance(exc, OSError) else str(exc)
                yield f"I18N001 {path.relative_to(root).as_posix()}:{line}: {detail}"
        if len(catalogs) != 2:
            continue
        left, right = catalogs
        for key in sorted(left.keys() | right.keys()):
            if left.get(key) != right.get(key):
                target = english if key not in left else chinese
                yield f"I18N002 {target.relative_to(root).as_posix()}:1: check key, type and placeholders for {key!r}"


def _python_copy(tree: ast.AST, *, is_node_declaration: bool = False):
    """Identify literal bilingual declarations, picker titles and Chinese user text."""
    if isinstance(tree, ast.Raise):
        return
    if isinstance(tree, ast.Expr) and isinstance(tree.value, ast.Constant):
        return
    if is_node_declaration and isinstance(tree, ast.keyword) and tree.arg == "search_aliases":
        return
    if is_node_declaration and isinstance(tree, ast.Dict):
        inline_languages = {
            key.value: value.value
            for key, value in zip(tree.keys, tree.values, strict=True)
            if isinstance(key, ast.Constant)
            and isinstance(key.value, str)
            and isinstance(value, ast.Constant)
            and isinstance(value.value, str)
        }
        if "en" in inline_languages or "zh" in inline_languages:
            if (
                set(inline_languages) != {"en", "zh"}
                or not all(value.strip() for value in inline_languages.values())
                or set(_PLACEHOLDER.findall(inline_languages["en"])) != set(_PLACEHOLDER.findall(inline_languages["zh"]))
            ):
                yield tree.lineno, "Invalid bilingual declaration"
            return
    if isinstance(tree, ast.Call):
        name = getattr(tree.func, "id", None) or getattr(tree.func, "attr", None)
        if is_node_declaration and name == "LocalizedTextValue":
            values = [value.value for value in tree.args if isinstance(value, ast.Constant) and isinstance(value.value, str)]
            if (
                len(values) != 2
                or not all(value.strip() for value in values)
                or set(_PLACEHOLDER.findall(values[0])) != set(_PLACEHOLDER.findall(values[1]))
            ):
                yield tree.lineno, "Invalid bilingual declaration"
            return
        if name in {"debug", "info", "warning", "error", "exception", "critical", "print"}:
            return
        if name in {"LocalizedTextValue", "Text", "pick_source", "select_host_source_path"}:
            args = tree.args if name in {"LocalizedTextValue", "Text"} else tree.args[1:]
            literals = [
                *args,
                *(kw.value for kw in tree.keywords if kw.arg in {"english_text_value", "chinese_text_value", "en", "zh", "title"}),
            ]
            values = [arg.value for arg in literals if isinstance(arg, ast.Constant) and isinstance(arg.value, str)]
            if any(value.strip() for value in values):
                signature_name = "Text" if name == "LocalizedTextValue" else name
                yield tree.lineno, json.dumps([signature_name, *values])
                return
    if isinstance(tree, ast.Constant) and isinstance(tree.value, str) and _HAN.search(tree.value):
        yield tree.lineno, tree.value
    for child in ast.iter_child_nodes(tree):
        yield from _python_copy(child, is_node_declaration=is_node_declaration)


def _frontend_copy(source: str):
    """Flag Chinese text and high-confidence static UI literals without parsing JavaScript."""
    for number, raw in enumerate(source.splitlines(), 1):
        line = raw.strip()
        if line.startswith(("//", "/*", "*", "<!--", "console.", "throw ")):
            continue
        if _HAN.search(line) or _UI_COPY.search(line):
            yield number, line


def _production_sources(root: Path):
    """Skip tests, generated bundles, JSON resources and non-product trees."""
    for folder, suffixes in (("astrophoto", {".py"}), ("astrophoto_software", {".py"}), ("frontend/src", {".ts", ".vue"})):
        for path in sorted((root / "src" / folder).rglob("*")):
            if path.suffix in suffixes and "tests" not in path.relative_to(root).parts and not path.name.endswith((".test.ts", ".spec.ts")):
                yield path


def _check_source(root: Path, baseline: dict[str, str]):
    """Allow only exact occurrences of legacy copy, irrespective of line numbers."""
    for path in _production_sources(root):
        rel = path.relative_to(root).as_posix()
        allowed = Counter(baseline.get(rel, "").split())
        source = path.read_text(encoding="utf-8")
        if path.suffix == ".py":
            source_parts = path.relative_to(root).parts
            is_node_declaration = (
                len(source_parts) > 3
                and source_parts[:2] == ("src", "astrophoto_software")
                and ("nodes" in source_parts[3:] or path.name == "bundle.py")
            )
            findings = _python_copy(ast.parse(source, filename=rel), is_node_declaration=is_node_declaration)
        else:
            findings = _frontend_copy(source)
        for number, value in findings:
            signature = sha256(value.encode()).hexdigest()[:16]
            if allowed[signature]:
                allowed[signature] -= 1
            else:
                yield f"I18N003 {rel}:{number}: move inline copy to locale resources [{signature}]"


def check_i18n(root: Path = ROOT) -> list[str]:
    """Check all resource pairs and new inline copy, including untracked source."""
    path = root / BASELINE
    baseline = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object) if path.is_file() else {}
    return [*_check_resource_coverage(root), *_check_resources(root), *_check_source(root, baseline)]


def main() -> int:
    """Print actionable failures and exit unsuccessfully if any remain."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=ROOT)
    findings = check_i18n(parser.parse_args().root)
    for finding in findings:
        print(finding)
    return int(bool(findings))


if __name__ == "__main__":
    raise SystemExit(main())
