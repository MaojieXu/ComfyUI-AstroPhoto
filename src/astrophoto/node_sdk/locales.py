"""Build the host's static Chinese entries from SDK declarations at development time."""

import json
from pathlib import Path

from . import SoftwareBundle, register


def export_locales(target: Path, *bundles: SoftwareBundle) -> None:
    labels = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    generated = {entry.node.node_id: entry.locale() for entry in register(*bundles)}
    if any(labels.get(key) != value for key, value in generated.items()):
        labels.update(generated)
        target.write_text(json.dumps(labels, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    from ..host.bundles import installed_bundles
    from ..host.sdk_examples import examples
    from ..host.sdk_geometry import geometry_examples
    from .core_nodes import core_nodes

    target = Path(__file__).resolve().parents[3] / "locales/zh"
    bundles = installed_bundles()
    export_locales(target / "nodeDefs.json", core_nodes, examples, geometry_examples, *bundles)
    path = target / "main.json"
    messages = json.loads(path.read_text(encoding="utf-8"))
    categories = {
        label.en: label.zh
        for bundle in (core_nodes, *bundles)
        for label in (bundle.name, *(node.category for node in bundle.nodes if node.category))
    }
    if any(messages["nodeCategories"].get(key) != value for key, value in categories.items()):
        messages["nodeCategories"].update(categories)
        path.write_text(json.dumps(messages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
