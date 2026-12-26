"""Production HTTP and Streamable HTTP tools share one binding and event sink."""

import asyncio
import json
from threading import Barrier

import psycopg
import pytest
from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    RUNTIME_IDENTIFIER_HEADER,
)
from tests.support.equipment import CAMERA_PROFILE_PAYLOAD, invoke_equipment_operation
from tests.support.http import send_http_test_request
from tests.support.mcp import verify_tool_failure_response
from tests.support.postgres import open_postgres_connection
from tests.support.runtime_http import open_isolated_runtime

from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.host.events import RESOURCE_CHANGED_EVENT
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.setups import EquipmentSetupService


def test_bidirectional_visibility_scopes_and_confirmations(tmp_path, monkeypatch):
    published_event_payloads = []

    async def run_equipment_visibility_scenario():
        """Exercise bidirectional visibility and delete confirmations across protocols."""
        async with open_isolated_runtime(
            tmp_path,
            monkeypatch,
            lambda event_name_text, event_payload_record: (
                published_event_payloads.append(event_payload_record) if event_name_text == RESOURCE_CHANGED_EVENT else None
            ),
        ) as (
            test_http_client,
            test_mcp_client,
            request_header_values,
        ):
            expected_change_payload = {
                "scope": "equipment",
                "runtime_id": request_header_values[RUNTIME_IDENTIFIER_HEADER],
                "instance_id": request_header_values[INSTANCE_IDENTIFIER_HEADER],
            }
            created_equipment_item = await send_http_test_request(
                test_http_client,
                request_header_values,
                "POST",
                "/equipment",
                201,
                json=CAMERA_PROFILE_PAYLOAD,
            )
            created_equipment_identifier = created_equipment_item["id"]
            assert await invoke_equipment_operation(test_mcp_client, "get", id=created_equipment_identifier) == created_equipment_item
            updated_equipment_item = await invoke_equipment_operation(
                test_mcp_client,
                "update",
                id=created_equipment_identifier,
                expected_version=1,
                name="Updated",
            )
            assert (
                await send_http_test_request(
                    test_http_client,
                    request_header_values,
                    "GET",
                    "/equipment/" + str(created_equipment_identifier),
                )
                == updated_equipment_item
            )
            assert published_event_payloads == [expected_change_payload] * 2
            await invoke_equipment_operation(
                test_mcp_client,
                "create",
                name="Backup",
                product_name="Model",
                equipment_type="camera",
            )
            http_page_result = await send_http_test_request(
                test_http_client,
                request_header_values,
                "GET",
                "/equipment?limit=1&sort=name&direction=asc",
            )
            first_mcp_page = await invoke_equipment_operation(
                test_mcp_client,
                "list",
                limit=1,
                sort="name",
                direction="asc",
            )
            assert first_mcp_page["items"] == http_page_result["items"]
            assert isinstance(http_page_result["next_cursor"], str) and type(first_mcp_page["next_cursor"]) is int
            last_mcp_page = await invoke_equipment_operation(
                test_mcp_client,
                "list",
                after=first_mcp_page["next_cursor"],
                sort="name",
                direction="asc",
            )
            assert last_mcp_page["items"][0]["id"] == created_equipment_identifier and last_mcp_page["next_cursor"] is None
            created_setup_profile = await invoke_equipment_operation(
                test_mcp_client,
                "setup_create",
                name="Night",
                camera_id=created_equipment_identifier,
            )
            setup_resource_path = "/equipment-setups/" + str(created_setup_profile["id"])
            assert (
                await send_http_test_request(
                    test_http_client,
                    request_header_values,
                    "GET",
                    setup_resource_path,
                )
                == created_setup_profile
            )
            await invoke_equipment_operation(
                test_mcp_client,
                "update",
                id=created_equipment_identifier,
                expected_version=2,
                status="inactive",
            )
            assert not (
                await send_http_test_request(
                    test_http_client,
                    request_header_values,
                    "GET",
                    setup_resource_path,
                )
            )["availability"]["available"]
            await send_http_test_request(
                test_http_client,
                request_header_values,
                "PATCH",
                "/equipment/" + str(created_equipment_identifier),
                json={"expected_version": 3, "status": "active"},
            )
            assert (
                await invoke_equipment_operation(
                    test_mcp_client,
                    "setup_get",
                    id=created_setup_profile["id"],
                )
            )["availability"]["available"]
            deletion_impact_payload = await send_http_test_request(
                test_http_client,
                request_header_values,
                "GET",
                setup_resource_path + "/deletion-impact",
            )
            assert isinstance(deletion_impact_payload["confirmation"], str)
            await send_http_test_request(
                test_http_client,
                request_header_values,
                "DELETE",
                setup_resource_path,
                204,
                json={
                    "expected_version": 1,
                    "confirmation": deletion_impact_payload["confirmation"],
                },
            )
            deletion_impact_payload = await invoke_equipment_operation(
                test_mcp_client,
                "deletion_impact",
                id=created_equipment_identifier,
            )
            assert type(deletion_impact_payload["confirmation"]) is int
            assert await invoke_equipment_operation(
                test_mcp_client,
                "delete",
                id=created_equipment_identifier,
                expected_version=4,
                confirmation=deletion_impact_payload["confirmation"],
            ) == {"id": created_equipment_identifier}
            assert published_event_payloads == [expected_change_payload] * 8

    asyncio.run(run_equipment_visibility_scenario())


@pytest.mark.parametrize("competition_scenario_name", ["device", "setup", "delete"])
def test_cross_protocol_competition(tmp_path, monkeypatch, competition_scenario_name):
    published_event_payloads = []

    async def run_competition_scenario():
        """Race versioned updates or compete with deletion by creating a setup."""
        async with open_isolated_runtime(
            tmp_path,
            monkeypatch,
            lambda event_name_text, event_payload_record: (
                published_event_payloads.append(event_payload_record) if event_name_text == RESOURCE_CHANGED_EVENT else None
            ),
        ) as (
            test_http_client,
            test_mcp_client,
            request_header_values,
        ):
            created_camera_item = await invoke_equipment_operation(test_mcp_client, "create", **CAMERA_PROFILE_PAYLOAD)
            http_request_payload = {"expected_version": 1, "notes": "HTTP"}
            http_request_method = "PATCH"
            if competition_scenario_name == "setup":
                setup_profile_item = await invoke_equipment_operation(
                    test_mcp_client,
                    "setup_create",
                    camera_id=created_camera_item["id"],
                    name="Night",
                )
                created_accessory_item = await invoke_equipment_operation(
                    test_mcp_client,
                    "create",
                    name="Reducer",
                    equipment_type="optical_accessory",
                    product_name="Model",
                )
                resource_request_path = "/equipment-setups/" + str(setup_profile_item["id"])
                mcp_operation_name = "equipment_setup_update"
                mcp_operation_arguments = {
                    "id": setup_profile_item["id"],
                    "expected_version": 1,
                    "optical_accessory_ids": [created_accessory_item["id"]],
                }
            else:
                resource_request_path = "/equipment/" + str(created_camera_item["id"])
                mcp_operation_name = "equipment_update"
                mcp_operation_arguments = {
                    "id": created_camera_item["id"],
                    "expected_version": 1,
                    "notes": "MCP",
                }
            if competition_scenario_name == "delete":
                deletion_impact_payload = await send_http_test_request(
                    test_http_client,
                    request_header_values,
                    "GET",
                    resource_request_path + "/deletion-impact",
                )
                http_request_method = "DELETE"
                http_request_payload = {
                    "expected_version": 1,
                    "confirmation": deletion_impact_payload["confirmation"],
                }
                mcp_operation_name = "equipment_setup_create"
                mcp_operation_arguments = {
                    "name": "Night",
                    "camera_id": created_camera_item["id"],
                }

            protocol_competition_barrier = Barrier(2, timeout=5)

            def install_competition_barrier(equipment_service_class, method_name_text):
                """Wrap one service method with a shared race barrier.

                Args:
                    equipment_service_class: Service class whose method is replaced.
                    method_name_text: Method name replaced on the class.
                """
                original_service_method = getattr(equipment_service_class, method_name_text)

                def wait_through_barrier(
                    equipment_service_instance,
                    *profile_operation_arguments,
                    **operation_keyword_arguments,
                ):
                    """Wait for the competing protocol before delegating the write.

                    Args:
                        equipment_service_instance: Service instance receiving the call.
                        profile_operation_arguments: Positional service method arguments.
                        operation_keyword_arguments: Keyword service method arguments.

                    Returns:
                        Result returned by the original service method.
                    """
                    protocol_competition_barrier.wait()
                    return original_service_method(
                        equipment_service_instance,
                        *profile_operation_arguments,
                        **operation_keyword_arguments,
                    )

                monkeypatch.setattr(equipment_service_class, method_name_text, wait_through_barrier)

            if competition_scenario_name == "delete":
                install_competition_barrier(
                    EquipmentProfileService,
                    "delete_equipment_profile",
                )
                install_competition_barrier(
                    EquipmentSetupService,
                    "create_setup_profile",
                )
            else:
                install_competition_barrier(
                    EquipmentSetupService if competition_scenario_name == "setup" else EquipmentProfileService,
                    "update_setup_profile" if competition_scenario_name == "setup" else "update_equipment_profile",
                )
            published_event_payloads.clear()
            http_competition_response, mcp_competition_result = await asyncio.gather(
                test_http_client.request(
                    http_request_method,
                    HTTP_API_BASE_PATH + resource_request_path,
                    headers=request_header_values,
                    json=http_request_payload,
                ),
                test_mcp_client.call_tool(
                    "call_tool",
                    {
                        "name": mcp_operation_name,
                        "arguments": mcp_operation_arguments,
                    },
                    raise_on_error=False,
                ),
            )
            assert len(published_event_payloads) == 1
            if competition_scenario_name == "delete":
                if http_competition_response.status == 204:
                    assert mcp_competition_result.is_error and json.loads(mcp_competition_result.content[0].text)["error"]["details"][
                        "fields"
                    ] == {"camera_id": "missing_equipment"}
                    assert (await invoke_equipment_operation(test_mcp_client, "setup_list"))["total"] == 0
                else:
                    assert http_competition_response.status == 409 and (await http_competition_response.json())["error"]["details"] == {
                        "reason": "in_use"
                    }
                    assert not mcp_competition_result.is_error
                    assert (
                        await invoke_equipment_operation(
                            test_mcp_client,
                            "get",
                            id=created_camera_item["id"],
                        )
                    )["usage_summary"][0]["id"] == mcp_competition_result.structured_content["id"]
            else:
                assert http_competition_response.status in (200, 409) and mcp_competition_result.is_error == (
                    http_competition_response.status == 200
                )
                conflict_response_payload = (
                    json.loads(mcp_competition_result.content[0].text)
                    if mcp_competition_result.is_error
                    else await http_competition_response.json()
                )
                assert conflict_response_payload["error"]["code"] == "REVISION_CONFLICT" and conflict_response_payload["request_id"]
                winning_record_payload = (
                    await http_competition_response.json() if mcp_competition_result.is_error else mcp_competition_result.structured_content
                )
                winning_record_payload.pop("request_id", None)
                assert (
                    winning_record_payload["row_version"] == 2
                    and await send_http_test_request(
                        test_http_client,
                        request_header_values,
                        "GET",
                        resource_request_path,
                    )
                    == winning_record_payload
                )

    asyncio.run(run_competition_scenario())


def test_history_conflict_matches_both_protocols(tmp_path, monkeypatch):
    async def run_history_conflict_scenario():
        """Exercise the same conflict through HTTP and MCP."""
        async with open_isolated_runtime(tmp_path, monkeypatch, lambda *_: None) as (
            test_http_client,
            test_mcp_client,
            request_header_values,
        ):
            created_camera_item = await invoke_equipment_operation(test_mcp_client, "create", **CAMERA_PROFILE_PAYLOAD)
            other_camera_item = await invoke_equipment_operation(
                test_mcp_client,
                "create",
                **{**CAMERA_PROFILE_PAYLOAD, "name": "Backup"},
            )
            created_setup_profile = await invoke_equipment_operation(
                test_mcp_client,
                "setup_create",
                camera_id=created_camera_item["id"],
                name="Night",
            )
            with open_postgres_connection(
                tmp_path,
                is_write_enabled=True,
            ) as write_database_connection:
                write_database_connection.execute(
                    "UPDATE equipment_setups SET first_used_at_utc=created_at_utc WHERE equipment_profile_id=%s",
                    (created_setup_profile["id"],),
                )
                write_database_connection.commit()
            update_request_payload = {
                "expected_version": 1,
                "camera_id": other_camera_item["id"],
            }
            http_error_payload = await send_http_test_request(
                test_http_client,
                request_header_values,
                "PATCH",
                "/equipment-setups/" + str(created_setup_profile["id"]),
                409,
                json=update_request_payload,
            )
            mcp_error_payload = await verify_tool_failure_response(
                test_mcp_client,
                "call_tool",
                {
                    "name": "equipment_setup_update",
                    "arguments": {
                        **update_request_payload,
                        "id": created_setup_profile["id"],
                    },
                },
                "REVISION_CONFLICT",
            )
            assert http_error_payload["code"] == mcp_error_payload["code"]
            assert http_error_payload["details"] == mcp_error_payload["details"] == {"reason": "save_as_required"}
            assert "equipment_setup_create" in mcp_error_payload["message"]

    asyncio.run(run_history_conflict_scenario())


def test_mcp_receipt_loss_keeps_http_lookup_id(tmp_path, monkeypatch):
    original_create_method = EquipmentProfileService.create_equipment_profile

    def create_equipment_with_receipt_loss(equipment_service_instance, equipment_create_input):
        """Simulate receipt loss after committing the new equipment profile.

        Args:
            equipment_service_instance: Equipment profile service instance.
            equipment_create_input: Validated equipment profile creation input.

        Returns:
            Result returned by the original equipment creation method.
        """

        def commit_and_lose_receipt(database_transaction_connection):
            """Simulate a missing commit receipt.

            Args:
                database_transaction_connection: Driver connection committed before raising the error.
            """
            database_transaction_connection.commit()
            raise psycopg.OperationalError("lost receipt")

        with monkeypatch.context() as temporary_monkeypatch_context:
            temporary_monkeypatch_context.setattr(
                equipment_service_instance.database_transaction_manager._database_write_engine.dialect,
                "do_commit",
                commit_and_lose_receipt,
            )
            return original_create_method(equipment_service_instance, equipment_create_input)

    monkeypatch.setattr(
        EquipmentProfileService,
        "create_equipment_profile",
        create_equipment_with_receipt_loss,
    )

    async def run_receipt_loss_scenario():
        """Verify HTTP lookup can reconcile a lost MCP write receipt."""
        async with open_isolated_runtime(tmp_path, monkeypatch, lambda *_: None) as (
            test_http_client,
            test_mcp_client,
            request_header_values,
        ):
            write_unconfirmed_error = await verify_tool_failure_response(
                test_mcp_client,
                "call_tool",
                {"name": "equipment_create", "arguments": CAMERA_PROFILE_PAYLOAD},
                "WRITE_UNCONFIRMED",
            )
            assert "original instance" in write_unconfirmed_error["message"] and "Do not replay" in write_unconfirmed_error["message"]
            created_equipment_item = await send_http_test_request(
                test_http_client,
                request_header_values,
                "GET",
                "/equipment/" + str(write_unconfirmed_error["details"]["resource_id"]),
            )
            assert created_equipment_item["name"] == CAMERA_PROFILE_PAYLOAD["name"] and (await invoke_equipment_operation(test_mcp_client, "list"))["total"] == 1

    asyncio.run(run_receipt_loss_scenario())
