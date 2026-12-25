"""Generate Chinese resources for the installed node catalog."""

import json
import sys
from pathlib import Path


def main() -> None:
    """Generate the catalog from the same runtime bundles as the host."""
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src"))
    from astrophoto.host.nodes.localization import export_node_locales
    from astrophoto_software.basic_nodes.nodes.resources.bundle import CORE_RESOURCE_BUNDLE
    from astrophoto_software.image_demo import load_image_bundles
    from astrophoto_software.registry import collect_installed_bundles

    target = root / "locales/zh"
    bundles = collect_installed_bundles()

    export_node_locales(target / "nodeDefs.json", CORE_RESOURCE_BUNDLE, *bundles)
    export_node_locales(target / "nodeDefs.json", *load_image_bundles())
    path = target / "main.json"
    messages = json.loads(path.read_text(encoding="utf-8"))
    categories = {
        label.english_text_value: label.chinese_text_value
        for bundle in (CORE_RESOURCE_BUNDLE, *bundles)
        for label in (
            bundle.software_display_name,
            *(
                node.category_label_text
                for node in bundle.declared_node_definitions
                if node.category_label_text
            ),
        )
    }
    if any(messages["nodeCategories"].get(key) != value for key, value in categories.items()):
        messages["nodeCategories"].update(categories)
        path.write_text(json.dumps(messages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
