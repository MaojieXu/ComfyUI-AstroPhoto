"""Check equipment setup constraints and HTTP wire boundaries."""

import asyncio

from tests.support.equipment import CAMERA_PROFILE_PAYLOAD
from tests.support.http import open_http_test_application, send_http_test_request


def test_setup_and_device_constraints(tmp_path):
    """Exercise setup creation, constraints, updates, conflicts, and deletion."""

    async def verify_setup_and_device_constraints():
        """Run equipment setup mutations and verify public error projections."""
        async with open_http_test_application(tmp_path) as (
            http_test_client,
            authorized_request_headers,
        ):
            created_camera_profile = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/equipment",
                201,
                json=CAMERA_PROFILE_PAYLOAD,
            )
            device_item_path = "/equipment/" + str(created_camera_profile["id"])
            setup_collection_path = "/equipment-setups"
            setup_create_payload = {
                "camera_id": created_camera_profile["id"],
                "name": "Night",
            }
            for (
                extra_override_payload,
                invalid_field_name,
                expected_reason_code,
            ) in [
                (
                    {"camera_id": 99999},
                    "camera_id",
                    "missing_equipment",
                ),
                (
                    {"filter_ids": [created_camera_profile["id"]]},
                    "filter_ids",
                    "duplicate",
                ),
                (
                    {
                        "primary_optics_id": created_camera_profile["id"],
                        "camera_id": 99999,
                    },
                    "primary_optics_id",
                    "invalid_value",
                ),
            ]:
                validation_error_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    setup_collection_path,
                    422,
                    json={
                        **setup_create_payload,
                        **extra_override_payload,
                    },
                )
                assert (
                    validation_error_payload["code"] == "EQUIPMENT_VALIDATION_FAILED"
                    and validation_error_payload["details"]["fields"][invalid_field_name] == expected_reason_code
                )
            created_setup_profile = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                setup_collection_path,
                201,
                json=setup_create_payload,
            )
            setup_item_path = setup_collection_path + "/" + str(created_setup_profile["id"])
            assert created_setup_profile["components"][0]["equipment"]["id"] == created_camera_profile["id"]
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    setup_item_path,
                )
                == created_setup_profile
            )
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    setup_collection_path + "?q=ASI2600",
                )
            )["total"] == 1
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    setup_item_path + "/usage",
                )
            ) == {"counts": {}, "items": [], "next_cursor": None}
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    setup_item_path + "/usage?relation=equipment_setup",
                    422,
                )
            )["code"] == "INVALID_REQUEST"
            duplicate_error_payload = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                setup_collection_path,
                409,
                json=setup_create_payload,
            )
            assert duplicate_error_payload["details"] == {"reason": "name_taken"}
            locked_equipment_error = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "PATCH",
                device_item_path,
                409,
                json={"expected_version": 1, "equipment_type": "other"},
            )
            assert locked_equipment_error["details"] == {"reason": "type_locked"}
            blocked_device_impact = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                device_item_path + "/deletion-impact",
            )
            assert blocked_device_impact["blockers"] == ["equipment_setup"] and "confirmation" not in blocked_device_impact
            for invalid_patch_payload in (
                {"expected_version": True, "name": "Bad"},
                {"expected_version": 1},
                {"expected_version": 1, "filter_ids": None},
            ):
                assert (
                    await send_http_test_request(
                        http_test_client,
                        authorized_request_headers,
                        "PATCH",
                        setup_item_path,
                        422,
                        json=invalid_patch_payload,
                    )
                )["code"] == "INVALID_REQUEST"
            saved_setup_profile = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "PATCH",
                setup_item_path,
                json={
                    "expected_version": 1,
                    "notes": "Edited",
                    "primary_optics_id": None,
                    "other_ids": [],
                },
            )
            assert saved_setup_profile["row_version"] == 2
            conflict_error_payload = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "PATCH",
                setup_item_path,
                409,
                json={"expected_version": 1, "notes": "Stale"},
            )
            assert conflict_error_payload["code"] == "REVISION_CONFLICT" and "details" not in conflict_error_payload
            setup_deletion_impact = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                setup_item_path + "/deletion-impact",
            )
            invalid_delete_error = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "DELETE",
                setup_item_path,
                409,
                json={
                    "expected_version": 2,
                    "confirmation": "private-value",
                },
            )
            assert invalid_delete_error["details"] == {"reason": "confirmation_invalid"} and "private-value" not in str(
                invalid_delete_error
            )
            await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "DELETE",
                setup_item_path,
                204,
                json={
                    "expected_version": 2,
                    "confirmation": setup_deletion_impact["confirmation"],
                },
            )
            assert (
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    device_item_path,
                )
            )["type_change_allowed"]

    asyncio.run(verify_setup_and_device_constraints())


def test_http_does_not_accept_member_names(tmp_path):
    """Reject name selectors where the HTTP contract requires identifiers."""

    async def verify_http_rejects_member_names():
        """Reject a name where the HTTP contract requires an ID."""
        async with open_http_test_application(tmp_path) as (
            http_test_client,
            authorized_request_headers,
        ):
            created_camera_profile = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/equipment",
                201,
                json=CAMERA_PROFILE_PAYLOAD,
            )
            setup_create_payload = {
                "name": "Night",
                "camera_id": created_camera_profile["id"],
            }
            await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/equipment-setups",
                422,
                json={**setup_create_payload, "filters": []},
            )
            created_setup_profile = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/equipment-setups",
                201,
                json=setup_create_payload,
            )
            await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "PATCH",
                "/equipment-setups/" + str(created_setup_profile["id"]),
                422,
                json={"expected_version": 1, "camera": "Main", "notes": "must not change"},
            )

    asyncio.run(verify_http_rejects_member_names())
