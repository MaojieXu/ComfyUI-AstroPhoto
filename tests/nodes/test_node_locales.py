"""Exercise the generator with independent category declarations."""

import json

import pytest

from astrophoto.workflow import SoftwareBundle
from scripts import node_locales


def test_category_sync_replaces_removed_labels_and_rejects_conflicts(tmp_path, monkeypatch):
    monkeypatch.setattr(node_locales, "LOCALES", tmp_path)
    for language in ("en", "zh"):
        folder = tmp_path / language
        folder.mkdir()
        (folder / "main.json").write_text('{"nodeCategories":{"Removed":"old"},"other":"keep"}', encoding="utf-8")

    first = SoftwareBundle(id="one", nodes=(), category_labels=(("Shared", "共享"),), enabled_by_default=False)
    second = SoftwareBundle(id="two", nodes=(), category_labels=(("Second", "第二"),))
    monkeypatch.setattr(node_locales, "get_software_bundles", lambda: (first, second))
    assert node_locales.sync()
    assert node_locales.sync(check=True)
    for language, labels in (("en", {"Shared": "Shared", "Second": "Second"}), ("zh", {"Shared": "共享", "Second": "第二"})):
        messages = json.loads((tmp_path / language / "main.json").read_text(encoding="utf-8"))
        assert messages == {"nodeCategories": labels, "other": "keep"}

    conflict = SoftwareBundle(id="two", nodes=(), category_labels=(("Shared", "冲突"),))
    monkeypatch.setattr(node_locales, "get_software_bundles", lambda: (first, conflict))
    with pytest.raises(ValueError, match="Shared"):
        node_locales.sync()
