"""Exercise environment diagnostics and preference persistence over HTTP."""

import asyncio
from contextlib import asynccontextmanager
from threading import Event

import numpy
from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
)
from tests.support.http import create_route_test_client, send_http_test_request
from tests.support.media import create_asset_file, measure_image_bytes

from astrophoto.api.registry import build_http_routes
from astrophoto.app import AstroPhotoApplication
from astrophoto.services.assets import preview
from astrophoto.services.environment.service import EnvironmentSettingsService

ENVIRONMENT_SETTINGS_PATH = "/settings/environment"


def _check_environment_response(environment_http_response, temporary_home_path):
    """Check diagnostic fields and keep them out of writable preferences.

    Args:
        environment_http_response: Public environment response to validate.
        temporary_home_path: Isolated root containing the expected storage paths.

    Returns:
        Set of preference keys required in each preference response group.
    """
    assert "system" not in environment_http_response
    preference_schema_mapping = environment_http_response["preference_schema"]
    assert preference_schema_mapping["mcp_port"]["readOnly"] and preference_schema_mapping["data_home"]["restart"]
    assert preference_schema_mapping["max_edge"]["enum"] == environment_http_response["choices"]["max_edge"]
    assert set(preference_schema_mapping) == set(environment_http_response["defaults"])
    diagnostic_check_mapping = environment_http_response["diagnostics"]
    assert (
        diagnostic_check_mapping["database"] == "PostgreSQL"
        and diagnostic_check_mapping["available"]
        and diagnostic_check_mapping["version"]
    )
    assert diagnostic_check_mapping["database_bytes"] > 0
    assert diagnostic_check_mapping["media_path"] == str(temporary_home_path / "library" / "storage")
    assert diagnostic_check_mapping["postgres_connected"] is True and diagnostic_check_mapping["zarr_connected"] is False
    assert {dependency_status_record["name"] for dependency_status_record in diagnostic_check_mapping["dependencies"]} == {
        "embedded-postgres",
        "psycopg",
        "psycopg-binary",
        "zarr",
        "numcodecs",
    }
    assert all(dependency_status_record["status"] == "ready" for dependency_status_record in diagnostic_check_mapping["dependencies"])
    assert (temporary_home_path / "library/database/postgres/PG_VERSION").is_file()
    assert environment_http_response["storage"]["total"] > 0
    assert 0 <= environment_http_response["storage"]["free"] <= environment_http_response["storage"]["total"]
    assert environment_http_response["storage"]["registered"] == 0 and environment_http_response["sources"]["mcp_port"] == "external"
    assert environment_http_response["effective"]["mcp_port"] == 9001
    expected_preference_keys = {
        "memory_limit_bytes","minimum_system_free_bytes","cpu_limit_percent","automatic_reclamation",
        "data_home",
        "mcp_port",
        "hover_enabled",
        "node_auto_preview",
        "hover_delay_ms",
        "max_edge",
        "cache_bytes",
        "conversion_workers",
        "conversion_memory_bytes",
        "max_decoded_bytes",
    }
    for preference_group_name in ("defaults", "effective", "values"):
        assert set(environment_http_response[preference_group_name]) == expected_preference_keys
        assert environment_http_response[preference_group_name]["node_auto_preview"] is True
    return expected_preference_keys


@asynccontextmanager
async def _open_environment_http_context(temporary_home_path, pytest_monkeypatch_instance):
    """Start an isolated HTTP client for environment settings.

    Args:
        temporary_home_path: Isolated temporary root for application data.
        pytest_monkeypatch_instance: Pytest fixture configuring environment variables.

    Yields:
        Environment service, application, HTTP client, and authorized headers.
    """
    pytest_monkeypatch_instance.setenv("ASTROPHOTO_DATA_HOME", str(temporary_home_path / "library"))
    pytest_monkeypatch_instance.setenv("ASTROPHOTO_MCP_PORT", "9001")
    environment_settings_service = EnvironmentSettingsService(8188)
    bound_application_instance = AstroPhotoApplication(
        environment_settings_service.runtime_settings_manager.get_runtime_settings(),
        is_trusted_local_host=True,
        environment_settings_service=environment_settings_service,
    )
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
            yield (
                environment_settings_service,
                bound_application_instance,
                http_test_client,
                authorized_request_headers,
            )
    finally:
        await bound_application_instance.close_application_lifecycle()


def test_environment_http_exposes_diagnostics_and_persists_preferences(tmp_path, monkeypatch):
    """Expose diagnostics and persist preferences with strict validation."""

    async def verify_environment_diagnostics_and_persistence():
        """Read diagnostics, reject invalid patches, and confirm persisted settings."""
        async with _open_environment_http_context(tmp_path, monkeypatch) as (
            environment_settings_service,
            bound_application_instance,
            environment_http_client,
            authorized_request_headers,
        ):
            environment_http_response = await send_http_test_request(
                environment_http_client,
                authorized_request_headers,
                "GET",
                ENVIRONMENT_SETTINGS_PATH,
            )
            expected_preference_keys = _check_environment_response(environment_http_response, tmp_path)
            status_http_payload = await send_http_test_request(
                environment_http_client,
                LOCAL_AUTHENTICATION_HEADERS,
                "GET",
                "/status",
            )
            assert status_http_payload["preview"]["node_auto_preview"] is True
            assert environment_http_response["defaults"]["conversion_workers"] == 4
            assert (
                environment_settings_service.runtime_settings_manager.preference_document_path.name == "preferences.toml"
                and environment_settings_service.runtime_settings_manager.preference_document_path.is_file()
            )
            system_preference_path = environment_settings_service.runtime_settings_manager.preference_document_path.with_name("system.toml")
            original_system_document_bytes = system_preference_path.read_bytes()
            await send_http_test_request(
                environment_http_client,
                authorized_request_headers,
                "PATCH",
                ENVIRONMENT_SETTINGS_PATH,
                422,
                json={"expected_revision": 0, "changes": {"pool_size": 42}},
            )
            assert system_preference_path.read_bytes() == original_system_document_bytes and (
                environment_settings_service.build_environment_snapshot().preference_document_revision == 0
            )
            await send_http_test_request(
                environment_http_client,
                {
                    **authorized_request_headers,
                    RUNTIME_IDENTIFIER_HEADER: "stale",
                },
                "GET",
                ENVIRONMENT_SETTINGS_PATH,
                409,
            )
            await send_http_test_request(
                environment_http_client,
                {
                    **authorized_request_headers,
                    "X-AstroPhoto-Agent": "1",
                },
                "GET",
                ENVIRONMENT_SETTINGS_PATH,
                403,
            )
            preference_patch_payload = {
                "expected_revision": 0,
                "changes": {
                    "hover_enabled": False,
                    "node_auto_preview": False,
                    "conversion_workers": 2,
                    "max_edge": 256,
                },
            }
            await send_http_test_request(
                environment_http_client,
                {
                    **LOCAL_AUTHENTICATION_HEADERS,
                    RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                },
                "PATCH",
                ENVIRONMENT_SETTINGS_PATH,
                403,
                json=preference_patch_payload,
            )
            saved_environment_response = await send_http_test_request(
                environment_http_client,
                authorized_request_headers,
                "PATCH",
                ENVIRONMENT_SETTINGS_PATH,
                json=preference_patch_payload,
            )
            for preference_group_name in ("defaults", "effective", "values"):
                assert set(saved_environment_response[preference_group_name]) == expected_preference_keys
            assert saved_environment_response["revision"] == 1
            await send_http_test_request(
                environment_http_client,
                authorized_request_headers,
                "PATCH",
                ENVIRONMENT_SETTINGS_PATH,
                409,
                json=preference_patch_payload,
            )
            status_http_payload = await send_http_test_request(
                environment_http_client,
                LOCAL_AUTHENTICATION_HEADERS,
                "GET",
                "/status",
            )
            assert not status_http_payload["preview"]["hover_enabled"] and not status_http_payload["preview"]["node_auto_preview"]
            await send_http_test_request(
                environment_http_client,
                {
                    **authorized_request_headers,
                    INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
                },
                "POST",
                ENVIRONMENT_SETTINGS_PATH + "/open-folder",
                422,
                json={"path": "other"},
            )

    asyncio.run(verify_environment_diagnostics_and_persistence())


def test_environment_http_preview_settings_apply_to_live_runtime(tmp_path, monkeypatch):
    """Apply saved preview settings lazily against a real registered Asset."""

    async def verify_preview_settings_apply_lazily():
        """Change saved preview limits and read the resulting preview dimensions."""
        async with _open_environment_http_context(tmp_path, monkeypatch) as (
            _,
            bound_application_instance,
            environment_http_client,
            authorized_request_headers,
        ):
            with bound_application_instance.library_storage_manager.acquire_library_service_binding() as active_storage_binding:
                library_service_registry = active_storage_binding.active_library_services
                managed_media_paths = library_service_registry.library_media_runtime.managed_media_paths
                asset_record_identifier, _, asset_row_version = create_asset_file(
                    library_service_registry.library_media_runtime.database_transaction_manager,
                    managed_media_paths,
                    source_pixel_array=numpy.arange(1024**2, dtype=numpy.int32).reshape(1024, 1024),
                )
                image_store_path = managed_media_paths.resolve_asset_directory("image", "Source") / "source.zarr"

                async def read_active_preview_size():
                    """Read the current preview dimensions after a settings change."""
                    active_preview_frame = await library_service_registry.asset_preview_service.load_asset_preview(
                        asset_record_identifier, asset_row_version
                    )
                    return (
                        active_preview_frame.image_width_pixels,
                        active_preview_frame.image_height_pixels,
                    )

                assert await read_active_preview_size() == (512, 512)
                environment_patch_payload = {
                    "expected_revision": 0,
                    "changes": {
                        "hover_enabled": False,
                        "node_auto_preview": False,
                        "conversion_workers": 2,
                        "max_edge": 256,
                    },
                }
                saved_environment_response = await send_http_test_request(
                    environment_http_client,
                    authorized_request_headers,
                    "PATCH",
                    ENVIRONMENT_SETTINGS_PATH,
                    json=environment_patch_payload,
                )
                assert (
                    saved_environment_response["revision"] == 1
                    and library_service_registry.library_media_runtime.media_runtime_settings.conversion_worker_count == 2
                )
                assert await read_active_preview_size() == (256, 256)
                assert (
                    await send_http_test_request(
                        environment_http_client,
                        authorized_request_headers,
                        "GET",
                        ENVIRONMENT_SETTINGS_PATH,
                    )
                )["storage"]["registered"] == measure_image_bytes(image_store_path)
                status_http_payload = await send_http_test_request(
                    environment_http_client,
                    LOCAL_AUTHENTICATION_HEADERS,
                    "GET",
                    "/status",
                )
                assert not status_http_payload["preview"]["hover_enabled"] and not status_http_payload["preview"]["node_auto_preview"]
                for preview_edge_pixels in (2048, 4096, 8192, 0):
                    saved_environment_response = await send_http_test_request(
                        environment_http_client,
                        authorized_request_headers,
                        "PATCH",
                        ENVIRONMENT_SETTINGS_PATH,
                        json={
                            "expected_revision": saved_environment_response["revision"],
                            "changes": {"max_edge": preview_edge_pixels},
                        },
                    )
                    assert saved_environment_response["values"]["max_edge"] == preview_edge_pixels
                    assert await read_active_preview_size() == (1024, 1024)

    asyncio.run(verify_preview_settings_apply_lazily())


def test_environment_patch_null_reset_restores_default_and_rejects_external_override(tmp_path, monkeypatch):
    """Restore one field with null, reject stale and external patches, and confirm by GET."""

    async def verify_environment_reset_contract():
        """Check reset, stale revision and external override rejection through HTTP."""
        async with _open_environment_http_context(tmp_path, monkeypatch) as (_, _, environment_http_client, environment_http_headers):
            initial_environment_response = await send_http_test_request(
                environment_http_client,
                environment_http_headers,
                "GET",
                ENVIRONMENT_SETTINGS_PATH,
            )
            default_preview_edge_pixels = initial_environment_response["defaults"]["max_edge"]
            updated_environment_response = await send_http_test_request(
                environment_http_client,
                environment_http_headers,
                "PATCH",
                ENVIRONMENT_SETTINGS_PATH,
                json={"expected_revision": initial_environment_response["revision"], "changes": {"max_edge": 256}},
            )
            assert updated_environment_response["revision"] == initial_environment_response["revision"] + 1
            assert (
                updated_environment_response["values"]["max_edge"] == 256
                and updated_environment_response["values"]["max_edge"] != default_preview_edge_pixels
            )
            await send_http_test_request(
                environment_http_client,
                environment_http_headers,
                "PATCH",
                ENVIRONMENT_SETTINGS_PATH,
                409,
                json={"expected_revision": initial_environment_response["revision"], "changes": {"max_edge": None}},
            )
            reset_environment_response = await send_http_test_request(
                environment_http_client,
                environment_http_headers,
                "PATCH",
                ENVIRONMENT_SETTINGS_PATH,
                json={"expected_revision": updated_environment_response["revision"], "changes": {"max_edge": None}},
            )
            assert reset_environment_response["revision"] == updated_environment_response["revision"] + 1
            assert reset_environment_response["values"]["max_edge"] == default_preview_edge_pixels
            assert reset_environment_response["sources"]["max_edge"] == "default"
            await send_http_test_request(
                environment_http_client,
                environment_http_headers,
                "PATCH",
                ENVIRONMENT_SETTINGS_PATH,
                422,
                json={"expected_revision": reset_environment_response["revision"], "changes": {"mcp_port": None}},
            )
            confirmed_environment_response = await send_http_test_request(
                environment_http_client,
                environment_http_headers,
                "GET",
                ENVIRONMENT_SETTINGS_PATH,
            )
            assert confirmed_environment_response["revision"] == reset_environment_response["revision"]
            assert confirmed_environment_response["values"]["max_edge"] == default_preview_edge_pixels
            assert confirmed_environment_response["sources"]["max_edge"] == "default"
            assert confirmed_environment_response["values"]["mcp_port"] == confirmed_environment_response["effective"]["mcp_port"] == 9001
            assert confirmed_environment_response["sources"]["mcp_port"] == "external"

    asyncio.run(verify_environment_reset_contract())


def test_environment_patch_finishes_during_preview_decode(tmp_path, monkeypatch):
    """A running preview cannot delay an independent settings commit."""
    preview_decode_started_event = Event()
    preview_decode_continue_event = Event()
    render_asset_frame = preview.render_asset_preview

    def render_blocked_preview(image_pixel_matrix, runtime_preview_settings):
        """Hold one actual decoding operation until the settings request finishes.

        Args:
            image_pixel_matrix: Decoded HWC samples.
            runtime_preview_settings: Preferences in effect when decoding began.
        """
        preview_decode_started_event.set()
        assert preview_decode_continue_event.wait(10)
        return render_asset_frame(image_pixel_matrix, runtime_preview_settings)

    monkeypatch.setattr(preview, "render_asset_preview", render_blocked_preview)

    async def verify_independent_save():
        """Wait for a decoder to enter its worker before submitting the patch."""
        async with _open_environment_http_context(tmp_path, monkeypatch) as (
            _,
            bound_application_instance,
            environment_http_client,
            environment_http_headers,
        ):
            with bound_application_instance.library_storage_manager.acquire_library_service_binding() as active_storage_binding:
                library_service_registry = active_storage_binding.active_library_services
                library_media_runtime = library_service_registry.library_media_runtime
                preview_asset_id, _, preview_asset_version = create_asset_file(
                    library_media_runtime.database_transaction_manager,
                    library_media_runtime.managed_media_paths,
                    source_pixel_array=numpy.arange(64, dtype=numpy.int16).reshape(8, 8),
                )
                preview_decode_task = asyncio.create_task(
                    library_service_registry.asset_preview_service.load_asset_preview(preview_asset_id, preview_asset_version)
                )
                try:
                    assert await asyncio.to_thread(preview_decode_started_event.wait, 5)
                    saved_environment_response = await asyncio.wait_for(
                        send_http_test_request(
                            environment_http_client,
                            environment_http_headers,
                            "PATCH",
                            ENVIRONMENT_SETTINGS_PATH,
                            json={"expected_revision": 0, "changes": {"max_edge": 256}},
                        ),
                        timeout=5,
                    )
                finally:
                    preview_decode_continue_event.set()
                    await preview_decode_task
            assert saved_environment_response["revision"] == 1 and saved_environment_response["values"]["max_edge"] == 256
            confirmed_environment_response = await send_http_test_request(
                environment_http_client,
                environment_http_headers,
                "GET",
                ENVIRONMENT_SETTINGS_PATH,
            )
            assert confirmed_environment_response["revision"] == 1 and confirmed_environment_response["values"]["max_edge"] == 256

    asyncio.run(verify_independent_save())
