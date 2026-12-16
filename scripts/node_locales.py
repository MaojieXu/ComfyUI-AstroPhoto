"""Generate ComfyUI node messages and category labels from the node declarations."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from astrophoto.nodes.registry import NODE_DEFINITIONS as CORE_DEFINITIONS
from astrophoto.workflow import SoftwareBundle, register_nodes
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto_software.basic_nodes.registry import GROUPS, NAME

LOCALES = ROOT / "locales"


def localized_definitions(*node_bundles: SoftwareBundle):
    """Include only explicitly supplied node-only contributions alongside production nodes."""
    entries = {definition.node_id: definition.locale for definition in CORE_DEFINITIONS}
    for registration in register_nodes(*node_bundles):
        if registration.node_id in entries:
            raise ValueError(f"Cannot generate translations: duplicate node ID {registration.node_id!r}")
        entries[registration.node_id] = registration.locale
    return entries


def sync(check=False):
    """Regenerate the basic categories while preserving Core labels and other messages."""
    resources = {LOCALES / "zh/nodeDefs.json": localized_definitions(BasicNodesBundle)}
    core_keys = {part for entry in CORE_DEFINITIONS for part in entry.node.category.split("/")[1:]}
    labels = [NAME, *((en, zh) for en, zh, _ in GROUPS)]
    for language in ("en", "zh"):
        path = LOCALES / language / "main.json"
        messages = json.loads(path.read_text(encoding="utf-8"))
        categories = {key: value for key, value in messages["nodeCategories"].items() if key in core_keys}
        for en, zh in labels:
            categories[en] = en if language == "en" else zh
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
