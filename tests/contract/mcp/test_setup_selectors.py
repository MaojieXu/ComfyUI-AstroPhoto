"""Equipment name selectors are opt-in per role and limited to MCP writes."""

import asyncio

import pytest
from fastmcp import Client
from pydantic import ValidationError
from tests.support.application import open_test_application
from tests.support.equipment import CAMERA_PROFILE_PAYLOAD, invoke_equipment_operation
from tests.support.mcp import fetch_category_definitions, verify_tool_failure_response

from astrophoto.mcp.operations.equipment_inputs import SetupUpdateInput
from astrophoto.mcp.registry import build_operation_catalog
from astrophoto.mcp.server import create_mcp_server
from astrophoto.schemas.equipment_setup import EquipmentSetupCreateSelectionInput

TEST_RESOURCE_ID = 1


@pytest.mark.parametrize(
    "exclusive_role_pair",
    [
        {"camera": "Main", "camera_id": TEST_RESOURCE_ID},
        {"primary_optics": None, "primary_optics_id": None},
        {"optical_accessories": [], "optical_accessory_ids": []},
        {"filters": ["Ha"], "filter_ids": [TEST_RESOURCE_ID]},
        {"others": [], "other_ids": [TEST_RESOURCE_ID]},
    ],
)
def test_exclusive_roles_even_when_empty(exclusive_role_pair):
    with pytest.raises(ValidationError):
        EquipmentSetupCreateSelectionInput.model_validate({"name": "Night", "camera": "Main", **exclusive_role_pair})
    with pytest.raises(ValidationError):
        SetupUpdateInput.model_validate({"id": TEST_RESOURCE_ID, "expected_version": 1, **exclusive_role_pair})


@pytest.mark.parametrize(
    "invalid_setup_selectors",
    [
        {},
        {"camera": " "},
        {"camera": None},
        {"camera": "A", "filters": [None]},
        {"camera": "A", "filter_ids": ["Ha"]},
        {"camera": "A", "others": "X"},
    ],
)
def test_missing_camera_and_invalid_values(invalid_setup_selectors):
    with pytest.raises(ValidationError):
        EquipmentSetupCreateSelectionInput.model_validate({"name": "Night", **invalid_setup_selectors})


def test_progressive_discovery_and_real_mcp_writes(tmp_path):
    async def verify_setup_selector_contract():
        """Verify setup selector schemas and rollback-safe MCP writes."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            category_tool_descriptions = await fetch_category_definitions(
                mcp_protocol_client,
                "equipment",
            )
            operation_schemas_by_name = {
                tool_description_record["name"]: tool_description_record["inputSchema"]
                for tool_description_record in category_tool_descriptions
            }
            assert len(category_tool_descriptions) == 14
            for setup_operation_name in (
                "equipment_setup_create",
                "equipment_setup_update",
            ):
                operation_input_schema = operation_schemas_by_name[setup_operation_name]
                assert {
                    "camera",
                    "primary_optics",
                    "optical_accessories",
                    "filters",
                    "others",
                } <= operation_input_schema["properties"].keys()
                assert len(operation_input_schema["allOf"]) == 5
            assert operation_schemas_by_name["equipment_setup_create"]["anyOf"] == [
                {"required": ["camera"]},
                {"required": ["camera_id"]},
            ]
            first_camera_record = await invoke_equipment_operation(mcp_protocol_client, "create", **CAMERA_PROFILE_PAYLOAD)
            second_camera_record = await invoke_equipment_operation(
                mcp_protocol_client,
                "create",
                **{**CAMERA_PROFILE_PAYLOAD, "name": "Straße"},
            )
            primary_optics_record = await invoke_equipment_operation(
                mcp_protocol_client,
                "create",
                name="Main optic",
                product_name="Lens",
                equipment_type="primary_optics",
            )
            created_setup_record = await invoke_equipment_operation(
                mcp_protocol_client,
                "setup_create",
                name="Night",
                camera=" STRASSE ",
                primary_optics_id=primary_optics_record["id"],
            )
            assert [equipment_component_record["equipment"]["id"] for equipment_component_record in created_setup_record["components"]] == [
                second_camera_record["id"],
                primary_optics_record["id"],
            ]
            assert created_setup_record["row_version"] == 1
            updated_setup_record = await invoke_equipment_operation(
                mcp_protocol_client,
                "setup_update",
                id=created_setup_record["id"],
                expected_version=1,
                camera="main",
                primary_optics=None,
            )
            assert [equipment_component_record["equipment"]["id"] for equipment_component_record in updated_setup_record["components"]] == [
                first_camera_record["id"]
            ]
            assert updated_setup_record["row_version"] == 2
            for (
                invalid_selector_fields,
                expected_error_code,
                expected_field_details,
            ) in [
                ({"camera": "ASI2600"}, "EQUIPMENT_VALIDATION_FAILED", {"camera": "missing_equipment"}),
                ({"camera": "Mai"}, "EQUIPMENT_VALIDATION_FAILED", {"camera": "missing_equipment"}),
                ({"camera": "Main optic"}, "EQUIPMENT_VALIDATION_FAILED", {"camera": "invalid_value"}),
                (
                    {"camera": "Main", "camera_id": first_camera_record["id"]},
                    "INVALID_REQUEST",
                    None,
                ),
            ]:
                public_error_payload = await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {
                        "name": "equipment_setup_update",
                        "arguments": {
                            "id": created_setup_record["id"],
                            "expected_version": 2,
                            "notes": "must roll back",
                            **invalid_selector_fields,
                        },
                    },
                    expected_error_code,
                )
                if expected_field_details:
                    assert public_error_payload["details"]["fields"] == expected_field_details
            assert (
                await invoke_equipment_operation(
                    mcp_protocol_client,
                    "setup_get",
                    id=created_setup_record["id"],
                )
                == updated_setup_record
            )

    asyncio.run(verify_setup_selector_contract())
