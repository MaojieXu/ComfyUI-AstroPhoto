"""Generate Chinese resources for the installed node catalog."""

import json
from pathlib import Path

from ..node_sdk.locales import export_locales

if __name__ == "__main__":
    from astrophoto_software.registry import installed_bundles

    from .bundle import core_nodes

    target = Path(__file__).resolve().parents[3] / "locales/zh"
    bundles = installed_bundles()
    from .image_demo import image_bundles

    export_locales(target / "nodeDefs.json", core_nodes, *bundles)
    export_locales(target / "nodeDefs.json", *image_bundles())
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
