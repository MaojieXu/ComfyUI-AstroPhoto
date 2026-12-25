"""Check organization filters, statistics grouping, and legacy schema rejection."""

import asyncio
from contextlib import asynccontextmanager, contextmanager
from functools import partial

import pytest
from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
    open_test_application,
)
from tests.support.equipment import CAMERA_PROFILE_PAYLOAD
from tests.support.http import create_route_test_client, send_http_test_request
from tests.support.media import create_asset_file

from astrophoto.api.registry import build_http_routes
from astrophoto.core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.database.models import MediaAssetRecord
from astrophoto.database.postgres.cluster import PostgresServerController
from astrophoto.database.postgres.credentials import PostgresCredentialStore
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.library.postgres import validate_library_postgres_layout


@asynccontextmanager
async def _open_library_http_context(temporary_home_path):
    """Open one isolated library application and authorized HTTP requester.

    Args:
        temporary_home_path: Isolated temporary root for the library data home.

    Yields:
        Active application and a request helper bound to authorized headers.
    """
    async with (
        open_test_application(temporary_home_path) as bound_application_instance,
        create_route_test_client(
            *build_http_routes(bound_application_instance),
            application_runtime_context=bound_application_instance.application_runtime_context,
        ) as http_test_client,
    ):
        authorized_request_headers = {
            **LOCAL_AUTHENTICATION_HEADERS,
            "Sec-Fetch-Site": "same-origin",
            RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
            INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
        }
        yield (
            bound_application_instance,
            partial(
                send_http_test_request,
                http_test_client,
                authorized_request_headers,
            ),
        )


@contextmanager
def _open_legacy_database(temporary_home_root):
    """Connect as administrator without validating a deliberately invalid schema.

    Args:
        temporary_home_root: Isolated temporary root containing the legacy library.

    Yields:
        Administrator database session able to create legacy fixture tables.
    """
    library_storage_layout = LibraryStorageLayout(temporary_home_root.resolve())
    postgres_credential_store = PostgresCredentialStore()
    library_storage_identity = validate_library_postgres_layout(library_storage_layout)
    postgres_credentials_record = postgres_credential_store.load_postgres_credentials(
        library_storage_identity,
        library_storage_layout.postgres_data_directory,
    )
    postgres_server_controller = PostgresServerController(
        library_storage_layout.postgres_data_directory,
        library_storage_layout.postgres_logs_directory,
        RUNTIME_DEFAULT_POSTGRES_SETTINGS,
    )
    postgres_server_controller.start_postgres_server()
    try:
        with postgres_server_controller.connect_postgres_database(
            postgres_credentials_record.database_administrator_password,
            is_administrator_login=True,
            target_database_name="astrophoto",
        ) as administrator_database_session:
            yield administrator_database_session
    finally:
        postgres_server_controller.stop_postgres_server()


def test_calibration_group_totals_match_filtered_inventory_across_pages(tmp_path):
    """Keep grouped calibration totals consistent with filtered Asset pages."""

    async def verify_calibration_group_inventory_totals():
        """Compare statistics groups, totals, and pagination for calibration roles."""
        async with _open_library_http_context(tmp_path) as (
            bound_application_instance,
            send_http_request,
        ):
            created_camera_profile = await send_http_request("POST", "/equipment", 201, json=CAMERA_PROFILE_PAYLOAD)
            frame_role_fixtures = [
                ("dark", "master"),
                ("dark", "master"),
                ("dark", "capture"),
                ("flat", "capture"),
                ("bias", "master"),
                ("dark_flat", "capture"),
                ("dark", "unknown"),
                (None, "capture"),
                ("light", "capture"),
                ("dark", "capture"),
            ]
            with bound_application_instance.library_storage_manager.acquire_library_service_binding() as active_storage_binding:
                media_library_service = active_storage_binding.active_library_services.library_media_runtime
                for sequence_frame_index, (
                    frame_type_value,
                    asset_role_value,
                ) in enumerate(frame_role_fixtures):
                    asset_record_identifier, _, _ = create_asset_file(
                        media_library_service.database_transaction_manager,
                        media_library_service.managed_media_paths,
                        asset_display_name=f"Frame {sequence_frame_index}",
                    )
                    with media_library_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                        media_asset_record = database_write_transaction.database_write_session.get(
                            MediaAssetRecord, asset_record_identifier
                        )
                        media_asset_record.asset_frame_type = frame_type_value
                        media_asset_record.media_asset_role = asset_role_value
                        if sequence_frame_index < len(frame_role_fixtures) - 1:
                            media_asset_record.media_asset_camera_id = created_camera_profile["id"]
            asset_filter_parameters = {
                "camera_id": created_camera_profile["id"],
                "frame_type": "dark,flat,bias,dark_flat",
                "role": "master,capture",
            }
            statistics_response_payload = await send_http_request(
                "GET",
                "/assets/statistics",
                params={
                    **asset_filter_parameters,
                    "group_by": "frame_type_role",
                },
            )
            assert {
                (
                    statistics_group_record["frame_type"],
                    statistics_group_record["role"],
                ): statistics_group_record["asset_count"]
                for statistics_group_record in statistics_response_payload["groups"]
            } == {
                ("dark", "master"): 2,
                ("dark", "capture"): 1,
                ("flat", "capture"): 1,
                ("bias", "master"): 1,
                ("dark_flat", "capture"): 1,
            }
            assert statistics_response_payload["totals"]["total_exposure_s"] == 1800
            paged_filter_parameters = {
                **asset_filter_parameters,
                "limit": 3,
            }
            first_asset_page = await send_http_request("GET", "/assets", params=paged_filter_parameters)
            final_asset_page = await send_http_request(
                "GET",
                "/assets",
                params={
                    **paged_filter_parameters,
                    "after": first_asset_page["next_cursor"],
                },
            )
            assert first_asset_page["total"] == final_asset_page["total"] == statistics_response_payload["totals"]["asset_count"] == 6
            assert (
                len({asset_summary_record["id"] for asset_summary_record in first_asset_page["items"] + final_asset_page["items"]}) == 6
                and final_asset_page["next_cursor"] is None
            )
            grouped_statistics_response = await send_http_request("GET", "/assets/statistics?group_by=frame_type_role")
            assert {
                (None, "capture"),
                ("dark", "unknown"),
            } <= {
                (
                    statistics_group_record["frame_type"],
                    statistics_group_record["role"],
                )
                for statistics_group_record in grouped_statistics_response["groups"]
            }
            await send_http_request("GET", "/assets/statistics?limit=1", 422)

    asyncio.run(verify_calibration_group_inventory_totals())


def test_project_routes_are_retired(tmp_path):
    """Retire legacy project endpoints from the HTTP route batch."""

    async def verify_retired_project_route():
        """Verify a formerly registered project path now returns 404."""
        async with (
            open_test_application(tmp_path) as bound_application_instance,
            create_route_test_client(
                *build_http_routes(bound_application_instance),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client,
        ):
            async with http_test_client.get("/astrophoto/v1/projects") as retired_route_response:
                assert retired_route_response.status == 404

    asyncio.run(verify_retired_project_route())


def test_library_rejects_legacy_project_tables_without_modifying_asset_references(tmp_path):
    """Reject legacy project tables while preserving existing Asset references."""

    async def verify_legacy_project_table_rejection():
        """Create legacy tables as administrator and verify rejection preserves their rows."""
        async with open_test_application(tmp_path) as bound_application_instance:
            with bound_application_instance.library_storage_manager.acquire_library_service_binding() as active_storage_binding:
                media_library_service = active_storage_binding.active_library_services.library_media_runtime
                asset_record_identifier, _, _ = create_asset_file(
                    media_library_service.database_transaction_manager,
                    media_library_service.managed_media_paths,
                )
        with _open_legacy_database(tmp_path) as administrator_database_session:
            administrator_database_session.execute("CREATE TABLE projects (id INTEGER PRIMARY KEY)")
            administrator_database_session.execute(
                "CREATE TABLE project_folders (id INTEGER PRIMARY KEY, project_id INTEGER REFERENCES projects(id))"
            )
            administrator_database_session.execute(
                "CREATE TABLE project_assets (folder_id INTEGER REFERENCES project_folders(id), "
                "asset_id INTEGER REFERENCES assets(media_asset_id) ON DELETE CASCADE)"
            )
            administrator_database_session.execute("INSERT INTO projects (id) VALUES (1)")
            administrator_database_session.execute("INSERT INTO project_folders (id, project_id) VALUES (1, 1)")
            administrator_database_session.execute(
                "INSERT INTO project_assets (folder_id, asset_id) VALUES (1, %s)",
                (asset_record_identifier,),
            )
        async with open_test_application(tmp_path) as bound_application_instance:
            assert bound_application_instance.library_storage_manager.read_library_storage_snapshot() == (
                "unavailable",
                None,
                ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH.value,
            )
        with _open_legacy_database(tmp_path) as administrator_database_session:
            assert administrator_database_session.execute(
                "SELECT media_asset_id FROM assets WHERE media_asset_id = %s",
                (asset_record_identifier,),
            ).fetchone() == (asset_record_identifier,)
            assert administrator_database_session.execute("SELECT asset_id FROM project_assets").fetchone() == (asset_record_identifier,)

    asyncio.run(verify_legacy_project_table_rejection())


@pytest.mark.parametrize(
    "invalid_query_path",
    [
        "/assets?capture_session_id=1&unassigned=true",
        "/assets/statistics?unassigned=null",
        "/assets?project_id=1",
    ],
)
def test_invalid_organization_filters_are_client_errors(tmp_path, invalid_query_path):
    """Reject retired or invalid organization query filters as client errors."""

    async def verify_invalid_organization_filter_rejection():
        """Send one invalid organization filter query and inspect its code."""
        async with _open_library_http_context(tmp_path) as (
            _,
            send_http_request,
        ):
            validation_error_payload = await send_http_request("GET", invalid_query_path, 422)
            assert validation_error_payload["code"] == "INVALID_REQUEST"

    asyncio.run(verify_invalid_organization_filter_rejection())
