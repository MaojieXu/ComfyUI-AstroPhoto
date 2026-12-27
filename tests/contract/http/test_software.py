"""Check software registry HTTP routes, runtime switches, and notifications."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest
from tests.support.application import run_test_application
from tests.support.http import open_settings_http_client, send_http_test_request

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.errors.exceptions import StartupConfigurationError
from astrophoto.nodes import (
    BatchExecutionPolicy,
    ExternalProgramDefinition,
    HostNodeDefinition,
    LocalizedTextValue,
    NodeInputPort,
    NodeOutputPort,
    NodeRegistrationRecord,
    SoftwareBundleDefinition,
    SoftwareSettingDefinition,
    register_software_bundles,
)
from astrophoto.schemas.software import SoftwareEnablementChange, SoftwareProgramSaveInput
from astrophoto.services.environment.service import EnvironmentSettingsService

IMAGE_SOURCE_PORT = NodeInputPort.create_image_input("image", port_display_label=LocalizedTextValue("Image", "图像"))


@pytest.fixture
def bound_application_instance(tmp_path, monkeypatch) -> AstroPhotoApplication[object]:
    """Prepare an isolated settings host before software registration and startup.

    Args:
        tmp_path: Temporary parent for the test's preferences and library.
        monkeypatch: Redirect host discovery for this test and any settings reload.

    Returns:
        The configured host with an empty software registry.
    """
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    return AstroPhotoApplication(
        environment_settings_service.runtime_settings_manager.get_runtime_settings(),
        is_trusted_local_host=True,
        environment_settings_service=environment_settings_service,
    )


def _validate_fixture_program(candidate_program_path: Path) -> tuple[str, str | None]:
    """Report a fixed version for an existing test file without running it."""
    return ("ready", "1.0") if candidate_program_path.is_file() else ("not_found", None)


def _register_fixture_software(
    bound_application_instance: AstroPhotoApplication[object], external_program_adapter: ExternalProgramDefinition | None = None
) -> tuple[SoftwareBundleDefinition, tuple[NodeRegistrationRecord, ...]]:
    """Register a controllable software bundle before the settings host starts.

    Args:
        bound_application_instance: Test host whose registry will serve the requests.
        external_program_adapter: Optional external-program adapter exposed by the bundle.

    Returns:
        Bundle declaring two nodes and the expanded registrations including the batch variant.
    """
    fixture_node_definitions = (
        HostNodeDefinition(
            "FixtureNode",
            LocalizedTextValue("Fixture node", "测试节点"),
            (
                NodeOutputPort.create_image_output(
                    "result",
                    port_display_label=LocalizedTextValue("Result", "结果"),
                ),
            ),
            lambda node_execution_context: None,
            display_description_text=LocalizedTextValue("Protocol fixture node.", "协议测试节点。"),
        ),
        HostNodeDefinition(
            "FixtureBatchNode",
            LocalizedTextValue("Fixture batch", "测试批量节点"),
            (
                NodeOutputPort.create_image_output(
                    "result",
                    port_display_label=LocalizedTextValue("Result", "结果"),
                ),
            ),
            lambda node_execution_context: None,
            display_description_text=LocalizedTextValue("Batch protocol fixture node.", "批量协议测试节点。"),
            declared_input_ports=(IMAGE_SOURCE_PORT,),
            batch_execution_policy=BatchExecutionPolicy(IMAGE_SOURCE_PORT),
        ),
    )
    fixture_software_bundle = SoftwareBundleDefinition(
        "fixture",
        LocalizedTextValue("Fixture software", "测试软件"),
        LocalizedTextValue("Protocol-only software fixture.", "仅用于协议测试的软件夹具。"),
        fixture_node_definitions,
        external_program_definition=external_program_adapter,
    )
    registered_node_entries = register_software_bundles(fixture_software_bundle)
    bound_application_instance.software_registry_service.register_software_bundles((fixture_software_bundle,), registered_node_entries)
    return fixture_software_bundle, registered_node_entries


@pytest.mark.usefixtures("runtime_without_database")
def test_software_runtime_switch_persists_preferences(tmp_path, monkeypatch, bound_application_instance):
    """Persist software enablement and verify a fresh environment read."""
    fixture_software_bundle, registered_node_entries = _register_fixture_software(bound_application_instance)

    async def verify_software_runtime_switch():
        """Persist a software override and check a fresh read."""
        async with run_test_application(bound_application_instance):
            async with open_settings_http_client(bound_application_instance) as (http_test_client, authorized_request_headers):
                software_list_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    "/software",
                )
                software_summary_item = software_list_payload["items"][0]
                assert software_summary_item["id"] == fixture_software_bundle.registered_software_identifier
                assert software_summary_item["enabled"]
                assert software_summary_item["node_ids"] == [
                    registered_node_entry.declared_node_definition.node_type_identifier for registered_node_entry in registered_node_entries
                ]
                assert software_summary_item["groups"] == [
                    {
                        "name": {"en": "Fixture software", "zh": "测试软件"},
                        "count": 2,
                        "titles": [
                            {"en": "Fixture node", "zh": "测试节点"},
                            {"en": "Fixture batch", "zh": "测试批量节点"},
                            {"en": "Batch Fixture batch", "zh": "批量测试批量节点"},
                        ],
                    }
                ]
                enabled_toggle_path = f"/software/{fixture_software_bundle.registered_software_identifier}/enabled"
                toggle_request_payload = {
                    "expected_revision": 0,
                    "enabled": False,
                }
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    "/software/missing/enabled",
                    404,
                    json=toggle_request_payload,
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    enabled_toggle_path,
                    422,
                    json={
                        **toggle_request_payload,
                        "enabled": None,
                    },
                )
                updated_software_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    enabled_toggle_path,
                    json=toggle_request_payload,
                )
                assert (
                    not bound_application_instance.software_registry_service.is_software_enabled(fixture_software_bundle)
                    and updated_software_payload["revision"] == 1
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    enabled_toggle_path,
                    409,
                    json=toggle_request_payload,
                )
                refreshed_software_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    enabled_toggle_path,
                    json={
                        **toggle_request_payload,
                        "expected_revision": 1,
                    },
                )
                assert refreshed_software_payload["revision"] == 1
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PATCH",
                    "/settings/environment",
                    json={
                        "expected_revision": 1,
                        "changes": {"hover_enabled": False},
                    },
                )
                assert (
                    EnvironmentSettingsService(8188)
                    .runtime_settings_manager.current_saved_environment.software_preferences_by_identifier[
                        fixture_software_bundle.registered_software_identifier
                    ]
                    .is_software_enabled
                    is False
                )
                monkeypatch.setattr(
                    bound_application_instance.environment_settings_service.runtime_settings_manager,
                    "preference_document_path",
                    tmp_path,
                )
                with pytest.raises(StartupConfigurationError):
                    bound_application_instance.software_registry_service.set_software_enabled(
                        fixture_software_bundle.registered_software_identifier,
                        SoftwareEnablementChange(
                            enabled=True,
                            expected_revision=2,
                        ),
                    )
                assert not bound_application_instance.software_registry_service.is_software_enabled(fixture_software_bundle)

    asyncio.run(verify_software_runtime_switch())


@pytest.mark.usefixtures("runtime_without_database")
def test_external_program_lifecycle(tmp_path, bound_application_instance):
    """Exercise automatic discovery, manual program changes, and reset."""
    environment_settings_service = bound_application_instance.environment_settings_service
    default_program_path = tmp_path / "default"
    manual_program_path = tmp_path / "user path"
    manual_program_path.touch()
    validated_program_paths = []

    def validate_program_path(candidate_program_path: Path) -> tuple[str, str | None]:
        """Validate one program path and record every probe attempt.

        Args:
            candidate_program_path: Executable selected for this probe.

        Returns:
            Readiness status and optional version tuple for the program path.
        """
        validated_program_paths.append(candidate_program_path)
        return _validate_fixture_program(candidate_program_path)

    external_shutdown_records = []
    external_program_adapter = ExternalProgramDefinition(
        "https://example.org/",
        lambda: default_program_path,
        validate_program_path,
        str,
        program_shutdown_callback=lambda: external_shutdown_records.append(True),
    )
    fixture_software_bundle, registered_node_entries = _register_fixture_software(bound_application_instance, external_program_adapter)

    async def verify_external_program_lifecycle():
        """Check automatic discovery, manual changes and reset through HTTP."""
        async with run_test_application(bound_application_instance):
            async with open_settings_http_client(bound_application_instance) as (http_test_client, authorized_request_headers):
                software_operation_prefix = f"/software/{fixture_software_bundle.registered_software_identifier}/"
                software_summary_item = (
                    await send_http_test_request(
                        http_test_client,
                        authorized_request_headers,
                        "GET",
                        "/software",
                    )
                )["items"][0]
                assert software_summary_item["id"] == fixture_software_bundle.registered_software_identifier
                assert software_summary_item["enabled"] and not software_summary_item["available"]
                assert not bound_application_instance.software_registry_service.is_software_enabled(fixture_software_bundle)
                assert sum(len(software_node_group["titles"]) for software_node_group in software_summary_item["groups"]) == len(
                    registered_node_entries
                )
                assert validated_program_paths == [default_program_path]
                for invalid_path_text in ("relative.exe", str(manual_program_path) + "\x00"):
                    await send_http_test_request(
                        http_test_client,
                        authorized_request_headers,
                        "POST",
                        software_operation_prefix + "validate",
                        422,
                        json={"path": invalid_path_text},
                    )
                assert validated_program_paths == [default_program_path]
                validation_response_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    software_operation_prefix + "validate",
                    json={"path": str(manual_program_path)},
                )
                assert (
                    validation_response_payload["status"] == "ready"
                    and environment_settings_service.runtime_settings_manager.current_saved_environment.software_preferences_by_identifier[
                        fixture_software_bundle.registered_software_identifier
                    ].executable_file_path
                    == ""
                )
                assert not bound_application_instance.software_registry_service.is_software_enabled(fixture_software_bundle)
                manual_program_payload = {
                    "path": str(manual_program_path),
                    "expected_revision": 0,
                }
                saved_software_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    software_operation_prefix + "program",
                    json=manual_program_payload,
                )
                assert saved_software_payload["items"][0]["available"]
                assert bound_application_instance.software_registry_service.is_software_enabled(fixture_software_bundle)
                manual_program_snapshot = bound_application_instance.software_registry_service.get_software_program(fixture_software_bundle)
                assert manual_program_snapshot.executable_file_path == manual_program_path
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    software_operation_prefix + "program",
                    409,
                    json=manual_program_payload,
                )
                manual_program_path.write_bytes(b"changed")
                assert not bound_application_instance.software_registry_service.is_software_enabled(fixture_software_bundle)
                invalid_program_catalog = bound_application_instance.software_registry_service.build_software_snapshot()
                invalid_program_item = invalid_program_catalog.software_package_records[0]
                assert not invalid_program_item.is_program_available
                assert invalid_program_item.external_program_info.program_availability_status == "invalid"
                assert invalid_program_item.external_program_info.program_version_text is None
                with pytest.raises(RuntimeError):
                    bound_application_instance.software_registry_service.get_software_program(fixture_software_bundle)
                default_program_path.touch()
                assert (
                    await send_http_test_request(
                        http_test_client,
                        authorized_request_headers,
                        "POST",
                        software_operation_prefix + "detect",
                        json={},
                    )
                )["status"] == "ready"
                assert environment_settings_service.runtime_settings_manager.current_saved_environment.software_preferences_by_identifier[
                    fixture_software_bundle.registered_software_identifier
                ].executable_file_path == str(manual_program_path)
                assert not external_shutdown_records
                reset_software_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    software_operation_prefix + "program",
                    json={"path": None, "expected_revision": 1},
                )
                assert len(external_shutdown_records) == 1
                assert reset_software_payload["items"][0]["external"]["source"] == "automatic"
                assert (
                    environment_settings_service.runtime_settings_manager.current_saved_environment.software_preferences_by_identifier[
                        fixture_software_bundle.registered_software_identifier
                    ].executable_file_path
                    == ""
                    and bound_application_instance.software_registry_service.get_software_program(fixture_software_bundle)
                    != manual_program_snapshot
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    software_operation_prefix + "enabled",
                    json={"enabled": False, "expected_revision": 2},
                )
                assert not bound_application_instance.software_registry_service.is_software_enabled(fixture_software_bundle)
        assert len(external_shutdown_records) == 2

    asyncio.run(verify_external_program_lifecycle())


@pytest.mark.usefixtures("runtime_without_database")
def test_program_notifications_cover_same_path_revalidation_and_toggle(tmp_path, bound_application_instance):
    """Notify software changes for revalidation, replacement, and enablement toggles."""
    default_program_path = tmp_path / "default"
    manual_program_path = tmp_path / "manual"
    default_program_path.touch()
    manual_program_path.touch()
    external_shutdown_records = []

    external_program_adapter = ExternalProgramDefinition(
        "https://example.org/",
        lambda: default_program_path,
        _validate_fixture_program,
        str,
        program_shutdown_callback=lambda: external_shutdown_records.append(True),
    )
    fixture_software_bundle, _ = _register_fixture_software(bound_application_instance, external_program_adapter)
    recorded_software_notifications = []
    bound_application_instance.software_registry_service.software_change_listener = recorded_software_notifications.append

    async def verify_program_notification_delivery():
        """Observe software notifications when validation or enablement changes."""
        async with run_test_application(bound_application_instance):
            async with open_settings_http_client(bound_application_instance) as (http_test_client, authorized_request_headers):
                program_settings_path = f"/software/{fixture_software_bundle.registered_software_identifier}/program"
                saved_program_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    program_settings_path,
                    json={
                        "path": str(manual_program_path),
                        "expected_revision": 0,
                    },
                )
                assert (
                    saved_program_payload["revision"] == 1
                    and recorded_software_notifications == [True]
                    and len(external_shutdown_records) == 1
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    program_settings_path,
                    json={
                        "path": str(manual_program_path),
                        "expected_revision": 1,
                    },
                )
                assert recorded_software_notifications == [True]
                assert len(external_shutdown_records) == 1
                manual_program_path.write_bytes(b"replacement")
                replaced_program_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    program_settings_path,
                    json={
                        "path": str(manual_program_path),
                        "expected_revision": 1,
                    },
                )
                assert (
                    replaced_program_payload["revision"] == 1
                    and recorded_software_notifications == [True, True]
                    and len(external_shutdown_records) == 2
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    f"/software/{fixture_software_bundle.registered_software_identifier}/enabled",
                    json={"enabled": False, "expected_revision": 1},
                )
                assert recorded_software_notifications == [True, True, False]
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    f"/software/{fixture_software_bundle.registered_software_identifier}/enabled",
                    json={"enabled": False, "expected_revision": 2},
                )
                assert recorded_software_notifications == [True, True, False]

    asyncio.run(verify_program_notification_delivery())


@pytest.mark.usefixtures("runtime_without_database")
def test_delayed_shutdown_preserves_second_program_path(tmp_path, bound_application_instance):
    """Keep the second saved program path when the first shutdown finishes."""
    default_program_path = tmp_path / "default"
    first_program_path = tmp_path / "first"
    second_program_path = tmp_path / "second"
    for fixture_program_path in (
        default_program_path,
        first_program_path,
        second_program_path,
    ):
        fixture_program_path.touch()
    shutdown_entered_event, shutdown_release_event = Event(), Event()
    shutdown_call_count = 0
    shutdown_wait_seconds = 5
    shutdown_timeout_event = Event()

    def shutdown_external_program():
        """Block the first external-program shutdown until the test releases it."""
        nonlocal shutdown_call_count
        shutdown_call_count += 1
        if shutdown_call_count == 1:
            shutdown_entered_event.set()
            # The service logs shutdown exceptions, so report a timeout to the asserting thread.
            if not shutdown_release_event.wait(shutdown_wait_seconds):
                shutdown_timeout_event.set()

    external_program_adapter = ExternalProgramDefinition(
        "https://example.org/",
        lambda: default_program_path,
        _validate_fixture_program,
        str,
        program_shutdown_callback=shutdown_external_program,
    )
    fixture_software_bundle, _ = _register_fixture_software(bound_application_instance, external_program_adapter)
    software_registry_service = bound_application_instance.software_registry_service

    async def verify_second_program_path():
        """Release the blocked shutdown and verify the second path remains current."""
        async with run_test_application(bound_application_instance):
            with ThreadPoolExecutor(max_workers=1) as worker_thread_pool:
                first_commit_future = worker_thread_pool.submit(
                    software_registry_service.save_software_program,
                    fixture_software_bundle.registered_software_identifier,
                    SoftwareProgramSaveInput(
                        path=str(first_program_path),
                        expected_revision=0,
                    ),
                )
                try:
                    assert shutdown_entered_event.wait(2)
                    pending_shutdown_catalog = software_registry_service.build_software_snapshot()
                    pending_shutdown_item = pending_shutdown_catalog.software_package_records[0]
                    assert pending_shutdown_item.external_program_info.executable_file_path == str(first_program_path)
                    second_software_catalog = software_registry_service.save_software_program(
                        fixture_software_bundle.registered_software_identifier,
                        SoftwareProgramSaveInput(
                            path=str(second_program_path),
                            expected_revision=1,
                        ),
                    )
                    second_software_item = second_software_catalog.software_package_records[0]
                    assert second_software_item.external_program_info.executable_file_path == str(second_program_path)
                    assert not first_commit_future.done()
                    shutdown_release_event.set()
                    first_software_catalog = first_commit_future.result(timeout=shutdown_wait_seconds)
                    assert not shutdown_timeout_event.is_set()
                    first_software_item = first_software_catalog.software_package_records[0]
                    assert first_software_item.external_program_info.executable_file_path == str(first_program_path)
                    current_software_item = software_registry_service.build_software_snapshot().software_package_records[0]
                    assert current_software_item.external_program_info.executable_file_path == str(second_program_path)
                    assert (
                        software_registry_service.get_software_program(fixture_software_bundle).executable_file_path == second_program_path
                    )
                finally:
                    shutdown_release_event.set()

    asyncio.run(verify_second_program_path())


@pytest.mark.usefixtures("runtime_without_database")
def test_bundle_settings_commit_with_path_and_survive_reload(tmp_path, bound_application_instance):
    """Keep path and settings atomic, including stale and invalid partial updates."""
    manual_program_path = tmp_path / "selected.exe"
    manual_program_path.touch()
    applied_setting_snapshots = []
    external_program_adapter = ExternalProgramDefinition(
        "https://example.org/",
        lambda: None,
        _validate_fixture_program,
        str,
        runtime_setting_definitions=(
            SoftwareSettingDefinition(
                program_setting_id="hidden",
                setting_title_text=LocalizedTextValue("Hide", "隐藏"),
                setting_description_text=LocalizedTextValue("Hide window", "隐藏窗口"),
                default_setting_value=True,
            ),
            SoftwareSettingDefinition(
                program_setting_id="timeout",
                setting_title_text=LocalizedTextValue("Timeout", "超时"),
                setting_description_text=LocalizedTextValue("Seconds to wait", "等待秒数"),
                default_setting_value=30,
                choice_option_values=(30, 60),
                setting_unit_name="seconds",
            ),
        ),
        apply_settings_callback=applied_setting_snapshots.append,
    )
    fixture_software_bundle, _ = _register_fixture_software(bound_application_instance, external_program_adapter)
    software_bundle_id = fixture_software_bundle.registered_software_identifier

    async def verify_program_preferences():
        """Save partial changes after a path edit and reject invalid or stale payloads."""
        async with run_test_application(bound_application_instance):
            async with open_settings_http_client(bound_application_instance) as (http_test_client, authorized_request_headers):
                program_save_route = f"/software/{software_bundle_id}/program"
                saved_catalog_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    program_save_route,
                    json={"path": str(manual_program_path), "settings": {"hidden": False}, "expected_revision": 0},
                )
                assert saved_catalog_payload["revision"] == 1
                returned_program_settings = saved_catalog_payload["items"][0]["settings"]
                assert returned_program_settings[0]["value"] is False and returned_program_settings[0]["default"] is True
                assert returned_program_settings[1]["choices"] == [30, 60]
                assert returned_program_settings[1]["title"] == {"en": "Timeout", "zh": "超时"}
                for rejected_setting_changes in ({"timeout": 2}, {"hidden": 1}, {"path": True}, {"unknown": 7}, {}):
                    await send_http_test_request(
                        http_test_client,
                        authorized_request_headers,
                        "PUT",
                        program_save_route,
                        422,
                        json={"settings": rejected_setting_changes, "expected_revision": 1},
                    )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    program_save_route,
                    409,
                    json={"settings": {"hidden": True}, "expected_revision": 0},
                )
                updated_catalog_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    program_save_route,
                    json={"settings": {"timeout": 60}, "expected_revision": 1},
                )
                assert updated_catalog_payload["revision"] == 2
                assert updated_catalog_payload["items"][0]["external"]["path"] == str(manual_program_path)

    asyncio.run(verify_program_preferences())
    assert applied_setting_snapshots == [
        {"hidden": True, "timeout": 30},
        {"hidden": False, "timeout": 30},
        {"hidden": False, "timeout": 60},
    ]
    reloaded_preference_document = EnvironmentSettingsService(8188).runtime_settings_manager.current_saved_environment
    reloaded_program_preferences = reloaded_preference_document.software_preferences_by_identifier[software_bundle_id]
    assert reloaded_program_preferences.model_extra == applied_setting_snapshots[-1]
    assert reloaded_program_preferences.executable_file_path == str(manual_program_path)
