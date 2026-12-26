"""Test settings ownership and failure ordering without a running host."""

import logging
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from astrophoto.core.config import RuntimeSettingsManager
from astrophoto.core.config.system import RuntimeSettingsBase
from astrophoto.core.errors.exceptions import AstroPhotoError, StartupConfigurationError

pytestmark = pytest.mark.usefixtures("isolated_settings_home")


def load_runtime_settings_manager(configuration_root_directory):
    """Load the manager without binding a service or a database.

    Args:
        configuration_root_directory: Settings directory containing test documents.
    """

    def validate_home_change(current_home_path, replacement_home_path):
        """Check which home directory the manager attempts to access.

        Args:
            current_home_path: Currently configured library directory.
            replacement_home_path: Proposed replacement library directory.
        """
        assert current_home_path == replacement_home_path == configuration_root_directory

    return RuntimeSettingsManager.load_runtime_manager(
        8188,
        configuration_root_directory=configuration_root_directory,
        replacement_home_validator=validate_home_change,
    )


def test_model_rejects_invalid_developer_default():
    """Invalid defaults must fail without explicit user input."""

    class InvalidDeveloperSettings(RuntimeSettingsBase):
        """Deliberately misdeclare a default to exercise strict validation."""

        conversion_worker_count: int = "4"

    with pytest.raises(ValidationError):
        InvalidDeveloperSettings()


def test_patch_preserves_other_sections_and_previous_revision(tmp_path):
    """A preview edit leaves the shared software and media values intact."""
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    initial_preference_document = runtime_settings_manager.set_software_executable_path("editor", "/opt/editor", 0)

    updated_preference_document = runtime_settings_manager.update_preference_changes({"max_edge": 1024}, 1)

    assert initial_preference_document.runtime_preview_preferences.preview_edge_limit_pixels == 512
    assert updated_preference_document.runtime_preview_preferences.preview_edge_limit_pixels == 1024
    assert updated_preference_document.runtime_media_preferences == initial_preference_document.runtime_media_preferences
    assert updated_preference_document.software_preferences_by_identifier["editor"].executable_file_path == "/opt/editor"
    assert updated_preference_document.preference_document_revision == initial_preference_document.preference_document_revision + 1
    assert load_runtime_settings_manager(tmp_path).current_saved_environment == updated_preference_document


def test_reset_preserves_software_and_external_port(tmp_path, monkeypatch):
    """Both reset paths must use the current revision and preserve locked settings."""
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "9123")
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    runtime_settings_manager.ensure_runtime_document_files()
    runtime_settings_manager.set_software_executable_path("editor", "/opt/editor", 0)
    runtime_settings_manager.update_preference_changes({"hover_enabled": False, "conversion_workers": 2}, 1)
    assert runtime_settings_manager.update_preference_changes({"hover_enabled": None}, 2).saved_preference_values.is_hover_preview_enabled
    assert runtime_settings_manager.current_saved_environment.saved_preference_values.conversion_worker_count == 2
    editable_preference_changes_by_wire_name = {
        preference_wire_name: None
        for preference_wire_name, preference_field_schema in runtime_settings_manager.build_preferences_schema().items()
        if not preference_field_schema["readOnly"]
    }
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        runtime_settings_manager.update_preference_changes(editable_preference_changes_by_wire_name, 2)
    saved_environment_snapshot = runtime_settings_manager.update_preference_changes(editable_preference_changes_by_wire_name, 3)
    assert saved_environment_snapshot.saved_preference_values == runtime_settings_manager.default_preference_values
    assert saved_environment_snapshot.software_preferences_by_identifier["editor"].executable_file_path == "/opt/editor"
    assert saved_environment_snapshot.preference_document_revision == 4
    assert runtime_settings_manager.get_runtime_settings().runtime_preference_document.runtime_mcp_preferences.mcp_listener_port == 8765
    assert runtime_settings_manager.startup_preference_values.mcp_listener_port == 9123
    assert load_runtime_settings_manager(tmp_path).current_saved_environment == saved_environment_snapshot


def test_preference_schema_describes_editable_fields(tmp_path):
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    preference_schema_mapping = runtime_settings_manager.build_preferences_schema()
    assert 1024 in preference_schema_mapping["max_edge"]["enum"]
    assert preference_schema_mapping["mcp_port"]["restart"] is True
    assert preference_schema_mapping["mcp_port"]["minimum"] == 1
    assert preference_schema_mapping["mcp_port"]["maximum"] == 65535
    validated_preference_document = runtime_settings_manager.validate_preference_changes({"max_edge": 1024})
    assert validated_preference_document.runtime_preview_preferences.preview_edge_limit_pixels == 1024


def test_media_listener_runs_only_after_successful_budget_commit(tmp_path):
    """A rejected or failed patch must leave disk, listeners and memory alone."""
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    runtime_settings_manager.ensure_runtime_document_files()
    committed_revision_worker_pairs = []
    runtime_settings_manager.register_media_listener(
        lambda effective_media_settings: committed_revision_worker_pairs.append(
            (
                runtime_settings_manager.current_saved_environment.preference_document_revision,
                effective_media_settings.conversion_worker_count,
            )
        )
    )
    original_document_bytes = runtime_settings_manager.preference_document_path.read_bytes()
    assert (
        runtime_settings_manager.validate_preference_changes({"conversion_workers": 3}).runtime_media_preferences.conversion_worker_count
        == 3
    )
    with pytest.raises(AstroPhotoError):
        runtime_settings_manager.update_preference_changes({"conversion_workers": True}, 0)
    with (
        patch(
            "astrophoto.core.filesystem.operations.write_atomic_bytes",
            side_effect=OSError,
        ),
        pytest.raises(StartupConfigurationError),
    ):
        runtime_settings_manager.update_preference_changes({"conversion_workers": 3}, 0)
    assert (
        runtime_settings_manager.current_saved_environment.preference_document_revision == 0
        and runtime_settings_manager.preference_document_path.read_bytes() == original_document_bytes
        and not committed_revision_worker_pairs
    )
    runtime_settings_manager.update_preference_changes({"conversion_workers": 3}, 0)
    runtime_settings_manager.update_preference_changes({"hover_enabled": False}, 1)
    assert committed_revision_worker_pairs == [(1, 3)]
    assert runtime_settings_manager.get_runtime_settings().effective_media_settings.conversion_worker_count == 3


def test_snapshot_and_schema_are_isolated_per_host(tmp_path):
    """Public dictionaries must not mutate either the writer or another host."""
    first_settings_manager = load_runtime_settings_manager(tmp_path / "first")
    second_settings_manager = load_runtime_settings_manager(tmp_path / "second")
    first_settings_manager.set_software_executable_path("editor", "/opt/editor", 0)
    first_preference_document = first_settings_manager.current_saved_environment
    with pytest.raises(TypeError):
        first_preference_document.software_preferences_by_identifier["editor"] = None
    with pytest.raises(ValidationError):
        first_preference_document.software_preferences_by_identifier["editor"].executable_file_path = "/opt/other"
    serialized_preference_document = first_preference_document.model_dump(by_alias=True, exclude_none=True)
    assert serialized_preference_document["software"] == {"editor": {"path": "/opt/editor"}}
    serialized_preference_document["software"].clear()
    preference_schema_mapping = first_settings_manager.build_preferences_schema()
    preference_schema_mapping["max_edge"]["enum"].clear()
    assert first_settings_manager.build_preferences_schema()["max_edge"]["enum"]
    assert (
        first_settings_manager.get_runtime_settings()
        .runtime_preference_document.software_preferences_by_identifier["editor"]
        .executable_file_path
        == "/opt/editor"
    )
    first_settings_manager.set_software_executable_path("editor", "/opt/new", 1)
    assert first_preference_document.software_preferences_by_identifier["editor"].executable_file_path == "/opt/editor"
    assert first_settings_manager.current_saved_environment.software_preferences_by_identifier["editor"].executable_file_path == "/opt/new"
    assert (
        second_settings_manager.current_saved_environment.preference_document_revision == 0
        and not second_settings_manager.current_saved_environment.software_preferences_by_identifier
    )
    assert not second_settings_manager.preference_document_path.exists()


def test_software_mutations_preserve_explicit_states(tmp_path):
    """Persist software switches and paths with revision checks and no-op writes."""
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    runtime_settings_manager.ensure_runtime_document_files()
    disabled_saved_environment = runtime_settings_manager.set_software_enabled_state("sdk", False, True, 0)
    assert (
        disabled_saved_environment.preference_document_revision == 1
        and disabled_saved_environment.software_preferences_by_identifier["sdk"].is_software_enabled is False
    )
    enabled_saved_environment = runtime_settings_manager.set_software_enabled_state("sdk", True, True, 1)
    assert (
        enabled_saved_environment.preference_document_revision == 2
        and enabled_saved_environment.software_preferences_by_identifier["sdk"].is_software_enabled is True
    )
    assert runtime_settings_manager.set_software_enabled_state("sdk", True, True, 2).preference_document_revision == 2

    preferences_with_executable_path = runtime_settings_manager.set_software_executable_path("sdk", "/opt/sdk", 2)
    assert (
        preferences_with_executable_path.preference_document_revision == 3
        and preferences_with_executable_path.software_preferences_by_identifier["sdk"].executable_file_path == "/opt/sdk"
    )
    assert runtime_settings_manager.set_software_executable_path("sdk", "/opt/sdk", 3).preference_document_revision == 3
    cleared_saved_environment = runtime_settings_manager.set_software_executable_path("sdk", None, 3)
    assert (
        cleared_saved_environment.preference_document_revision == 4
        and cleared_saved_environment.software_preferences_by_identifier["sdk"].executable_file_path == ""
    )
    assert cleared_saved_environment.software_preferences_by_identifier["sdk"].is_software_enabled is True
    assert runtime_settings_manager.set_software_enabled_state("unused", True, True, 4).preference_document_revision == 4
    assert runtime_settings_manager.set_software_executable_path("missing", None, 4).preference_document_revision == 4
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        runtime_settings_manager.set_software_executable_path("sdk", "/opt/stale", 3)
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        runtime_settings_manager.set_software_enabled_state("sdk", False, True, 3)
    assert load_runtime_settings_manager(tmp_path).current_saved_environment == cleared_saved_environment


def test_failed_listener_keeps_commit_and_redacts_error(tmp_path, caplog):
    """A receiver failure must not roll back or expose its private error text."""
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    runtime_settings_manager.ensure_runtime_document_files()
    listener_error_marker_value = "private-listener-token"
    applied_worker_counts = []

    def raise_media_listener_error(_effective_media_settings):
        """Simulate a failure containing private input."""
        raise RuntimeError(listener_error_marker_value)

    def record_applied_worker_count(effective_media_settings):
        """Record delivery after the first listener fails."""
        applied_worker_counts.append(effective_media_settings.conversion_worker_count)

    runtime_settings_manager.register_media_listener(raise_media_listener_error)
    runtime_settings_manager.register_media_listener(record_applied_worker_count)
    with caplog.at_level(logging.ERROR, logger="astrophoto.core.config.manager"):
        saved_environment_snapshot = runtime_settings_manager.update_preference_changes({"conversion_workers": 3}, 0)

    assert (
        saved_environment_snapshot.preference_document_revision == 1
        and saved_environment_snapshot.saved_preference_values.conversion_worker_count == 3
    )
    assert runtime_settings_manager.get_runtime_settings().effective_media_settings.conversion_worker_count == 3
    assert applied_worker_counts == [3]
    assert load_runtime_settings_manager(tmp_path).current_saved_environment == saved_environment_snapshot
    captured_log_records = [
        captured_log_record for captured_log_record in caplog.records if captured_log_record.name == "astrophoto.core.config.manager"
    ]
    assert any("revision 1" in captured_log_record.getMessage() for captured_log_record in captured_log_records)
    assert all(captured_log_record.exc_info is None for captured_log_record in captured_log_records)
    assert listener_error_marker_value not in caplog.text


def test_saved_library_selection_does_not_move_configuration_files(tmp_path, monkeypatch):
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    settings_root_directory = tmp_path / "settings"
    selected_library_path = tmp_path / "images"
    settings_root_directory.mkdir()
    preference_document_path = settings_root_directory / "preferences.toml"
    preference_document_path.write_text("[application]\ndata_home = '~/images'\n", encoding="utf8")

    runtime_settings_manager = load_runtime_settings_manager(settings_root_directory)
    runtime_settings_manager.ensure_runtime_document_files()

    assert runtime_settings_manager.get_runtime_settings().library_root_path == selected_library_path
    assert runtime_settings_manager.preference_document_path == preference_document_path
    assert (settings_root_directory / "system.toml").is_file()
    assert not selected_library_path.exists()


def test_invalid_port_override_never_replaces_saved_port(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "invalid")
    preference_document_path = tmp_path / "preferences.toml"
    preference_document_path.write_text("[mcp]\nport = 9164\n", encoding="utf8")
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    runtime_settings_manager.ensure_runtime_document_files()

    assert runtime_settings_manager.mcp_startup_configuration.mcp_runtime_settings is None
    assert runtime_settings_manager.build_preferences_schema()["mcp_port"]["readOnly"] is True
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT")
    assert load_runtime_settings_manager(tmp_path).startup_preference_values.mcp_listener_port == 9164
