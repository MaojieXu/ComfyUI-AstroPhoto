"""Check the installed bundle through the software management service."""

from collections import Counter

from astrophoto.nodes import register
from astrophoto.schemas.software import Toggle
from astrophoto.services.environment.service import EnvironmentSettingsService
from astrophoto.services.software import SoftwareRegistryService
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto_software.registry import installed_bundles


def test_software_catalog_and_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    service = SoftwareRegistryService(EnvironmentSettingsService(8188))
    bundles = installed_bundles()
    service.register_software_bundles(bundles, register(*bundles))
    catalog = service.build_software_snapshot()
    item = next(item for item in catalog.items if item.id == "basic_nodes")
    assert item.enabled and item.name == BasicNodesBundle.name
    assert item.description == BasicNodesBundle.description
    categories = Counter(node.category for node in BasicNodesBundle.nodes)
    assert len(item.groups) == len(categories)
    assert {group.name: group.count for group in item.groups} == categories
    expected_types = [entry.node.node_id for entry in register(BasicNodesBundle)]
    assert item.node_ids == expected_types
    disabled = service.set_software_enabled(item.id, Toggle(enabled=False, expected_revision=catalog.revision))
    assert not service.is_software_enabled(BasicNodesBundle)
    assert EnvironmentSettingsService(8188).runtime_settings_manager.current_saved_environment.software[item.id].enabled is False
    restored = service.set_software_enabled(item.id, Toggle(enabled=True, expected_revision=disabled.revision))
    assert restored.items == catalog.items
    assert service.is_software_enabled(BasicNodesBundle)
