"""Check the installed bundle through the software management service."""

from astrophoto.core.config import load_config
from astrophoto.node_sdk import register
from astrophoto.schemas.software import Toggle
from astrophoto.services.environment import Environment
from astrophoto.services.software import Software
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto_software.registry import installed_bundles


def test_software_catalog_and_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    path = tmp_path / "prefs.json"
    settings = load_config()
    service = Software(Environment(path, settings, 8188))
    bundles = installed_bundles()
    service.install(bundles, register(*bundles))
    catalog = service.snapshot()
    item = next(item for item in catalog.items if item.id == "basic_nodes")
    assert item.enabled and item.name == BasicNodesBundle.name
    assert item.description == BasicNodesBundle.description
    assert [(group.name.en, group.count) for group in item.groups] == [
        ("Calibration", 2),
        ("Registration & Stacking", 2),
        ("Geometry", 1),
        ("Background", 2),
        ("Color Calibration", 2),
        ("Detail", 4),
        ("Stretch", 5),
        ("Color Adjustment", 3),
        ("Channels & Math", 6),
    ]
    expected_types = [entry.node.node_id for entry in register(BasicNodesBundle)]
    assert item.node_ids == expected_types
    disabled = service.toggle(item.id, Toggle(enabled=False, expected_revision=catalog.revision))
    assert not service.enabled(BasicNodesBundle)
    assert Environment(path, settings, 8188).saved.software[item.id] is False
    restored = service.toggle(item.id, Toggle(enabled=True, expected_revision=disabled.revision))
    assert restored.items == catalog.items
    assert service.enabled(BasicNodesBundle)
