"""Test settings ownership and failure ordering without a running host."""

import logging
import tomllib
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from astrophoto.core.config import RuntimeAppSettings, RuntimeSettingsManager
from astrophoto.core.config.preferences import RuntimePreferenceSettings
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


def test_explicit_settings_reject_relative_home(tmp_path):
    """Direct construction must enforce the same root boundary as startup."""
    with pytest.raises(ValidationError):
        RuntimeAppSettings(library_root_path=tmp_path.relative_to(tmp_path.parent))


def test_patch_reuses_unmodified_sections_and_keeps_old_revision(tmp_path):
    """A preview edit leaves the shared software and media values intact."""
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    initial_preference_document = runtime_settings_manager.set_software_executable_path("editor", "/opt/editor", 0)

    updated_preference_document = runtime_settings_manager.update_preference_changes({"max_edge": 1024}, 1)

    assert initial_preference_document.runtime_preview_preferences.preview_edge_limit_pixels == 512
    assert updated_preference_document.runtime_preview_preferences.preview_edge_limit_pixels == 1024
    assert updated_preference_document.runtime_media_preferences is initial_preference_document.runtime_media_preferences
    assert (
        updated_preference_document.software_preferences_by_identifier
        is initial_preference_document.software_preferences_by_identifier
    )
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
    assert runtime_settings_manager.update_preference_changes(
        {"hover_enabled": None}, 2
    ).saved_preference_values.is_hover_preview_enabled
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
    assert (
        runtime_settings_manager.get_runtime_settings().runtime_preference_document.runtime_mcp_preferences.mcp_listener_port
        == 8765
    )
    assert runtime_settings_manager.startup_preference_values.mcp_listener_port == 9123
    assert load_runtime_settings_manager(tmp_path).current_saved_environment == saved_environment_snapshot


def test_preference_patch_and_schema_keep_existing_wire_names(tmp_path):
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    preference_schema_mapping = runtime_settings_manager.build_preferences_schema()
    assert "max_edge" in preference_schema_mapping and "preview_edge_limit_pixels" not in preference_schema_mapping
    assert "mcp_port" in preference_schema_mapping and "mcp_listener_port" not in preference_schema_mapping
    assert preference_schema_mapping["mcp_port"]["restart"] is True
    preference_wire_values = runtime_settings_manager.default_preference_values.model_dump(by_alias=True)
    assert set(preference_wire_values) == {
        "data_home",
        "hover_enabled",
        "node_auto_preview",
        "hover_delay_ms",
        "max_edge",
        "cache_bytes",
        "conversion_workers",
        "conversion_memory_bytes",
        "max_decoded_bytes",
        "mcp_port",
    }
    assert "preview_edge_limit_pixels" in RuntimePreferenceSettings.allowed_preference_field_values
    assert "max_edge" not in RuntimePreferenceSettings.allowed_preference_field_values
    with pytest.raises(AstroPhotoError, match="INVALID_REQUEST"):
        runtime_settings_manager.validate_preference_changes({"preview_edge_limit_pixels": 1024})
    with pytest.raises(AstroPhotoError, match="INVALID_REQUEST"):
        runtime_settings_manager.validate_preference_changes({"mcp_listener_port": 9000})
    validated_preference_document = runtime_settings_manager.validate_preference_changes({"max_edge": 1024})
    assert validated_preference_document.runtime_preview_preferences.preview_edge_limit_pixels == 1024


def test_runtime_documents_preserve_existing_toml_names_and_comments(tmp_path):
    system_document_path = tmp_path / "system.toml"
    preference_document_path = tmp_path / "preferences.toml"
    system_document_path.write_text(
        "# system settings\n"
        "[image]\n"
        "dtype = 'float32' # image setting\n"
        "[postgres]\n"
        "port_attempts = 5 # postgres setting\n"
        "[zarr]\n"
        "format = 3 # zarr setting\n"
        "[logging]\n"
        "retained_sessions = 6 # logging setting\n"
        "[media]\n"
        "max_workers = 2 # media setting\n",
        encoding="utf8",
    )
    preference_document_path.write_text(
        "revision = 7\n"
        "[preview]\n"
        "hover_enabled = false # preview setting\n"
        "[software]\n",
        encoding="utf8",
    )

    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    runtime_settings_manager.ensure_runtime_document_files()

    loaded_system_settings_values = tomllib.loads(system_document_path.read_text(encoding="utf8"))
    assert loaded_system_settings_values["image"] == {"dtype": "float32", "layout": "BHWC"}
    assert loaded_system_settings_values["protocol"] == {"api_version": 1, "node_sdk_version": 1}
    assert loaded_system_settings_values["postgres"]["port_attempts"] == 5
    assert loaded_system_settings_values["zarr"]["format"] == 3
    assert loaded_system_settings_values["logging"]["retained_sessions"] == 6
    assert loaded_system_settings_values["media"]["max_workers"] == 2
    assert "runtime_image_settings" not in loaded_system_settings_values
    system_document_text = system_document_path.read_text(encoding="utf8")
    for expected_document_comment in ("# system settings", "# image setting", "# postgres setting", "# zarr setting"):
        assert expected_document_comment in system_document_text

    loaded_preference_values = tomllib.loads(preference_document_path.read_text(encoding="utf8"))
    assert loaded_preference_values["revision"] == 7
    assert loaded_preference_values["application"]["data_home"] == str(tmp_path)
    assert loaded_preference_values["preview"]["hover_enabled"] is False
    assert loaded_preference_values["preview"]["max_edge"] == 512
    assert loaded_preference_values["preview"]["cache_bytes"] == 32 * 1024**2
    assert loaded_preference_values["media"]["conversion_workers"] == 4
    assert loaded_preference_values["mcp"]["port"] == 8765
    assert "preference_document_revision" not in loaded_preference_values

    loaded_runtime_settings = runtime_settings_manager.get_runtime_settings()
    loaded_system_settings = loaded_runtime_settings.runtime_system_settings
    assert loaded_system_settings.runtime_image_settings.pixel_dtype_name == "float32"
    assert loaded_system_settings.runtime_postgres_settings.listener_port_attempt_count == 5
    assert loaded_system_settings.runtime_zarr_settings.zarr_format_version == 3
    assert loaded_system_settings.runtime_logging_settings.retained_session_log_count == 6
    assert loaded_system_settings.media_runtime_limits.media_worker_count == 2
    loaded_preference_file = loaded_runtime_settings.runtime_preference_document
    assert loaded_preference_file.preference_document_revision == 7
    assert loaded_preference_file.runtime_preview_preferences.is_hover_preview_enabled is False

    updated_preference_document = runtime_settings_manager.update_preference_changes(
        {"max_edge": 1024, "hover_enabled": None}, 7
    )
    assert updated_preference_document.preference_document_revision == 8
    assert updated_preference_document.runtime_preview_preferences.preview_edge_limit_pixels == 1024
    assert updated_preference_document.runtime_preview_preferences.is_hover_preview_enabled is True
    updated_preference_values = tomllib.loads(preference_document_path.read_text(encoding="utf8"))
    assert updated_preference_values["revision"] == 8
    assert updated_preference_values["preview"]["max_edge"] == 1024
    assert updated_preference_values["preview"]["hover_enabled"] is True
    assert "# preview setting" in preference_document_path.read_text(encoding="utf8")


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
        runtime_settings_manager.validate_preference_changes(
            {"conversion_workers": 3}
        ).runtime_media_preferences.conversion_worker_count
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
    assert isinstance(first_settings_manager, RuntimeSettingsManager)
    first_settings_manager.set_software_executable_path("editor", "/opt/editor", 0)
    first_runtime_snapshot = first_settings_manager.get_runtime_settings()
    first_preference_document = first_settings_manager.current_saved_environment
    assert first_runtime_snapshot is first_settings_manager.get_runtime_settings()
    assert first_runtime_snapshot.runtime_preference_document is first_preference_document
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
    assert (
        first_settings_manager.current_saved_environment.software_preferences_by_identifier["editor"].executable_file_path
        == "/opt/new"
    )
    assert (
        second_settings_manager.current_saved_environment.preference_document_revision == 0
        and not second_settings_manager.current_saved_environment.software_preferences_by_identifier
    )
    assert not second_settings_manager.preference_document_path.exists()


def test_media_resolution_retains_operator_limits(tmp_path):
    """Resolve effective media from system limits and saved conversion preferences."""
    (tmp_path / "system.toml").write_text("[media]\nmax_workers = 2\nconversion_buffer_factor = 3\n", encoding="utf8")
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    runtime_settings_manager.ensure_runtime_document_files()
    conversion_memory_budget_bytes = 4 * 1024**3
    decoded_image_limit_bytes = 1024**3
    saved_environment_snapshot = runtime_settings_manager.update_preference_changes(
        {
            "conversion_workers": 6,
            "conversion_memory_bytes": conversion_memory_budget_bytes,
            "max_decoded_bytes": decoded_image_limit_bytes,
        },
        0,
    )
    effective_media_settings = runtime_settings_manager.get_runtime_settings().effective_media_settings
    assert saved_environment_snapshot.preference_document_revision == 1
    assert effective_media_settings.media_worker_count == 2
    assert effective_media_settings.conversion_buffer_factor == 3
    assert effective_media_settings.conversion_worker_count == 6
    assert effective_media_settings.conversion_memory_bytes == conversion_memory_budget_bytes
    assert effective_media_settings.max_decoded_bytes == decoded_image_limit_bytes
    assert effective_media_settings.import_pixel_budget_bytes == conversion_memory_budget_bytes // 2 // 3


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
    assert len(captured_log_records) == 1
    assert captured_log_records[0].exc_info is None
    assert captured_log_records[0].getMessage() == "Media settings notification failed at revision 1"
    assert listener_error_marker_value not in caplog.text


def test_saved_library_selection_does_not_move_configuration_files(tmp_path, monkeypatch):
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    settings_root_directory = tmp_path / "settings"
    selected_library_path = tmp_path / "images"
    settings_root_directory.mkdir()
    preference_document_path = settings_root_directory / "preferences.toml"
    preference_document_path.write_text(f"[application]\ndata_home = '{selected_library_path}'\n", encoding="utf8")

    runtime_settings_manager = load_runtime_settings_manager(settings_root_directory)
    runtime_settings_manager.ensure_runtime_document_files()

    assert runtime_settings_manager.get_runtime_settings().library_root_path == selected_library_path
    assert runtime_settings_manager.preference_document_path == preference_document_path
    assert (settings_root_directory / "system.toml").is_file()
    assert not selected_library_path.exists()


def test_invalid_port_override_never_replaces_saved_port(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "invalid")
    runtime_settings_manager = load_runtime_settings_manager(tmp_path)
    runtime_settings_manager.ensure_runtime_document_files()

    assert runtime_settings_manager.startup_preference_values.mcp_listener_port == 0
    assert runtime_settings_manager.build_preferences_schema()["mcp_port"]["readOnly"] is True
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT")
    assert load_runtime_settings_manager(tmp_path).startup_preference_values.mcp_listener_port == 8765
