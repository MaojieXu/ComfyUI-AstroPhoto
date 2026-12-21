"""Match SDK projections to the installed bundle and generated host locales."""

import json
from pathlib import Path

import pytest

from astrophoto.host.bundles import installed_bundles
from astrophoto.node_sdk import Preview, register
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto_software.basic_nodes.registry import GROUPS

from ..cases import DEFAULTS

entries = register(BasicNodesBundle)
locales = Path(__file__).resolve().parents[5] / "locales/zh"
definitions = json.loads((locales / "nodeDefs.json").read_text(encoding="utf-8"))


def test_registry_controls_order_and_batch_categories():
    assert BasicNodesBundle in installed_bundles()
    labels = json.loads((locales / "main.json").read_text(encoding="utf-8"))["nodeCategories"]
    expected = []
    for category, nodes in GROUPS:
        assert labels[category.en] == category.zh
        for node in nodes:
            expected.extend([(node.node_id, category), (node.node_id + "Batch", category)])
    assert [(entry.node.node_id, entry.node.category) for entry in entries] == expected


@pytest.mark.parametrize("entry", entries, ids=lambda e: e.node.node_id)
def test_schema(entry):
    name = entry.node.node_id
    assert entry.bundle.id == "basic_nodes"
    assert definitions[name] == entry.locale()
    kind = "sequence" if entry.batch else "image"
    assert [(p.id, p.kind) for p in entry.inputs] == [("image", kind)]
    assert [(p.id, p.kind) for p in entry.outputs] == [("result", kind)]
    assert tuple(p.default for p in entry.node.parameters) == {**DEFAULTS, "AstroPhotoMultiplyPixels": (2.0,)}[name.removesuffix("Batch")]
    assert all(p.description.en and p.description.zh for p in entry.node.parameters)
    preview = next(component for component in entry.components if isinstance(component, Preview))
    assert preview.sources == (entry.node.inputs[0], entry.node.outputs[0])
    assert preview.default is entry.node.outputs[0]
    assert entry.node.outputs[0].display_range == (None if name.startswith("AstroPhotoMultiplyPixels") else (0.0, 1.0))
