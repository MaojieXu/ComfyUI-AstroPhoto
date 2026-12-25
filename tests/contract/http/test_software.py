"""Check software registry HTTP routes, runtime switches, and notifications."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from tests.support.application import (
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
)
from tests.support.http import create_route_test_client, send_http_test_request

from astrophoto.api.registry import build_http_routes
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.errors.exceptions import StartupConfigurationError
from astrophoto.nodes import (
    BatchExecutionPolicy,
    ExternalProgramDefinition,
    HostNodeDefinition,
    LocalizedTextValue,
    NodeInputPort,
    NodeOutputPort,
    SoftwareBundleDefinition,
    register_software_bundles,
)
from astrophoto.schemas.software import SoftwareEnablementChange, SoftwareProgramPathSaveInput
from astrophoto.services.environment.service import EnvironmentSettingsService

IMAGE_SOURCE_PORT = NodeInputPort.create_image_input(
    "image", port_display_label=LocalizedTextValue("Image", "图像")
)


def _build_fixture_software(external_program_adapter=None):
    """Prepare a controllable software bundle for HTTP requests.

    Args:
        external_program_adapter: Optional external-program adapter exposed by the bundle.

    Returns:
        Software bundle containing two synthetic registered nodes.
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
            lambda http_request_context: None,
            display_description_text=LocalizedTextValue(
                "Protocol fixture node.", "协议测试节点。"
            ),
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
            lambda http_request_context: None,
            display_description_text=LocalizedTextValue(
                "Batch protocol fixture node.", "批量协议测试节点。"
            ),
            declared_input_ports=(IMAGE_SOURCE_PORT,),
            batch_execution_policy=BatchExecutionPolicy(IMAGE_SOURCE_PORT),
        ),
    )
    return SoftwareBundleDefinition(
        "fixture",
        LocalizedTextValue("Fixture software", "测试软件"),
        LocalizedTextValue("Protocol-only software fixture.", "仅用于协议测试的软件夹具。"),
        fixture_node_definitions,
        external_program_definition=external_program_adapter,
    )


def test_software_runtime_switch_persists_preferences(tmp_path, monkeypatch):
    """Persist software enablement and verify a fresh environment read."""
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    bound_application_instance = AstroPhotoApplication(
        environment_settings_service.runtime_settings_manager.get_runtime_settings(),
        is_trusted_local_host=True,
        environment_settings_service=environment_settings_service,
    )
    fixture_software_bundle = _build_fixture_software()
    registered_node_entries = register_software_bundles(fixture_software_bundle)
    bound_application_instance.software_registry_service.register_software_bundles((fixture_software_bundle,), registered_node_entries)

    async def verify_software_runtime_switch():
        """Persist a software override and check a fresh read."""
        await bound_application_instance.start_application_lifecycle()
        try:
            async with create_route_test_client(
                *build_http_routes(bound_application_instance),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client:
                authorized_request_headers = {
                    **LOCAL_AUTHENTICATION_HEADERS,
                    RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                    "Sec-Fetch-Site": "same-origin",
                }
                software_list_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    "/software",
                )
                software_summary_item = software_list_payload["items"][0]
                assert (
                    software_summary_item["id"]
                    == fixture_software_bundle.registered_software_identifier
                    and software_summary_item["enabled"]
                )
                assert software_summary_item["node_ids"] == [
                    registered_node_entry.declared_node_definition.node_type_identifier
                    for registered_node_entry in registered_node_entries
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
                    environment_settings_service.runtime_settings_manager,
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
        finally:
            await bound_application_instance.close_application_lifecycle()

    asyncio.run(verify_software_runtime_switch())


def test_external_program_lifecycle(tmp_path, monkeypatch):
    """Exercise automatic discovery, manual program changes, and reset."""
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    bound_application_instance = AstroPhotoApplication(
        environment_settings_service.runtime_settings_manager.get_runtime_settings(),
        is_trusted_local_host=True,
        environment_settings_service=environment_settings_service,
    )
    default_program_path = tmp_path / "default"
    manual_program_path = tmp_path / "user path"
    manual_program_path.touch()
    validated_program_paths = []

    def validate_program_path(program_path_text):
        """Validate one program path and record every probe attempt.

        Args:
            program_path_text: Filesystem path text to validate for existence.

        Returns:
            Readiness status and optional version tuple for the program path.
        """
        validated_program_paths.append(program_path_text)
        return ("ready", "1.0") if program_path_text.is_file() else ("not_found", None)

    external_shutdown_records = []
    external_program_adapter = ExternalProgramDefinition(
        "https://example.org/",
        lambda: default_program_path,
        validate_program_path,
        str,
        program_shutdown_callback=lambda: external_shutdown_records.append(True),
    )
    fixture_software_bundle = _build_fixture_software(external_program_adapter=external_program_adapter)
    registered_node_entries = register_software_bundles(fixture_software_bundle)
    bound_application_instance.software_registry_service.register_software_bundles((fixture_software_bundle,), registered_node_entries)

    async def verify_external_program_lifecycle():
        """Check automatic discovery, manual changes and reset through HTTP."""
        await bound_application_instance.start_application_lifecycle()
        try:
            async with create_route_test_client(
                *build_http_routes(bound_application_instance),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client:
                authorized_request_headers = {
                    **LOCAL_AUTHENTICATION_HEADERS,
                    RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                    "Sec-Fetch-Site": "same-origin",
                }
                software_operation_prefix = f"/software/{fixture_software_bundle.registered_software_identifier}/"
                software_summary_item = (
                    await send_http_test_request(
                        http_test_client,
                        authorized_request_headers,
                        "GET",
                        "/software",
                    )
                )["items"][0]
                assert (
                    software_summary_item["id"]
                    == fixture_software_bundle.registered_software_identifier
                    and software_summary_item["enabled"]
                    and not software_summary_item["available"]
                )
                assert not bound_application_instance.software_registry_service.is_software_enabled(fixture_software_bundle)
                assert sum(len(software_node_group["titles"]) for software_node_group in software_summary_item["groups"]) == len(
                    registered_node_entries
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
                assert saved_software_payload["items"][0]["available"] and bound_application_instance.software_registry_service.is_software_enabled(
                    fixture_software_bundle
                )
                first_program_handle = bound_application_instance.software_registry_service.get_software_program(fixture_software_bundle)
                assert first_program_handle.executable_file_path == manual_program_path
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
                assert not (
                    bound_application_instance.software_registry_service.build_software_snapshot()
                    .software_package_records[0]
                    .is_program_available
                )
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
                    and bound_application_instance.software_registry_service.get_software_program(fixture_software_bundle) != first_program_handle
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PUT",
                    software_operation_prefix + "enabled",
                    json={"enabled": False, "expected_revision": 2},
                )
                assert not bound_application_instance.software_registry_service.is_software_enabled(fixture_software_bundle)
        finally:
            await bound_application_instance.close_application_lifecycle()
        assert len(external_shutdown_records) == 2

    asyncio.run(verify_external_program_lifecycle())


def test_program_notifications_cover_same_path_revalidation_and_toggle(tmp_path, monkeypatch):
    """Notify software changes for revalidation, replacement, and enablement toggles."""
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    bound_application_instance = AstroPhotoApplication(
        environment_settings_service.runtime_settings_manager.get_runtime_settings(),
        is_trusted_local_host=True,
        environment_settings_service=environment_settings_service,
    )
    default_program_path = tmp_path / "default"
    manual_program_path = tmp_path / "manual"
    default_program_path.touch()
    manual_program_path.touch()
    external_shutdown_records = []

    def validate_program_path(program_path_text):
        """Return readiness for an existing program path and not-found otherwise."""
        return ("ready", "1.0") if program_path_text.is_file() else ("not_found", None)

    external_program_adapter = ExternalProgramDefinition(
        "https://example.org/",
        lambda: default_program_path,
        validate_program_path,
        str,
        program_shutdown_callback=lambda: external_shutdown_records.append(True),
    )
    fixture_software_bundle = _build_fixture_software(external_program_adapter=external_program_adapter)
    bound_application_instance.software_registry_service.register_software_bundles(
        (fixture_software_bundle,),
        register_software_bundles(fixture_software_bundle),
    )
    recorded_software_notifications = []
    bound_application_instance.software_registry_service.software_change_listener = recorded_software_notifications.append

    async def verify_program_notification_delivery():
        """Observe software notifications when validation or enablement changes."""
        await bound_application_instance.start_application_lifecycle()
        try:
            async with create_route_test_client(
                *build_http_routes(bound_application_instance),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client:
                authorized_request_headers = {
                    **LOCAL_AUTHENTICATION_HEADERS,
                    RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                    "Sec-Fetch-Site": "same-origin",
                }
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
        finally:
            await bound_application_instance.close_application_lifecycle()

    asyncio.run(verify_program_notification_delivery())


def test_waited_shutdown_does_not_replace_retry_program_state(tmp_path, monkeypatch):
    """Keep retried program state when an earlier external shutdown was waited on."""
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    environment_settings_service = EnvironmentSettingsService(8188)
    bound_application_instance = AstroPhotoApplication(
        environment_settings_service.runtime_settings_manager.get_runtime_settings(),
        is_trusted_local_host=True,
        environment_settings_service=environment_settings_service,
    )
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

    def shutdown_external_program():
        """Block the first external-program shutdown until the test releases it."""
        nonlocal shutdown_call_count
        shutdown_call_count += 1
        if shutdown_call_count == 1:
            shutdown_entered_event.set()
            assert shutdown_release_event.wait(5)

    def validate_program_path(program_path_text):
        """Return readiness for an existing program path and not-found otherwise."""
        return ("ready", "1.0") if program_path_text.is_file() else ("not_found", None)

    external_program_adapter = ExternalProgramDefinition(
        "https://example.org/",
        lambda: default_program_path,
        validate_program_path,
        str,
        program_shutdown_callback=shutdown_external_program,
    )
    fixture_software_bundle = _build_fixture_software(external_program_adapter=external_program_adapter)
    bound_application_instance.software_registry_service.register_software_bundles(
        (fixture_software_bundle,),
        register_software_bundles(fixture_software_bundle),
    )

    async def verify_retried_program_state():
        """Release the old shutdown and verify the retried state survives."""
        await bound_application_instance.start_application_lifecycle()
        try:
            with ThreadPoolExecutor(max_workers=1) as worker_thread_pool:
                first_commit_future = worker_thread_pool.submit(
                    bound_application_instance.software_registry_service.save_software_program,
                    fixture_software_bundle.registered_software_identifier,
                    SoftwareProgramPathSaveInput(
                        path=str(first_program_path),
                        expected_revision=0,
                    ),
                )
                try:
                    assert shutdown_entered_event.wait(2)
                    assert (
                        bound_application_instance.software_registry_service.build_software_snapshot()
                        .software_package_records[0]
                        .external_program_info.executable_file_path
                        == str(first_program_path)
                    )
                    retry_saved_program = bound_application_instance.software_registry_service.save_software_program(
                        fixture_software_bundle.registered_software_identifier,
                        SoftwareProgramPathSaveInput(
                            path=str(second_program_path),
                            expected_revision=1,
                        ),
                    )
                    assert (
                        retry_saved_program.software_package_records[0]
                        .external_program_info.executable_file_path
                        == str(second_program_path)
                    )
                    shutdown_release_event.set()
                    committed_program_payload = first_commit_future.result(timeout=5)
                    assert (
                        committed_program_payload.software_package_records[0]
                        .external_program_info.executable_file_path
                        == str(first_program_path)
                    )
                    assert (
                        bound_application_instance.software_registry_service.build_software_snapshot()
                        .software_package_records[0]
                        .external_program_info.executable_file_path
                        == str(second_program_path)
                    )
                    assert (
                        bound_application_instance.software_registry_service.get_software_program(fixture_software_bundle).executable_file_path
                        == second_program_path
                    )
                finally:
                    shutdown_release_event.set()
        finally:
            await bound_application_instance.close_application_lifecycle()

    asyncio.run(verify_retried_program_state())
