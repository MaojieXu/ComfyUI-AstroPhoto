"""Check equipment profile HTTP operations, identity boundaries, and capabilities."""

import asyncio

import pytest
from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
)
from tests.support.equipment import CAMERA_PROFILE_PAYLOAD
from tests.support.http import open_http_test_application, send_http_test_request


def test_device_crud_and_usage(tmp_path):
    """Exercise equipment creation, listing, update, usage, and deletion."""

    async def verify_device_crud_and_usage():
        """Run the complete equipment profile lifecycle through HTTP."""
        async with open_http_test_application(tmp_path) as (
            http_test_client,
            authorized_request_headers,
        ):
            created_equipment_profile = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/equipment",
                201,
                json={**CAMERA_PROFILE_PAYLOAD, "specifications": {"cfa_pattern": "Mono"}},
            )
            equipment_item_path = "/equipment/" + str(created_equipment_profile["id"])
            assert created_equipment_profile["row_version"] == 1 and created_equipment_profile["notes"] is None
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    equipment_item_path,
                )
                == created_equipment_profile
            )
            await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/equipment",
                201,
                json={**CAMERA_PROFILE_PAYLOAD, "name": "Backup"},
            )
            newest_equipment_page = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                "/equipment?limit=1",
            )
            assert newest_equipment_page["items"][0]["name"] == "Backup"
            await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                "/equipment?direction=wrong",
                422,
            )
            exact_named_equipment_page = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                "/equipment?exact_name=BACKUP&status=all",
            )
            assert [equipment_profile_row["name"] for equipment_profile_row in exact_named_equipment_page["items"]] == ["Backup"]
            sorted_equipment_page = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                "/equipment?type=camera&limit=1&sort=name&direction=asc",
            )
            assert (
                sorted_equipment_page["total"] == 2
                and sorted_equipment_page["items"][0]["name"] == "Backup"
                and "notes" not in sorted_equipment_page["items"][0]
            )
            final_equipment_page = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                "/equipment",
                params={
                    "type": "camera",
                    "sort": "name",
                    "direction": "asc",
                    "after": sorted_equipment_page["next_cursor"],
                },
            )
            assert final_equipment_page["next_cursor"] is None and final_equipment_page["items"][0]["id"] == created_equipment_profile["id"]
            updated_equipment_profile = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "PATCH",
                equipment_item_path,
                json={
                    "expected_version": 1,
                    "specifications": {"cfa_pattern": None},
                },
            )
            assert updated_equipment_profile["specifications"] == {} and updated_equipment_profile["row_version"] == 2
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "PATCH",
                    equipment_item_path,
                    json={"expected_version": 2, "notes": None},
                )
                == updated_equipment_profile
            )
            equipment_usage_page = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                equipment_item_path + "/usage?relation=equipment_setup",
            )
            assert equipment_usage_page == {
                "counts": {"equipment_setup": 0},
                "items": [],
                "next_cursor": None,
            }
            deletion_impact_record = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                equipment_item_path + "/deletion-impact",
            )
            delete_request_payload = {
                "expected_version": 2,
                "confirmation": deletion_impact_record["confirmation"],
            }
            await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "DELETE",
                equipment_item_path,
                204,
                json=delete_request_payload,
            )
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    equipment_item_path,
                    404,
                )
            )["code"] == "RESOURCE_NOT_FOUND"

    asyncio.run(verify_device_crud_and_usage())


@pytest.mark.parametrize("resource_collection_path", ["/equipment", "/equipment-setups"])
def test_storage_identity_and_input_boundary(equipment_query_root, resource_collection_path):
    """Validate storage identity headers and public query/path input boundaries."""

    async def verify_storage_identity_and_inputs():
        """Exercise unauthorized, mismatched, and invalid equipment requests."""
        async with open_http_test_application(equipment_query_root) as (
            http_test_client,
            authorized_request_headers,
        ):
            for denied_request_headers in (
                {},
                {"X-AstroPhoto-Agent": "1"},
                {
                    **authorized_request_headers,
                    "Origin": "https://invalid.example",
                },
                {
                    **authorized_request_headers,
                    "X-AstroPhoto-Agent": "1",
                },
            ):
                denied_error_payload = await send_http_test_request(
                    http_test_client,
                    denied_request_headers,
                    "POST",
                    resource_collection_path,
                    403,
                    json={},
                )
                assert denied_error_payload["code"] == "UNAUTHORIZED_EQUIPMENT_OPERATION"
            for identity_header_name in (
                INSTANCE_IDENTIFIER_HEADER,
                RUNTIME_IDENTIFIER_HEADER,
            ):
                request_header_values_by_name = {
                    request_header_name: request_header_value
                    for request_header_name, request_header_value in authorized_request_headers.items()
                    if request_header_name != identity_header_name
                }
                assert (
                    await send_http_test_request(
                        http_test_client,
                        request_header_values_by_name,
                        "GET",
                        resource_collection_path,
                        422,
                    )
                )["code"] == "INVALID_REQUEST"
                for invalid_identity_headers in (
                    {
                        **authorized_request_headers,
                        identity_header_name: "wrong",
                    },
                    {
                        **authorized_request_headers,
                        identity_header_name: "",
                    },
                    [
                        *authorized_request_headers.items(),
                        (
                            identity_header_name,
                            authorized_request_headers[identity_header_name],
                        ),
                    ],
                ):
                    assert (
                        await send_http_test_request(
                            http_test_client,
                            invalid_identity_headers,
                            "GET",
                            resource_collection_path,
                            409,
                        )
                    )["code"] == "TARGET_INSTANCE_MISMATCH"
            for invalid_request_suffix in (
                "?limit=1&limit=2",
                "?limit=1.0",
                "/bad",
                "/0",
                "/01",
                "/-1",
                "/1.5",
                "/9007199254740992",
                "/12345678-1234-1234-1234-123456789abc",
                "?private-value=abc",
            ):
                validation_error_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    resource_collection_path + invalid_request_suffix,
                    422,
                )
                assert validation_error_payload["code"] == "INVALID_REQUEST" and "private-value" not in str(validation_error_payload)
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    resource_collection_path,
                    422,
                )
            )["code"] == "INVALID_REQUEST"
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    resource_collection_path,
                    422,
                    json={},
                )
            )["code"] == "INVALID_REQUEST"
            exclusive_error_payload = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                resource_collection_path + "?q=private-value&exact_name=Main",
                422,
            )
            assert exclusive_error_payload["details"] == {
                "location": "query",
                "validation_type": "search_exclusive",
                "related_fields": ["q", "exact_name"],
            }
            assert "private-value" not in str(exclusive_error_payload)
            invalid_cursor_error = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                resource_collection_path + "?after=bad",
                422,
            )
            assert invalid_cursor_error["code"] == "EQUIPMENT_VALIDATION_FAILED" and invalid_cursor_error["details"] == {
                "fields": {"after": "invalid_cursor"}
            }
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    resource_collection_path,
                )
            )["total"] == 0

    asyncio.run(verify_storage_identity_and_inputs())


@pytest.mark.parametrize(
    "installed_capability_groups",
    [
        (),
        ("equipment",),
        ("equipment_setups",),
        ("equipment", "equipment_setups"),
    ],
)
def test_capabilities_follow_installed_groups(equipment_query_root, installed_capability_groups):
    """Advertise and register capabilities only for installed route groups."""

    async def verify_capability_group_visibility():
        """Compare advertised capabilities with reachable equipment paths."""
        async with open_http_test_application(
            equipment_query_root,
            installed_capability_groups,
        ) as (http_test_client, authorized_request_headers):
            application_status_payload = await send_http_test_request(
                http_test_client,
                LOCAL_AUTHENTICATION_HEADERS,
                "GET",
                "/status",
            )
            assert application_status_payload["capabilities"] == {
                capability_group_name: {"available": True} for capability_group_name in installed_capability_groups
            }
            for capability_group_name in (
                "equipment",
                "equipment_setups",
            ):
                route_http_response = await http_test_client.get(
                    "/astrophoto/v1/" + capability_group_name.replace("_", "-"),
                    headers=authorized_request_headers,
                )
                assert route_http_response.status == (200 if capability_group_name in installed_capability_groups else 404)

    asyncio.run(verify_capability_group_visibility())


def test_unavailable_storage_keeps_declared_capabilities(tmp_path):
    """Keep declared capabilities visible while ready storage is unavailable."""
    (tmp_path / "foreign").touch()

    async def verify_unavailable_storage_capabilities():
        """Report declared capabilities and storage errors for unavailable storage."""
        async with open_http_test_application(
            tmp_path,
            is_storage_unavailable_expected=True,
        ) as (
            http_test_client,
            authorized_request_headers,
        ):
            application_status_payload = await send_http_test_request(
                http_test_client,
                LOCAL_AUTHENTICATION_HEADERS,
                "GET",
                "/status",
            )
            capability_status_map = application_status_payload["capabilities"]
            assert {
                "equipment",
                "equipment_setups",
                "assets",
                "asset_edit",
                "asset_frame_exclusion",
                "asset_relations",
                "asset_import",
                "tasks",
                "asset_append",
                "asset_library_copy",
            } <= capability_status_map.keys()
            assert all(
                capability_status_value
                == {
                    "available": False,
                    "reason_code": "storage_unavailable",
                }
                for capability_status_value in capability_status_map.values()
            )
            for protected_request_path in (
                "/equipment",
                "/equipment-setups",
            ):
                assert (
                    await send_http_test_request(
                        http_test_client,
                        authorized_request_headers,
                        "GET",
                        protected_request_path,
                        503,
                    )
                )["code"] == "STORAGE_NOT_OPEN"
            browser_request_headers = {
                **authorized_request_headers,
                "Sec-Fetch-Site": "same-origin",
            }
            assert (
                await send_http_test_request(
                    http_test_client,
                    browser_request_headers,
                    "GET",
                    "/assets",
                    503,
                )
            )["code"] == "STORAGE_NOT_OPEN"

    asyncio.run(verify_unavailable_storage_capabilities())
