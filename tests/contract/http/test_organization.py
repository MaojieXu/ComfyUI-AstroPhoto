"""Check calibration statistics against the filtered inventory."""

import asyncio
from contextlib import asynccontextmanager
from functools import partial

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
from astrophoto.database.models import MediaAssetRecord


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
                for asset_fixture_index, (
                    frame_type_value,
                    asset_role_value,
                ) in enumerate(frame_role_fixtures):
                    asset_record_identifier, _, _ = create_asset_file(
                        media_library_service.database_transaction_manager,
                        media_library_service.managed_media_paths,
                        asset_display_name=f"Frame {asset_fixture_index}",
                    )
                    with media_library_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                        media_asset_record = database_write_transaction.database_write_session.get(
                            MediaAssetRecord, asset_record_identifier
                        )
                        media_asset_record.asset_frame_type = frame_type_value
                        media_asset_record.media_asset_role = asset_role_value
                        if asset_fixture_index < len(frame_role_fixtures) - 1:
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
