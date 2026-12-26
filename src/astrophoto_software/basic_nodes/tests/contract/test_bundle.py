"""Check the installed Basic Nodes bundle through the software management service."""

from collections import Counter

from astrophoto.nodes import register_software_bundles
from astrophoto.schemas.software import SoftwareEnablementChange
from astrophoto.services.environment.service import EnvironmentSettingsService
from astrophoto.services.software import SoftwareRegistryService
from astrophoto_software.basic_nodes.bundle import BASIC_NODES_BUNDLE
from astrophoto_software.registry import collect_installed_bundles


def test_software_catalog_switch_round_trip(tmp_path, monkeypatch):
    """Register bundles, disable Basic Nodes, and restore the original catalog."""
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    software_registry_service = SoftwareRegistryService(
        EnvironmentSettingsService(8188)
    )
    installed_software_bundles = collect_installed_bundles()
    installed_node_entries = register_software_bundles(*installed_software_bundles)
    software_registry_service.register_software_bundles(
        installed_software_bundles,
        installed_node_entries,
    )
    software_catalog_snapshot = software_registry_service.build_software_snapshot()
    basic_nodes_catalog_item = next(
        software_catalog_item
        for software_catalog_item in software_catalog_snapshot.software_package_records
        if software_catalog_item.registered_software_identifier == "basic_nodes"
    )
    assert basic_nodes_catalog_item.is_software_enabled
    assert (
        basic_nodes_catalog_item.software_display_name
        == BASIC_NODES_BUNDLE.software_display_name
    )
    assert (
        basic_nodes_catalog_item.software_description_text
        == BASIC_NODES_BUNDLE.software_description_text
    )
    node_category_counts = Counter(
        software_node_definition.category_label_text
        for software_node_definition in BASIC_NODES_BUNDLE.declared_node_definitions
    )
    assert len(basic_nodes_catalog_item.node_group_records) == len(
        node_category_counts
    )
    assert {
        software_group_record.group_display_name: software_group_record.grouped_node_count
        for software_group_record in basic_nodes_catalog_item.node_group_records
    } == node_category_counts
    expected_node_identifiers = [
        registered_node_entry.declared_node_definition.node_type_identifier
        for registered_node_entry in installed_node_entries
        if registered_node_entry.software_bundle_definition is BASIC_NODES_BUNDLE
    ]
    assert (
        basic_nodes_catalog_item.registered_node_identifiers
        == expected_node_identifiers
    )
    disabled_catalog_snapshot = software_registry_service.set_software_enabled(
        basic_nodes_catalog_item.registered_software_identifier,
        SoftwareEnablementChange(
            enabled=False,
            expected_revision=software_catalog_snapshot.preference_document_revision,
        ),
    )
    assert not software_registry_service.is_software_enabled(BASIC_NODES_BUNDLE)
    assert (
        EnvironmentSettingsService(8188)
        .runtime_settings_manager.current_saved_environment.software_preferences_by_identifier[
            basic_nodes_catalog_item.registered_software_identifier
        ]
        .is_software_enabled
        is False
    )
    restored_catalog_snapshot = software_registry_service.set_software_enabled(
        basic_nodes_catalog_item.registered_software_identifier,
        SoftwareEnablementChange(
            enabled=True,
            expected_revision=disabled_catalog_snapshot.preference_document_revision,
        ),
    )
    assert (
        restored_catalog_snapshot.software_package_records
        == software_catalog_snapshot.software_package_records
    )
    assert software_registry_service.is_software_enabled(BASIC_NODES_BUNDLE)
