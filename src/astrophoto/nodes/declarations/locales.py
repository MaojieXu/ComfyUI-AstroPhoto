"""Pair English and Chinese labels and update the host translation file."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..registration import SoftwareBundle


@dataclass(frozen=True)
class Text:
    """Pair an English source label with its Chinese translation."""

    en: str
    zh: str


def export_locales(target: Path, *bundles: "SoftwareBundle") -> None:
    """Merge generated translations while preserving unrelated node entries."""
    from ..registration import register

    labels = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    generated = {entry.node.node_id: entry.locale() for entry in register(*bundles)}
    if any(labels.get(key) != value for key, value in generated.items()):
        labels.update(generated)
        target.write_text(json.dumps(labels, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
