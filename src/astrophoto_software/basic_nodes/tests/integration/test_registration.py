"""Check the software registration and declared astronomy controls."""

import pytest

from astrophoto.software.bundles import get_software_bundles
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto_software.basic_nodes.registry import GROUPS, NAME

from ..cases import ALL, AUX, DEFAULTS


def test_single_bundle_inventory():
    assert BasicNodesBundle in get_software_bundles()
    entries = BasicNodesBundle.registrations
    assert {entry.bundle_id for entry in entries} == {"basic_nodes"}
    assert len(BasicNodesBundle.nodes) == 25
    assert len({entry.node_id for entry in entries}) == 43
    assert set(ALL) == {entry.node_id for entry in entries if entry.node.node_id in DEFAULTS}


def test_registry_controls_order_and_batch_categories(extension):
    assert BasicNodesBundle.category_labels == (NAME, *((en, zh) for en, zh, _ in GROUPS))
    expected = []
    for en, zh, nodes in GROUPS:
        assert en and zh and nodes
        for node in nodes:
            path = f"AstroPhoto/{NAME[0]}/{en}"
            expected.append((node.node_id, path))
            if node.execution:
                expected.append((node.execution.node_id or node.node_id + "Batch", path))
    schemas = [entry.node_type.define_schema() for entry in BasicNodesBundle.registrations]
    assert [(schema.node_id, schema.category) for schema in schemas] == expected


@pytest.mark.parametrize("name", ALL)
def test_schema(extension, name):
    entry = next(item for item in BasicNodesBundle.registrations if item.node_id == name)
    base = name.removesuffix("Batch")
    batch = name != base
    schema = entry.node_type.define_schema()
    info = entry.describe()
    zh = entry.describe("zh-CN")
    assert schema.node_id == name
    expected = ["result"] + ([AUX[base]] if base in AUX else [])
    assert [p["id"] for p in info["outputs"]] == expected
    assert all(p["type"] == ("FOLDER_PATH" if batch else "IMAGE_PATH") for p in info["outputs"])
    assert info["inputs"][0]["type"] == ("FOLDER_PATH" if batch or base.endswith("Stack") else "IMAGE_PATH")
    if base == "AstroPhotoStarAlignment":
        assert info["inputs"][1]["type"] == "IMAGE_PATH"
    assert tuple(p.default for p in entry.node.parameters) == DEFAULTS[base]
    fields = {field.id for field in schema.inputs}
    for field in entry.node.parameters:
        assert field.id in fields
        en_field, zh_field = (next(p for p in desc["parameters"] if p["id"] == field.id) for desc in (info, zh))
        assert zh_field["tuning"] and zh_field["tuning"] != en_field["tuning"]
    assert info["components"]
