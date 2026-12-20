"""Generate ComfyUI node messages and category labels from the node declarations."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from astrophoto.nodes.registry import CORE_BUNDLE
from astrophoto.software.bundles import get_software_bundles
from astrophoto.workflow import register_nodes

LOCALES = ROOT / "locales"


def sync(check: bool = False) -> bool:
    """Generate all shipped translations independently of runtime enablement."""
    bundles = get_software_bundles()
    entries = register_nodes(CORE_BUNDLE, *bundles)
    resources = {LOCALES / "zh/nodeDefs.json": {entry.node_id: entry.locale for entry in entries}}
    core_keys = {part for entry in CORE_BUNDLE.registrations for part in entry.node.category.split("/")[1:]}
    for language in ("en", "zh"):
        path = LOCALES / language / "main.json"
        messages = json.loads(path.read_text(encoding="utf-8"))
        categories = {key: value for key, value in messages["nodeCategories"].items() if key in core_keys}
        for bundle in bundles:
            for en, zh in bundle.category_labels:
                label = en if language == "en" else zh
                if en in categories and categories[en] != label:
                    raise ValueError(f"Conflicting {language} category {en!r} in {bundle.id}: {categories[en]!r} vs {label!r}")
                categories[en] = label
        resources[path] = {**messages, "nodeCategories": categories}

    for path, expected in resources.items():
        if check:
            if json.loads(path.read_text(encoding="utf-8")) != expected:
                return False
        else:
            path.write_text(json.dumps(expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if not sync(parser.parse_args().check):
        raise SystemExit("Run python -m scripts.node_locales to refresh the native locale resources")
