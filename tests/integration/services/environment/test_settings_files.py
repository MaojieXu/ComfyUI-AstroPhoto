"""Verify settings ownership at the file, host, and database boundaries."""

import asyncio
import tomllib

import pytest
from sqlalchemy import text

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import load_runtime_settings
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.environment import EnvironmentPreferencePatch
from astrophoto.services.environment.service import EnvironmentSettingsService

pytestmark = pytest.mark.usefixtures("isolated_settings_home")


def test_preconfigured_first_boot_applies_limits_and_preserves_files(tmp_path, monkeypatch):
    """Use a real cluster and check both ends of the settings pipeline."""
    settings_home_root = tmp_path / ".astrophoto"
    settings_home_root.mkdir()
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(settings_home_root))
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    system_document_path = settings_home_root / "system.toml"
    settings_document_text = """# user settings
[postgres]
pool_size = 2
max_connections = 28
lock_timeout_seconds = 1.25
[media]
max_workers = 2
[logging]
retained_sessions = 6
[cache]
minimum_free_bytes = 1234
[preview]
display_cache_bytes = 4096
resize_workers = 2
stretch_curve_cache_entries = 3
"""
    system_document_path.write_text(settings_document_text, encoding="utf8")
    preferences_document_path = settings_home_root / "preferences.toml"
    preferences_document_path.write_text("[preview]\nhover_enabled = false\n[media]\nconversion_workers = 3\n", encoding="utf8")

    async def run_configured_startup(*, is_first_boot):
        """Change one preference on first boot and observe it on reopen.

        Args:
            is_first_boot: Whether this run creates the library and saves the preference.
        """
        environment_settings_service = EnvironmentSettingsService(8188)
        configured_host_application = AstroPhotoApplication(
            environment_settings_service.runtime_settings_manager.get_runtime_settings(),
            is_trusted_local_host=True,
            environment_settings_service=environment_settings_service,
        )
        await configured_host_application.start_application_lifecycle()
        try:
            assert configured_host_application.library_storage_manager.library_lifecycle_status == "ready"
            assert (
                configured_host_application.effective_runtime_settings.runtime_system_settings.runtime_cache_settings.minimum_free_bytes
                == 1234
            )
            assert (
                configured_host_application.effective_runtime_settings.runtime_system_settings.runtime_logging_settings.retained_session_log_count
                == 6
            )
            assert environment_settings_service.build_environment_snapshot().effective_preference_values.is_hover_preview_enabled is False
            with configured_host_application.library_storage_manager.acquire_library_service_binding() as active_library_binding:
                node_result_store = active_library_binding.active_library_services.canvas_result_cache.node_result_store
                assert node_result_store.preview_display_cache.display_budget_bytes == 4096
                assert node_result_store.preview_display_cache.stretch_curve_cache_entries == 3
                assert node_result_store.resize_worker_count == 2
                library_media_runtime = active_library_binding.active_library_services.library_media_runtime
                assert library_media_runtime.media_runtime_settings.media_worker_count == 2
                assert library_media_runtime.media_runtime_settings.conversion_worker_count == 3
                with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
                    assert database_read_session.scalar(text("SHOW max_connections")) == "28"
                    assert database_read_session.scalar(text("SHOW lock_timeout")) == "1250ms"
                    assert database_read_session.get_bind().pool.size() == 2
            if is_first_boot:
                environment_settings_service.save_environment_preferences(
                    EnvironmentPreferencePatch(expected_revision=0, changes={"hover_delay_ms": 300})
                )
            assert (
                configured_host_application.effective_runtime_settings.runtime_preference_document.runtime_preview_preferences.hover_delay_ms
                == 300
            )
            return configured_host_application.library_storage_manager.library_instance_identifier
        finally:
            await configured_host_application.close_application_lifecycle()

    first_library_id = asyncio.run(run_configured_startup(is_first_boot=True))
    assert first_library_id and asyncio.run(run_configured_startup(is_first_boot=False)) == first_library_id
    completed_system_document = system_document_path.read_text(encoding="utf8")
    assert "# user settings" in completed_system_document
    assert tomllib.loads(completed_system_document)["postgres"]["pool_size"] == 2
    assert tomllib.loads(completed_system_document)["image"]["layout"] == "BHWC"
    assert tomllib.loads(preferences_document_path.read_text(encoding="utf8"))["revision"] == 1


def test_stale_and_manual_edits_are_not_overwritten(tmp_path, monkeypatch):
    """Two separate snapshots must not clobber each other or a manual edit."""
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
    first_environment_service = EnvironmentSettingsService(8188)
    second_environment_service = EnvironmentSettingsService(8188)
    first_environment_service.runtime_settings_manager.ensure_runtime_document_files()
    first_environment_service.runtime_settings_manager.set_software_executable_path("siril", r"C:\Siril Folder\siril.exe", 0)
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        second_environment_service.runtime_settings_manager.set_software_executable_path("siril", "stale", 0)
    stored_preference_document = tomllib.loads(
        first_environment_service.runtime_settings_manager.preference_document_path.read_text(encoding="utf8")
    )
    assert stored_preference_document["software"]["siril"]["path"] == r"C:\Siril Folder\siril.exe"
    first_environment_service.runtime_settings_manager.preference_document_path.write_text(
        "revision = 1\n[preview]\nhover_enabled = false", encoding="utf8"
    )
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        first_environment_service.runtime_settings_manager.set_software_executable_path("siril", "stale", 1)
    assert load_runtime_settings().runtime_preference_document.runtime_preview_preferences.is_hover_preview_enabled is False
