"""Verify environment snapshots retain the public preference contract."""

import pytest

from astrophoto.services.environment.service import EnvironmentSettingsService

pytestmark = pytest.mark.usefixtures("isolated_settings_home")


def test_environment_snapshot_preserves_wire_names_and_external_override(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "9123")
    environment_settings_service = EnvironmentSettingsService(8188, tmp_path)
    runtime_settings_manager = environment_settings_service.runtime_settings_manager
    runtime_settings_manager.ensure_runtime_document_files()
    runtime_settings_manager.update_preference_changes(
        {"hover_enabled": False, "max_edge": 1024, "conversion_workers": 2},
        0,
    )

    built_environment_snapshot = environment_settings_service.build_environment_snapshot()

    assert built_environment_snapshot.preference_document_revision == 1
    assert built_environment_snapshot.resolved_preference_values.is_hover_preview_enabled is False
    assert built_environment_snapshot.resolved_preference_values.preview_edge_limit_pixels == 1024
    assert built_environment_snapshot.resolved_preference_values.conversion_worker_count == 2
    assert "max_edge" in built_environment_snapshot.allowed_values_by_field_name
    assert "cache_bytes" in built_environment_snapshot.allowed_values_by_field_name
    assert "preview_edge_limit_pixels" not in built_environment_snapshot.allowed_values_by_field_name
    assert built_environment_snapshot.preference_sources_by_field_name["hover_enabled"] == "user"
    assert built_environment_snapshot.preference_sources_by_field_name["max_edge"] == "user"
    assert built_environment_snapshot.preference_sources_by_field_name["conversion_workers"] == "user"
    assert built_environment_snapshot.preference_sources_by_field_name["mcp_port"] == "external"
    assert built_environment_snapshot.resolved_preference_values.mcp_listener_port == 9123
    assert built_environment_snapshot.effective_preference_values.mcp_listener_port == 9123
    assert built_environment_snapshot.restart_required_field_names == []

    monkeypatch.delenv("ASTROPHOTO_MCP_PORT")
    restarted_environment_service = EnvironmentSettingsService(8188, tmp_path)
    restarted_environment_service.runtime_settings_manager.update_preference_changes({"mcp_port": 9000}, 1)
    pending_restart_snapshot = restarted_environment_service.build_environment_snapshot()
    assert pending_restart_snapshot.resolved_preference_values.mcp_listener_port == 9000
    assert pending_restart_snapshot.effective_preference_values.mcp_listener_port == 8765
    assert pending_restart_snapshot.preference_sources_by_field_name["mcp_port"] == "user"
    assert pending_restart_snapshot.restart_required_field_names == ["mcp_port"]
