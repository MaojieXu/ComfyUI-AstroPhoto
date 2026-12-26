"""Verify environment preferences, lifecycle transitions and diagnostics."""

import asyncio
import socket
import tomllib
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import numpy
import pytest
from astropy.io import fits
from filelock import FileLock

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import load_runtime_settings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, StartupConfigurationError
from astrophoto.mcp.lifecycle import McpListenerController
from astrophoto.schemas.environment import EnvironmentPreferencePatch
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto.services.environment import diagnostics
from astrophoto.services.environment.service import EnvironmentSettingsService
from astrophoto.services.media import decoding
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import publication

pytestmark = pytest.mark.usefixtures("isolated_settings_home")


def test_node_preview_keeps_explicit_opt_out_until_reset(tmp_path):
    environment_settings_service = EnvironmentSettingsService(8188, tmp_path / ".astrophoto")
    assert environment_settings_service.runtime_settings_manager.get_runtime_settings().library_root_path == tmp_path / ".astrophoto"
    environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=0, changes={"max_edge": 1024})
    )
    environment_settings_service = EnvironmentSettingsService(8188, tmp_path / ".astrophoto")
    assert (
        environment_settings_service.build_environment_snapshot().effective_preference_values.is_node_auto_preview_enabled
        is True
    )
    environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=1, changes={"node_auto_preview": False})
    )
    environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=2, changes={"max_edge": 2048})
    )
    environment_settings_service = EnvironmentSettingsService(8188, tmp_path / ".astrophoto")
    assert (
        environment_settings_service.build_environment_snapshot().effective_preference_values.is_node_auto_preview_enabled
        is False
    )
    assert environment_settings_service.build_environment_snapshot().preference_sources_by_field_name["node_auto_preview"] == "user"
    environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=3, changes={"node_auto_preview": None})
    )
    restored_preference_state = EnvironmentSettingsService(8188, tmp_path / ".astrophoto").build_environment_snapshot()
    assert restored_preference_state.effective_preference_values.is_node_auto_preview_enabled is True
    assert restored_preference_state.preference_sources_by_field_name["node_auto_preview"] == "default"


def test_restart_applies_and_restores_library_root_and_mcp_port(tmp_path):
    alternate_library_root = tmp_path / "other"

    async def run_environment_scenario():
        """Switch libraries twice while retaining the original settings root."""
        observed_library_ids = []
        for startup_attempt_index in range(3):
            environment_settings_service = EnvironmentSettingsService(8188)
            assert (
                environment_settings_service.runtime_settings_manager.startup_preference_values.mcp_listener_port
                == [8765, 9000, 8765][startup_attempt_index]
            )
            assert (
                environment_settings_service.runtime_settings_manager.get_runtime_settings().library_root_path
                == [tmp_path / ".astrophoto", alternate_library_root, tmp_path / ".astrophoto"][startup_attempt_index]
            )
            configured_host_application = AstroPhotoApplication(
                environment_settings_service.runtime_settings_manager.get_runtime_settings(),
                is_trusted_local_host=True,
                environment_settings_service=environment_settings_service,
            )
            await configured_host_application.start_application_lifecycle()
            try:
                assert configured_host_application.library_storage_manager.library_lifecycle_status == "ready"
                observed_library_ids.append(configured_host_application.library_storage_manager.library_instance_identifier)
                if startup_attempt_index < 2:
                    replacement_field_values = (
                        {"data_home": str(alternate_library_root), "mcp_port": 9000}
                        if not startup_attempt_index
                        else {"data_home": None, "mcp_port": None}
                    )
                    environment_save_result = environment_settings_service.save_environment_preferences(
                        EnvironmentPreferencePatch(expected_revision=startup_attempt_index, changes=replacement_field_values)
                    )
                    assert set(environment_save_result.restart_required_field_names) == set(replacement_field_values)
                    assert environment_save_result.effective_preference_values.library_root_path == str(
                        configured_host_application.effective_runtime_settings.library_root_path
                    )
                    if not startup_attempt_index:
                        assert not alternate_library_root.exists()
            finally:
                await configured_host_application.close_application_lifecycle()
        assert observed_library_ids[0] == observed_library_ids[2] != observed_library_ids[1]

    asyncio.run(run_environment_scenario())


def test_environment_busy_library_can_be_replaced(tmp_path):
    busy_library_root = tmp_path / "busy"
    environment_settings_service = EnvironmentSettingsService(8188)
    environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(
            expected_revision=0, changes={"data_home": str(busy_library_root), "conversion_workers": 2}
        )
    )

    async def run_environment_scenario():
        """Reset a busy library selection without opening the database."""
        active_environment_service = EnvironmentSettingsService(8188)
        configured_host_application = AstroPhotoApplication(
            active_environment_service.runtime_settings_manager.get_runtime_settings(),
            is_trusted_local_host=True,
            environment_settings_service=active_environment_service,
        )
        await configured_host_application.start_application_lifecycle()
        try:
            assert configured_host_application.library_storage_manager.library_lifecycle_status == "unavailable"
            assert not active_environment_service.read_environment_details(None).library_storage_totals["can_open"]
            active_environment_service.save_environment_preferences(
                EnvironmentPreferencePatch(expected_revision=1, changes={"data_home": None})
            )
        finally:
            await configured_host_application.close_application_lifecycle()

    with FileLock(str(busy_library_root) + ".lock"):
        asyncio.run(run_environment_scenario())
    assert EnvironmentSettingsService(8188).runtime_settings_manager.get_runtime_settings().library_root_path == tmp_path / ".astrophoto"


def test_media_budget_uses_saved_limits_without_persisting_process_overrides(tmp_path, monkeypatch):
    settings_home_root = tmp_path / "library"
    settings_home_root.mkdir()
    (settings_home_root / "system.toml").write_text("[media]\nmax_workers = 2\nconversion_buffer_factor = 3\n", encoding="utf8")
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(settings_home_root))
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "9123")
    environment_settings_service = EnvironmentSettingsService(8188)
    environment_settings_service.runtime_settings_manager.ensure_runtime_document_files()
    conversion_memory_bytes = 4 * 1024**3
    preference_field_changes = {"conversion_workers": 6, "conversion_memory_bytes": conversion_memory_bytes, "max_decoded_bytes": 1024**3}

    environment_save_result = environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=0, changes=preference_field_changes)
    )

    assert environment_settings_service.build_environment_snapshot() == environment_save_result
    assert environment_save_result.preference_document_revision == 1 and environment_save_result.restart_required_field_names == []
    assert (
        environment_save_result.effective_preference_values.mcp_listener_port == 9123
        and environment_settings_service.runtime_settings_manager.current_saved_environment.saved_preference_values.mcp_listener_port == 8765
    )
    assert (
        environment_save_result.effective_preference_values.conversion_worker_count == 6
        and environment_settings_service.runtime_settings_manager.startup_preference_values.conversion_worker_count == 4
    )
    assert dict(environment_settings_service.runtime_settings_manager.external_process_overrides) == {
        "data_home": str(settings_home_root),
        "mcp_port": 9123,
    }
    assert (
        environment_save_result.preference_sources_by_field_name["mcp_port"]
        == environment_save_result.preference_sources_by_field_name["data_home"]
        == "external"
    )
    assert all(
        environment_save_result.preference_sources_by_field_name[preference_field_name] == "user"
        for preference_field_name in preference_field_changes
    )
    assert (
        environment_save_result.decoded_pixel_limit_bytes
        == environment_settings_service.runtime_settings_manager.get_runtime_settings().effective_media_settings.import_pixel_budget_bytes
        == conversion_memory_bytes // 2 // 3
    )
    saved_preference_document = tomllib.loads(
        environment_settings_service.runtime_settings_manager.preference_document_path.read_text(encoding="utf8")
    )
    assert saved_preference_document["revision"] == 1 and saved_preference_document["mcp"]["port"] == 8765
    assert (
        saved_preference_document["application"]["data_home"] == str(settings_home_root)
        and saved_preference_document["media"] == preference_field_changes
    )
    restarted_environment_service = EnvironmentSettingsService(8188)
    assert (
        restarted_environment_service.runtime_settings_manager.startup_preference_values.mcp_listener_port == 9123
        and restarted_environment_service.runtime_settings_manager.startup_preference_values.conversion_worker_count == 6
    )
    assert (
        restarted_environment_service.build_environment_snapshot().decoded_pixel_limit_bytes
        == environment_save_result.decoded_pixel_limit_bytes
    )


def test_busy_mcp_port_reports_conflict_and_resets_after_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "data"))

    async def run_environment_scenario(occupied_listener_port):
        """Check port conflicts and deferred reset in one listener lifetime.

        Args:
            occupied_listener_port: Port held by the test socket.
        """
        environment_settings_service = EnvironmentSettingsService(8188)
        environment_settings_service.save_environment_preferences(
            EnvironmentPreferencePatch(expected_revision=0, changes={"mcp_port": occupied_listener_port})
        )
        restarted_environment_service = EnvironmentSettingsService(8188)
        local_mcp_listener = McpListenerController(
            is_trusted_local=True,
            configured_listener_port=(
                restarted_environment_service.runtime_settings_manager.startup_preference_values.mcp_listener_port
            ),
        )
        try:
            await local_mcp_listener.retry_listener_startup()
            assert local_mcp_listener.read_listener_summary().listener_reason_code == "port_in_use"
            restarted_environment_service.save_environment_preferences(
                EnvironmentPreferencePatch(expected_revision=1, changes={"mcp_port": None})
            )
            assert (
                restarted_environment_service.build_environment_snapshot().effective_preference_values.mcp_listener_port
                == occupied_listener_port
            )
        finally:
            await local_mcp_listener.close_listener_controller()

    with socket.socket() as occupied_port_socket:
        occupied_port_socket.bind(("127.0.0.1", 0))
        occupied_port_socket.listen()
        asyncio.run(run_environment_scenario(occupied_port_socket.getsockname()[1]))
    assert EnvironmentSettingsService(8188).runtime_settings_manager.startup_preference_values.mcp_listener_port == 8765


def test_environment_details_report_disk_capacity_database_connectivity_and_size(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    monkeypatch.setattr(
        diagnostics.shutil,
        "disk_usage",
        lambda library_root_path: SimpleNamespace(total=4096, free=1024),
    )
    environment_settings_service = EnvironmentSettingsService(8188)
    configured_host_application = AstroPhotoApplication(
        environment_settings_service.runtime_settings_manager.get_runtime_settings(),
        is_trusted_local_host=True,
        environment_settings_service=environment_settings_service,
    )

    async def run_environment_scenario():
        """Read storage capacity and database diagnostics from the active library."""
        await configured_host_application.start_application_lifecycle()
        try:
            with configured_host_application.library_storage_manager.acquire_library_service_binding() as active_library_binding:
                environment_details_result = environment_settings_service.read_environment_details(
                    active_library_binding.active_library_services.library_media_runtime
                )
        finally:
            await configured_host_application.close_application_lifecycle()
        return environment_details_result

    environment_details_result = asyncio.run(run_environment_scenario())

    assert environment_details_result.library_storage_totals["total"] == 4096
    assert environment_details_result.library_storage_totals["free"] == 1024
    assert environment_details_result.library_storage_totals["registered"] == 0
    assert environment_details_result.storage_dependency_report.is_postgres_connected is True
    assert environment_details_result.storage_dependency_report.database_size_bytes > 0


@pytest.mark.parametrize("invalid_location_case", ["existing", "nested", "parent", "relative"])
def test_invalid_root_preserves_existing_directories(tmp_path, invalid_location_case):
    environment_settings_service = EnvironmentSettingsService(8188)
    previous_saved_environment = environment_settings_service.runtime_settings_manager.current_saved_environment
    alternate_library_root = tmp_path / "unrelated"
    alternate_library_root.mkdir()
    protected_file_path = alternate_library_root / "source.txt"
    protected_file_path.write_bytes(b"keep")
    replacement_field_values = {
        "existing": str(alternate_library_root),
        "nested": str(environment_settings_service.runtime_settings_manager.get_runtime_settings().library_root_path / "nested"),
        "parent": str(environment_settings_service.runtime_settings_manager.preference_document_path.parent.parent),
        "relative": "relative",
    }

    with pytest.raises(AstroPhotoError) as preference_update_error:
        environment_settings_service.save_environment_preferences(
            EnvironmentPreferencePatch(
                expected_revision=0, changes={"data_home": replacement_field_values[invalid_location_case]}
            )
        )

    assert preference_update_error.value.application_error_code is ApplicationErrorCode.INVALID_REQUEST
    assert environment_settings_service.runtime_settings_manager.current_saved_environment == previous_saved_environment
    assert protected_file_path.read_bytes() == b"keep"
    assert not environment_settings_service.runtime_settings_manager.preference_document_path.exists()


@pytest.mark.parametrize(
    "preference_field_changes",
    [
        pytest.param({"unknown": None}, id="unknown-field"),
        pytest.param({"data_home": None}, id="external-library"),
        pytest.param({"mcp_port": 8188}, id="http-port-conflict"),
        pytest.param({"max_edge": 128}, id="unsupported-choice"),
        pytest.param({"preview_compute_factor": 1}, id="obsolete-field-one"),
        pytest.param({"preview_compute_factor": 2}, id="obsolete-field-two"),
        pytest.param({"conversion_workers": True}, id="bool-as-worker-count"),
    ],
)
def test_invalid_environment_change_preserves_initial_state(tmp_path, monkeypatch, preference_field_changes):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    previous_saved_environment = environment_settings_service.runtime_settings_manager.current_saved_environment

    with pytest.raises(AstroPhotoError) as preference_update_error:
        environment_settings_service.save_environment_preferences(
            EnvironmentPreferencePatch(expected_revision=0, changes=preference_field_changes)
        )

    assert preference_update_error.value.application_error_code is ApplicationErrorCode.INVALID_REQUEST
    assert preference_update_error.value.public_error_details is None
    assert environment_settings_service.runtime_settings_manager.current_saved_environment == previous_saved_environment
    assert not environment_settings_service.runtime_settings_manager.preference_document_path.exists()


def test_failed_environment_write_preserves_snapshot_and_allows_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    previous_saved_environment = environment_settings_service.runtime_settings_manager.current_saved_environment

    with patch("astrophoto.core.filesystem.operations.write_atomic_bytes", side_effect=OSError):
        with pytest.raises(StartupConfigurationError) as preference_update_error:
            environment_settings_service.save_environment_preferences(
                EnvironmentPreferencePatch(expected_revision=0, changes={"max_edge": 256})
            )

    assert preference_update_error.value.application_error_code is ApplicationErrorCode.CONFIGURATION_ERROR
    assert preference_update_error.value.failure_diagnostic_evidence.failure_observation_stage == "environment"
    assert preference_update_error.value.failure_diagnostic_evidence.failure_reason_code == "write_failed"
    assert environment_settings_service.runtime_settings_manager.current_saved_environment == previous_saved_environment
    assert not environment_settings_service.runtime_settings_manager.preference_document_path.exists()

    committed_preference_state = environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=0, changes={"max_edge": 256})
    )

    assert committed_preference_state.preference_document_revision == 1
    assert committed_preference_state.resolved_preference_values.preview_edge_limit_pixels == 256
    assert EnvironmentSettingsService(8188).build_environment_snapshot().resolved_preference_values.preview_edge_limit_pixels == 256


def test_corrupt_preferences_fail_startup_without_rewrite(tmp_path, monkeypatch):
    settings_home_root = tmp_path / "library"
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(settings_home_root))
    settings_home_root.mkdir()
    preference_file_path = settings_home_root / "preferences.toml"
    preference_file_path.write_bytes(b"broken")

    with pytest.raises(StartupConfigurationError) as preference_update_error:
        EnvironmentSettingsService(8188)

    assert preference_update_error.value.application_error_code is ApplicationErrorCode.CONFIGURATION_ERROR
    assert preference_update_error.value.failure_diagnostic_evidence.failure_reason_code == "invalid_preferences"
    assert preference_file_path.read_bytes() == b"broken"


def test_software_path_revisions_record_only_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=0, changes={"max_edge": 1024})
    )
    environment_settings_service.runtime_settings_manager.set_software_enabled_state("sdk", False, True, 1)

    first_software_preferences = environment_settings_service.runtime_settings_manager.set_software_executable_path(
        "first", "/opt/first", 2
    )
    siril_software_preferences = environment_settings_service.runtime_settings_manager.set_software_executable_path(
        "siril", "/opt/siril", 3
    )

    assert (
        first_software_preferences.preference_document_revision,
        first_software_preferences.saved_preference_values.preview_edge_limit_pixels,
        first_software_preferences.software_preferences_by_identifier["sdk"].is_software_enabled,
    ) == (
        3,
        1024,
        False,
    )
    assert first_software_preferences.software_preferences_by_identifier["first"].executable_file_path == "/opt/first"
    assert "siril" not in first_software_preferences.software_preferences_by_identifier
    assert siril_software_preferences.preference_document_revision == 4
    assert siril_software_preferences.software_preferences_by_identifier["first"].executable_file_path == "/opt/first"
    assert siril_software_preferences.software_preferences_by_identifier["siril"].executable_file_path == "/opt/siril"
    with pytest.raises(AstroPhotoError) as preference_update_error:
        environment_settings_service.runtime_settings_manager.set_software_executable_path("siril", "/opt/stale", 3)
    assert preference_update_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    assert environment_settings_service.runtime_settings_manager.current_saved_environment == siril_software_preferences
    assert (
        environment_settings_service.runtime_settings_manager.set_software_executable_path(
            "siril", "/opt/siril", 4
        ).preference_document_revision
        == 4
    )
    assert (
        environment_settings_service.runtime_settings_manager.set_software_executable_path(
            "missing", None, 4
        ).preference_document_revision
        == 4
    )


def test_unrelated_environment_change_preserves_software_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=0, changes={"max_edge": 1024})
    )
    environment_settings_service.runtime_settings_manager.set_software_enabled_state("sdk", False, True, 1)
    environment_settings_service.runtime_settings_manager.set_software_executable_path("first", "/opt/first", 2)
    environment_settings_service.runtime_settings_manager.set_software_executable_path("siril", "/opt/siril", 3)

    committed_preference_state = environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=4, changes={"hover_enabled": False})
    )
    restored_preference_state = EnvironmentSettingsService(8188).runtime_settings_manager.current_saved_environment

    assert committed_preference_state.preference_document_revision == 5
    assert restored_preference_state.preference_document_revision == 5
    assert restored_preference_state.saved_preference_values.preview_edge_limit_pixels == 1024
    assert restored_preference_state.saved_preference_values.is_hover_preview_enabled is False
    assert restored_preference_state.software_preferences_by_identifier["sdk"].is_software_enabled is False
    assert restored_preference_state.software_preferences_by_identifier["first"].executable_file_path == "/opt/first"
    assert restored_preference_state.software_preferences_by_identifier["siril"].executable_file_path == "/opt/siril"


def test_clearing_software_path_preserves_other_values(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=0, changes={"max_edge": 1024})
    )
    environment_settings_service.runtime_settings_manager.set_software_enabled_state("sdk", False, True, 1)
    environment_settings_service.runtime_settings_manager.set_software_executable_path("first", "/opt/first", 2)
    environment_settings_service.runtime_settings_manager.set_software_executable_path("siril", "/opt/siril", 3)
    previous_saved_environment = environment_settings_service.runtime_settings_manager.current_saved_environment

    committed_preference_state = environment_settings_service.runtime_settings_manager.set_software_executable_path("first", None, 4)

    assert committed_preference_state.preference_document_revision == 5
    assert committed_preference_state.saved_preference_values == previous_saved_environment.saved_preference_values
    assert (
        committed_preference_state.software_preferences_by_identifier["sdk"]
        == previous_saved_environment.software_preferences_by_identifier["sdk"]
    )
    assert committed_preference_state.software_preferences_by_identifier["first"].executable_file_path == ""
    assert committed_preference_state.software_preferences_by_identifier["siril"].executable_file_path == "/opt/siril"
    assert EnvironmentSettingsService(8188).runtime_settings_manager.current_saved_environment == committed_preference_state


def test_failed_software_path_write_preserves_saved_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    environment_settings_service.save_environment_preferences(
        EnvironmentPreferencePatch(expected_revision=0, changes={"max_edge": 1024})
    )
    committed_preference_state = environment_settings_service.runtime_settings_manager.set_software_executable_path(
        "siril", "/opt/siril", 1
    )

    with patch("astrophoto.core.filesystem.operations.write_atomic_bytes", side_effect=OSError):
        with pytest.raises(StartupConfigurationError) as preference_update_error:
            environment_settings_service.runtime_settings_manager.set_software_executable_path("other", "/opt/other", 2)

    assert preference_update_error.value.application_error_code is ApplicationErrorCode.CONFIGURATION_ERROR
    assert environment_settings_service.runtime_settings_manager.current_saved_environment == committed_preference_state
    assert EnvironmentSettingsService(8188).runtime_settings_manager.current_saved_environment == committed_preference_state


@pytest.mark.parametrize("planned_import_action", ["copy", "to_fits"])
def test_queued_conversion_keeps_original_limits(media_runtime_factory, tmp_path, planned_import_action):
    library_media_runtime, media_operation_runner = media_runtime_factory()
    source_file_path = tmp_path / "test.fit"
    source_fits_header = fits.Header({"OBJECT": "M42"}) if planned_import_action == "to_fits" else None
    fits.writeto(source_file_path, numpy.ones((64, 64), dtype=numpy.int16), header=source_fits_header)
    media_import_request = MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]))
    stale_import_preview = build_import_preview(library_media_runtime, media_import_request)
    current_import_preview = build_import_preview(library_media_runtime, media_import_request)
    assert current_import_preview.import_plan_item_records[0].planned_action_kind == planned_import_action
    accepted_import_receipt = commit_import_plan(
        library_media_runtime, current_import_preview.import_preview_identifier, "env-test"
    )
    original_media_settings = library_media_runtime.media_runtime_settings
    library_media_runtime.media_runtime_settings = original_media_settings.model_copy(update={"max_decoded_bytes": 256 * 1024**2})
    assert (
        commit_import_plan(
            library_media_runtime, current_import_preview.import_preview_identifier, "env-test"
        ).media_operation_identifier
        == accepted_import_receipt.media_operation_identifier
    )
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        commit_import_plan(
            library_media_runtime, stale_import_preview.import_preview_identifier, "env-test-stale"
        )
    with patch.object(decoding, "convert_to_fits", wraps=decoding.convert_to_fits) as conversion_call_spy:
        media_operation_runner.media_jobs_by_id[accepted_import_receipt.media_operation_identifier](
            MediaOperationControlState(Event(), Event())
        )
        if planned_import_action == "copy":
            conversion_call_spy.assert_not_called()
        else:
            assert conversion_call_spy.call_args.kwargs["max_decoded_bytes"] == original_media_settings.max_decoded_bytes
    assert (
        read_import_receipt(
            library_media_runtime, accepted_import_receipt.media_operation_identifier
        ).operation_status_kind
        == "completed"
    )


def test_clean_fits_retry_rechecks_settings(media_runtime_factory, tmp_path):
    library_media_runtime, media_operation_runner = media_runtime_factory()
    source_file_path = tmp_path / "clean.fit"
    fits.writeto(source_file_path, numpy.ones((64, 64), dtype=numpy.int16))
    media_import_request = MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]))
    current_import_preview = build_import_preview(library_media_runtime, media_import_request)
    assert current_import_preview.import_plan_item_records[0].planned_action_kind == "copy"
    failed_operation_id = commit_import_plan(
        library_media_runtime, current_import_preview.import_preview_identifier, "failed-copy"
    ).media_operation_identifier
    with patch.object(publication, "publish_asset_stage", side_effect=OSError("publication failed")):
        media_operation_runner.media_jobs_by_id[failed_operation_id](MediaOperationControlState(Event(), Event()))
    library_media_runtime.media_runtime_settings = library_media_runtime.media_runtime_settings.model_copy(
        update={"max_decoded_bytes": 256 * 1024**2}
    )
    retry_import_request = RetryImportInput(unit_indices=[0], idempotency_key="retry")
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT") as import_retry_error:
        retry_import_operation(library_media_runtime, failed_operation_id, retry_import_request, operation_caller_scope="workbench")
    assert import_retry_error.value.public_error_details == {"reason": "import_settings_changed"}


@pytest.mark.parametrize("invalid_field_name", ["preview_compute_factor", "unknown"])
def test_preference_tables_reject_unknown_fields(tmp_path, invalid_field_name):
    """Reject obsolete and misspelled fields without rewriting user input."""
    preference_file_path = tmp_path / "preferences.toml"
    invalid_preference_text = f"[preview]\n{invalid_field_name} = 1\n"
    preference_file_path.write_text(invalid_preference_text, encoding="utf8")
    with pytest.raises(StartupConfigurationError):
        load_runtime_settings(tmp_path)
    assert preference_file_path.read_text(encoding="utf8") == invalid_preference_text
