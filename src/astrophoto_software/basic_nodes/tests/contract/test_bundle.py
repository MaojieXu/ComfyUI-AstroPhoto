"""Check the installed bundle through the software management service."""

from collections import Counter

from astrophoto.nodes import register
from astrophoto.schemas.software import Toggle
from astrophoto.services.environment.service import Environment
from astrophoto.services.software import Software
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto_software.registry import installed_bundles


def test_software_catalog_and_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    service = Software(Environment(8188))
    bundles = installed_bundles()
    service.install(bundles, register(*bundles))
    catalog = service.snapshot()
    item = next(item for item in catalog.items if item.id == "basic_nodes")
    assert item.enabled and item.name == BasicNodesBundle.name
    assert item.description == BasicNodesBundle.description
    categories = Counter(node.category for node in BasicNodesBundle.nodes)
    assert len(item.groups) == len(categories)
    assert {group.name: group.count for group in item.groups} == categories
    expected_types = [entry.node.node_id for entry in register(BasicNodesBundle)]
    assert item.node_ids == expected_types
    disabled = service.toggle(item.id, Toggle(enabled=False, expected_revision=catalog.revision))
    assert not service.enabled(BasicNodesBundle)
    assert Environment(8188).manager.current_saved_environment.software[item.id].enabled is False
    restored = service.toggle(item.id, Toggle(enabled=True, expected_revision=disabled.revision))
    assert restored.items == catalog.items
    assert service.enabled(BasicNodesBundle)
