"""Build the host's static Chinese entries from SDK declarations at development time."""

import json
from pathlib import Path

from . import SoftwareBundle, register


def export_locales(target: Path, *bundles: SoftwareBundle) -> None:
    labels = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    generated = {entry.node.node_id: entry.locale() for entry in register(*bundles)}
    if any(labels.get(key) != value for key, value in generated.items()):
        labels.update(generated)
        target.write_text(json.dumps(labels, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    from ..host.sdk_examples import examples

    export_locales(Path(__file__).resolve().parents[3] / "locales/zh/nodeDefs.json", examples)
