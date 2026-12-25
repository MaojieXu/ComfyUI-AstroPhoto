"""Generate Chinese resources for the installed node catalog."""

import json
import sys
from pathlib import Path


def main() -> None:
    """Generate the catalog from the same runtime bundles as the host."""
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src"))
    from astrophoto.host.nodes.localization import export_node_locales
    from astrophoto_software.basic_nodes.nodes.resources.bundle import core_nodes
    from astrophoto_software.image_demo import image_bundles
    from astrophoto_software.registry import installed_bundles

    target = root / "locales/zh"
    bundles = installed_bundles()

    export_node_locales(target / "nodeDefs.json", core_nodes, *bundles)
    export_node_locales(target / "nodeDefs.json", *image_bundles())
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


if __name__ == "__main__":
    main()
