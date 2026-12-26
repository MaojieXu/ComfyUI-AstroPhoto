"""Exercise full settings persistence without opening a database."""

import tomllib
from unittest.mock import patch

import pytest

from astrophoto.core.config.preferences import RuntimeSoftwarePreferences
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.environment import EnvironmentPreferencePatch
from astrophoto.services.environment.service import EnvironmentSettingsService

pytestmark = pytest.mark.usefixtures("isolated_settings_home")


def test_complete_documents_preserve_values_comments_and_revision(tmp_path, monkeypatch):
    """Upgrade partial files once, then boot again without any replacements."""
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "9876")
    system_settings_path = tmp_path / "system.toml"
    preference_document_path = tmp_path / "preferences.toml"
    system_settings_path.write_text(
        "# local settings\n[postgres]\nport_attempts = 5 # custom limit\n[logging]\nretained_sessions = 6\n[media]\nmax_workers = 2\n",
        encoding="utf8",
    )
    preference_document_path.write_text(
        "revision = 7\n[preview]\nhover_enabled = false # keep me\n[software]\n",
        encoding="utf8",
    )
    runtime_environment_service = EnvironmentSettingsService(8188, tmp_path)
    runtime_environment_service.runtime_settings_manager.software_bundle_preferences_by_identifier["example"] = RuntimeSoftwarePreferences(
        enabled=True, path=""
    )
    runtime_environment_service.runtime_settings_manager.ensure_runtime_document_files()

    for settings_document_path in (system_settings_path, preference_document_path):
        for document_text_line in settings_document_path.read_text(encoding="utf8").splitlines():
            if "=" in document_text_line:
                assert "#" in document_text_line and document_text_line.split("#")[-1].isascii()
    upgraded_system_settings_text = system_settings_path.read_text(encoding="utf8")
    assert "# local settings" in upgraded_system_settings_text
    assert "# custom limit" in upgraded_system_settings_text
    loaded_system_settings_values = tomllib.loads(upgraded_system_settings_text)
    assert loaded_system_settings_values["logging"]["retained_sessions"] == 6
    assert loaded_system_settings_values["media"]["max_workers"] == 2
    assert loaded_system_settings_values["image"] == {
        "dtype": "float32",
        "layout": "BHWC",
    }
    assert loaded_system_settings_values["protocol"] == {
        "api_version": 1,
        "node_sdk_version": 1,
    }
    assert loaded_system_settings_values["postgres"]["port_attempts"] == 5
    assert loaded_system_settings_values["zarr"] == {
        "compression_codec": "lz4",
        "compression_level": 1,
        "compression_shuffle": "bitshuffle",
    }
    loaded_preference_values = tomllib.loads(preference_document_path.read_text(encoding="utf8"))
    assert loaded_preference_values["revision"] == 7
    assert loaded_preference_values["software"]["example"] == {
        "enabled": True,
        "path": "",
    }
    assert loaded_preference_values["application"]["data_home"] == str(tmp_path)
    assert loaded_preference_values["mcp"]["port"] == 8765
    assert runtime_environment_service.runtime_settings_manager.startup_preference_values.mcp_listener_port == 9876
    assert (
        runtime_environment_service.runtime_settings_manager.current_saved_environment.software_preferences_by_identifier[
            "example"
        ].executable_file_path
        == ""
    )
    with patch(
        "astrophoto.core.filesystem.operations.write_atomic_bytes",
        side_effect=AssertionError,
    ):
        EnvironmentSettingsService(8188, tmp_path).runtime_settings_manager.ensure_runtime_document_files()

    runtime_environment_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=7, changes={"hover_enabled": None})
    )
    saved_preference_text = preference_document_path.read_text(encoding="utf8")
    assert "# keep me" in saved_preference_text
    assert tomllib.loads(saved_preference_text)["preview"]["hover_enabled"] is True
    assert tomllib.loads(saved_preference_text)["revision"] == 8
    assert system_settings_path.read_text(encoding="utf8") == upgraded_system_settings_text
    restored_environment_service = EnvironmentSettingsService(8188, tmp_path)
    assert restored_environment_service.build_environment_snapshot().preference_sources_by_field_name["hover_enabled"] == "default"


def test_first_boot_creates_system_and_preference_groups(tmp_path):
    """Generate both complete documents from an empty root without storage."""
    runtime_environment_service = EnvironmentSettingsService(8188, tmp_path)
    runtime_environment_service.runtime_settings_manager.ensure_runtime_document_files()
    system_settings_path = tmp_path / "system.toml"
    preference_document_path = tmp_path / "preferences.toml"
    assert {configuration_file_path.name for configuration_file_path in tmp_path.iterdir()} == {"preferences.toml", "system.toml"}
    system_settings_groups = tomllib.loads(system_settings_path.read_text(encoding="utf8"))
    assert {"image", "protocol", "postgres", "zarr", "logging", "cache", "media"} <= system_settings_groups.keys()
    assert system_settings_groups["preview"] == {
        "display_cache_bytes": 160 << 20,
        "resize_workers": 4,
        "stretch_curve_cache_entries": 64,
    }
    assert system_settings_groups["postgres"]["host"] == "127.0.0.1"
    assert system_settings_groups["postgres"]["auth"] == "scram-sha-256"
    saved_preference_groups = tomllib.loads(preference_document_path.read_text(encoding="utf8"))
    assert "zarr" not in saved_preference_groups
    assert saved_preference_groups["revision"] == 0
    assert saved_preference_groups["application"]["data_home"] == str(tmp_path)
    assert system_settings_groups["preview"].keys().isdisjoint(saved_preference_groups["preview"])
    assert saved_preference_groups["preview"]["node_auto_preview"] is True
    assert saved_preference_groups["media"]["conversion_workers"] == 4
    assert saved_preference_groups["mcp"]["port"] == 8765
    assert saved_preference_groups["software"] == {}


def test_startup_detects_late_edits_before_publishing(tmp_path):
    """Keep a manual system change made after loading but before storage opens."""
    runtime_environment_service = EnvironmentSettingsService(8188, tmp_path)
    system_settings_path = tmp_path / "system.toml"
    replacement_system_bytes = b"[postgres]\nport_attempts = 6\n"
    system_settings_path.write_bytes(replacement_system_bytes)
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        runtime_environment_service.runtime_settings_manager.ensure_runtime_document_files()
    assert (
        system_settings_path.read_bytes() == replacement_system_bytes
        and not runtime_environment_service.runtime_settings_manager.preference_document_path.exists()
    )


def test_manual_software_table_removal_conflicts_even_when_path_was_blank(tmp_path):
    """Do not silently reinsert a deleted automatic path under the same revision."""
    preference_document_path = tmp_path / "preferences.toml"
    preference_document_path.write_text('[software.editor]\npath = ""\n', encoding="utf8")
    runtime_environment_service = EnvironmentSettingsService(8188, tmp_path)
    runtime_environment_service.runtime_settings_manager.software_bundle_preferences_by_identifier["editor"] = RuntimeSoftwarePreferences(
        path=""
    )
    preference_document_path.write_bytes(b"# manual change\n")

    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        runtime_environment_service.runtime_settings_manager.ensure_runtime_document_files()

    assert preference_document_path.read_bytes() == b"# manual change\n"
    assert not (tmp_path / "system.toml").exists()


def test_inline_tables_remain_readable(tmp_path):
    """Preserve valid inline tables during backfill."""
    preference_document_path = tmp_path / "preferences.toml"
    preference_document_path.write_text("preview = {hover_enabled = false}\n", encoding="utf8")
    runtime_environment_service = EnvironmentSettingsService(8188, tmp_path)
    runtime_environment_service.runtime_settings_manager.ensure_runtime_document_files()
    loaded_preference_values = tomllib.loads(preference_document_path.read_text(encoding="utf8"))
    assert loaded_preference_values["preview"]["hover_enabled"] is False
    assert loaded_preference_values["preview"]["max_edge"] == 512


def test_registered_defaults_keep_manual_and_unloaded_software(tmp_path):
    """Only auto-detected executable paths should be blank after a save."""
    preference_document_path = tmp_path / "preferences.toml"
    preference_document_path.write_text(
        "[software.editor]\nenabled = false\n[software.unloaded]\npath = '/opt/unloaded'\n",
        encoding="utf8",
    )
    runtime_environment_service = EnvironmentSettingsService(8188, tmp_path)
    runtime_environment_service.runtime_settings_manager.software_bundle_preferences_by_identifier["editor"] = RuntimeSoftwarePreferences(
        enabled=True, path=""
    )
    runtime_environment_service.runtime_settings_manager.software_bundle_preferences_by_identifier["local"] = RuntimeSoftwarePreferences(
        enabled=True
    )
    runtime_environment_service.runtime_settings_manager.ensure_runtime_document_files()
    runtime_environment_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=0, changes={"hover_delay_ms": 300})
    )
    loaded_preference_values = tomllib.loads(preference_document_path.read_text(encoding="utf8"))
    assert loaded_preference_values["software"] == {
        "editor": {"enabled": False, "path": ""},
        "unloaded": {"path": "/opt/unloaded"},
        "local": {"enabled": True},
    }
    assert loaded_preference_values["preview"]["hover_delay_ms"] == 300
    assert loaded_preference_values["media"]["conversion_workers"] == 4
    assert loaded_preference_values["revision"] == 1
