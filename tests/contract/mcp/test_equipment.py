"""Contract checks for MCP equipment discovery, writes, errors and permissions."""

import asyncio
import json

import pytest
from fastmcp import Client
from tests.support.application import open_test_application
from tests.support.equipment import CAMERA_PROFILE_PAYLOAD, invoke_equipment_operation
from tests.support.mcp import fetch_category_definitions, verify_tool_failure_response

from astrophoto.mcp.discovery import PublicOperationCatalog
from astrophoto.mcp.operations import equipment
from astrophoto.mcp.registry import build_operation_catalog
from astrophoto.mcp.server import create_mcp_server


def resolve_input_property_schema(operation_input_schema, declared_property_name):
    """Resolve one tool property through its local JSON-schema reference.

    Args:
        operation_input_schema: Tool input schema containing properties and definitions.
        declared_property_name: Wire property name to resolve from the input schema.

    Returns:
        Resolved schema mapping for the requested input property.
    """
    resolved_property_schema = operation_input_schema["properties"][declared_property_name]
    while "$ref" in resolved_property_schema:
        referenced_schema_name = resolved_property_schema["$ref"].rsplit("/", 1)[-1]
        resolved_property_schema = operation_input_schema["$defs"][referenced_schema_name]
    return resolved_property_schema


async def request_equipment_call_error(
    mcp_protocol_client,
    equipment_operation_suffix,
    equipment_input_arguments,
    expected_error_code,
):
    """Request one equipment operation and verify its public error code.

    Args:
        mcp_protocol_client: Connected FastMCP client.
        equipment_operation_suffix: Operation suffix after the equipment_ prefix.
        equipment_input_arguments: Arguments forwarded to the equipment operation.
        expected_error_code: Expected public application error code.

    Returns:
        Sanitized public error payload.
    """
    return await verify_tool_failure_response(
        mcp_protocol_client,
        "call_tool",
        {
            "name": "equipment_" + equipment_operation_suffix,
            "arguments": equipment_input_arguments,
        },
        expected_error_code,
    )


def test_official_discovery_and_strict_arguments(equipment_query_root):
    async def verify_equipment_discovery_contract():
        """Verify equipment tool discovery and strict MCP input validation."""
        async with (
            open_test_application(equipment_query_root) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            assert {listed_public_tool.name for listed_public_tool in await mcp_protocol_client.list_tools()} == {
                "usage_guide",
                "list_tool_categories",
                "list_category_tools",
                "call_tool",
            }
            category_description_records = (await mcp_protocol_client.call_tool("list_tool_categories", {})).structured_content[
                "categories"
            ]
            assert {category_description_record["name"] for category_description_record in category_description_records} == {
                "equipment",
                "assets",
            }
            assert all(
                set(category_description_record) == {"name", "description"} for category_description_record in category_description_records
            )
            category_tool_descriptions = await fetch_category_definitions(
                mcp_protocol_client,
                "equipment",
            )
            assert len(category_tool_descriptions) == 14
            assert "MISSING" not in json.dumps(category_tool_descriptions)
            category_tools_by_name = {
                tool_description_record["name"]: tool_description_record for tool_description_record in category_tool_descriptions
            }
            for equipment_operation_prefix in ("equipment_", "equipment_setup_"):
                for operation_suffix_name in (
                    "list",
                    "get",
                    "create",
                    "update",
                    "usage",
                    "deletion_impact",
                    "delete",
                ):
                    tool_description_record = category_tools_by_name[equipment_operation_prefix + operation_suffix_name]
                    assert tool_description_record["annotations"] == {
                        "readOnlyHint": operation_suffix_name in {"list", "get", "usage", "deletion_impact"},
                        "openWorldHint": False,
                    }
                    assert tool_description_record["outputSchema"]["type"] == "object"
                    operation_input_schema = tool_description_record["inputSchema"]
                    if operation_suffix_name in {"get", "usage", "deletion_impact"}:
                        assert operation_input_schema["oneOf"] == [
                            {"required": ["id"]},
                            {"required": ["name"]},
                        ]
                    if operation_suffix_name not in {"create", "list"}:
                        assert resolve_input_property_schema(operation_input_schema, "id")["type"] == "integer"
                    await verify_tool_failure_response(
                        mcp_protocol_client,
                        equipment_operation_prefix + operation_suffix_name,
                        {},
                        "UNKNOWN_TOOL",
                    )
                update_input_schema = category_tools_by_name[equipment_operation_prefix + "update"]["inputSchema"]
                assert set(update_input_schema["required"]) == {
                    "id",
                    "expected_version",
                }
                assert resolve_input_property_schema(update_input_schema, "name")["type"] == "string"
                assert {"type": "null"} in resolve_input_property_schema(update_input_schema, "notes")["anyOf"]
                assert ("relation" in category_tools_by_name[equipment_operation_prefix + "usage"]["inputSchema"]["properties"]) == (
                    equipment_operation_prefix == "equipment_"
                )
                for extra_operation_argument in (
                    {},
                    {"name": None},
                    {"body": {"name": "New"}},
                ):
                    await verify_tool_failure_response(
                        mcp_protocol_client,
                        "call_tool",
                        {
                            "name": equipment_operation_prefix + "update",
                            "arguments": {
                                "id": 99999,
                                "expected_version": 1,
                                **extra_operation_argument,
                            },
                        },
                        "INVALID_REQUEST",
                    )
            await request_equipment_call_error(
                mcp_protocol_client,
                "list",
                {"limit": "50"},
                "INVALID_REQUEST",
            )
            await request_equipment_call_error(
                mcp_protocol_client,
                "create",
                {**CAMERA_PROFILE_PAYLOAD, "private-value": "private-value"},
                "INVALID_REQUEST",
            )
            assert (await invoke_equipment_operation(mcp_protocol_client, "list")) == {
                "items": [],
                "total": 0,
                "next_cursor": None,
            }

    asyncio.run(verify_equipment_discovery_contract())


def test_crud_error_details_and_no_sensitive_logging(tmp_path, caplog):
    async def verify_equipment_crud_error_logging():
        """Verify CRUD details, conflict recovery and sanitized failure logs."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            created_device_record = await invoke_equipment_operation(mcp_protocol_client, "create", **CAMERA_PROFILE_PAYLOAD)
            device_record_identifier = created_device_record["id"]
            assert await invoke_equipment_operation(mcp_protocol_client, "get", id=device_record_identifier) == created_device_record
            duplicate_name_error = await request_equipment_call_error(
                mcp_protocol_client,
                "create",
                CAMERA_PROFILE_PAYLOAD,
                "EQUIPMENT_CONFLICT",
            )
            assert duplicate_name_error["details"] == {"reason": "name_taken"}
            assert all(
                recovery_message_term in duplicate_name_error["message"]
                for recovery_message_term in (
                    "equipment_list",
                    "status=all",
                    "exact_name",
                )
            )
            invalid_setup_camera_error = await request_equipment_call_error(
                mcp_protocol_client,
                "setup_create",
                {"camera_id": 99999, "name": "private-value"},
                "EQUIPMENT_VALIDATION_FAILED",
            )
            assert invalid_setup_camera_error["details"] == {"fields": {"camera_id": "missing_equipment"}}
            created_setup_record = await invoke_equipment_operation(
                mcp_protocol_client,
                "setup_create",
                name="Night",
                camera_id=device_record_identifier,
            )
            setup_record_identifier = created_setup_record["id"]
            duplicate_setup_error = await request_equipment_call_error(
                mcp_protocol_client,
                "setup_create",
                {"name": "Night", "camera_id": device_record_identifier},
                "EQUIPMENT_CONFLICT",
            )
            assert "equipment_setup_list" in duplicate_setup_error["message"]
            assert (
                await invoke_equipment_operation(
                    mcp_protocol_client,
                    "setup_list",
                    exact_name="NIGHT",
                )
            )["items"][0]["id"] == setup_record_identifier
            assert (
                await invoke_equipment_operation(
                    mcp_protocol_client,
                    "setup_list",
                    exact_name=CAMERA_PROFILE_PAYLOAD["name"],
                )
            )["total"] == 0
            assert (await invoke_equipment_operation(mcp_protocol_client, "setup_list", q="ASI2600"))["items"][0]["id"] == setup_record_identifier
            assert (
                await invoke_equipment_operation(
                    mcp_protocol_client,
                    "setup_usage",
                    id=setup_record_identifier,
                )
            )["counts"] == {}
            await request_equipment_call_error(
                mcp_protocol_client,
                "setup_usage",
                {"id": setup_record_identifier, "relation": "equipment_setup"},
                "INVALID_REQUEST",
            )
            assert (
                await invoke_equipment_operation(
                    mcp_protocol_client,
                    "usage",
                    id=device_record_identifier,
                    relation="equipment_setup",
                )
            )["items"][0]["id"] == setup_record_identifier
            assert "confirmation" not in await invoke_equipment_operation(
                mcp_protocol_client,
                "deletion_impact",
                id=device_record_identifier,
            )
            updated_setup_record = await invoke_equipment_operation(
                mcp_protocol_client,
                "setup_update",
                id=setup_record_identifier,
                expected_version=1,
                notes="Note",
            )
            assert updated_setup_record == await invoke_equipment_operation(
                mcp_protocol_client,
                "setup_get",
                id=setup_record_identifier,
            )
            await invoke_equipment_operation(
                mcp_protocol_client,
                "update",
                id=device_record_identifier,
                expected_version=1,
                status="inactive",
            )
            inactive_member_error = await request_equipment_call_error(
                mcp_protocol_client,
                "setup_create",
                {"camera_id": device_record_identifier, "name": "Copy"},
                "EQUIPMENT_CONFLICT",
            )
            assert inactive_member_error["details"] == {"reason": "inactive_member"}
            spare_camera_record = await invoke_equipment_operation(
                mcp_protocol_client,
                "create",
                **{**CAMERA_PROFILE_PAYLOAD, "name": "Spare"},
            )
            other_camera_impact = await invoke_equipment_operation(
                mcp_protocol_client,
                "deletion_impact",
                id=spare_camera_record["id"],
            )
            for delete_operation_prefix, target_record_identifier in (
                ("setup_", setup_record_identifier),
                ("", device_record_identifier),
            ):
                deletion_impact_payload = await invoke_equipment_operation(
                    mcp_protocol_client,
                    delete_operation_prefix + "deletion_impact",
                    id=target_record_identifier,
                )
                base_delete_arguments = {
                    "id": target_record_identifier,
                    "expected_version": deletion_impact_payload["row_version"],
                }
                assert type(deletion_impact_payload["confirmation"]) is int
                await request_equipment_call_error(
                    mcp_protocol_client,
                    delete_operation_prefix + "delete",
                    {
                        **base_delete_arguments,
                        "confirmation": "private-value",
                    },
                    "INVALID_REQUEST",
                )
                public_error_payload = await request_equipment_call_error(
                    mcp_protocol_client,
                    delete_operation_prefix + "delete",
                    {
                        **base_delete_arguments,
                        "confirmation": other_camera_impact["confirmation"],
                    },
                    "EQUIPMENT_CONFLICT",
                )
                assert public_error_payload["details"] == {"reason": "confirmation_invalid"}
                assert f"equipment_{delete_operation_prefix}deletion_impact" in public_error_payload["message"]
                assert await invoke_equipment_operation(
                    mcp_protocol_client,
                    delete_operation_prefix + "delete",
                    confirmation=deletion_impact_payload["confirmation"],
                    **base_delete_arguments,
                ) == {"id": target_record_identifier}
                await request_equipment_call_error(
                    mcp_protocol_client,
                    delete_operation_prefix + "get",
                    {"id": target_record_identifier},
                    "RESOURCE_NOT_FOUND",
                )

    asyncio.run(verify_equipment_crud_error_logging())
    assert "private-value" not in caplog.text + "".join(
        log_file_path.read_text(encoding="utf8") for log_file_path in (tmp_path / "logs").glob("*.jsonl")
    )


@pytest.mark.usefixtures("runtime_without_database")
def test_model_error_recovery_uses_only_declared_fields(tmp_path):
    async def verify_model_error_recovery_fields():
        """Verify recovery messages and details use only declared input fields."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            base_update_arguments = {"id": 1, "expected_version": 1}
            for equipment_operation_prefix in ("", "setup_"):
                for (
                    operation_suffix_name,
                    invalid_operation_arguments,
                    expected_validation_type,
                    expected_related_fields,
                ) in [
                    ("get", {}, "target_required", ["id", "name"]),
                    ("usage", {"id": 1, "name": "private-value"}, "target_exclusive", ["id", "name"]),
                    ("list", {"q": "private-value", "exact_name": "A"}, "search_exclusive", ["q", "exact_name"]),
                    ("update", base_update_arguments, "empty_patch", None),
                ]:
                    public_error_payload = await request_equipment_call_error(
                        mcp_protocol_client,
                        equipment_operation_prefix + operation_suffix_name,
                        invalid_operation_arguments,
                        "INVALID_REQUEST",
                    )
                    assert public_error_payload["details"]["validation_type"] == expected_validation_type
                    assert public_error_payload["details"].get("related_fields") == expected_related_fields
                    assert public_error_payload["message"] != public_error_payload["code"]
            non_camera_payload = {
                **CAMERA_PROFILE_PAYLOAD,
                "equipment_type": "filter",
                "specifications": {},
            }
            for (
                operation_suffix_name,
                invalid_operation_arguments,
                expected_validation_type,
                expected_related_fields,
            ) in [
                ("setup_create", {"name": "A"}, "camera_required", ["camera_id", "camera"]),
                (
                    "setup_update",
                    {
                        **base_update_arguments,
                        "filters": [],
                        "filter_ids": [],
                    },
                    "selector_exclusive",
                    ["filter_ids", "filters"],
                ),
                (
                    "create",
                    non_camera_payload,
                    "camera_only",
                    ["equipment_type", "specifications"],
                ),
            ]:
                public_error_payload = await request_equipment_call_error(
                    mcp_protocol_client,
                    operation_suffix_name,
                    invalid_operation_arguments,
                    "INVALID_REQUEST",
                )
                assert public_error_payload["details"] == {
                    "validation_type": expected_validation_type,
                    "related_fields": expected_related_fields,
                }
            unknown_field_error = await request_equipment_call_error(
                mcp_protocol_client,
                "list",
                {"private-value": "private-value"},
                "INVALID_REQUEST",
            )
            assert unknown_field_error["details"] == {"validation_type": "extra_forbidden"}

    asyncio.run(verify_model_error_recovery_fields())


def test_permissions_rechecked_after_discovery(equipment_query_root):
    async def verify_permission_rechecks():
        """Verify visibility and read/write permissions are rechecked on calls."""
        async with open_test_application(equipment_query_root) as isolated_application_context:
            runtime_permission_state = {
                "visible": True,
                "read": True,
                "write": False,
            }
            declared_operation_definitions = equipment.build_domain_operations(
                isolated_application_context,
                operation_visibility_predicate=lambda: runtime_permission_state["visible"],
                can_read_operation=lambda: runtime_permission_state["read"],
                can_write_operation=lambda: runtime_permission_state["write"],
            )
            async with Client(
                create_mcp_server(
                    PublicOperationCatalog(
                        {"equipment": "Equipment"},
                        declared_operation_definitions,
                    )
                )
            ) as mcp_protocol_client:
                assert (await mcp_protocol_client.call_tool("list_tool_categories", {})).structured_content["categories"]
                await request_equipment_call_error(
                    mcp_protocol_client,
                    "create",
                    CAMERA_PROFILE_PAYLOAD,
                    "UNAUTHORIZED_STORAGE_OPERATION",
                )
                assert (await invoke_equipment_operation(mcp_protocol_client, "list"))["total"] == 0
                runtime_permission_state["read"] = False
                await request_equipment_call_error(
                    mcp_protocol_client,
                    "list",
                    {},
                    "UNAUTHORIZED_STORAGE_OPERATION",
                )
                runtime_permission_state["visible"] = False
                assert (await mcp_protocol_client.call_tool("list_tool_categories", {})).structured_content == {"categories": []}
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "list_category_tools",
                    {"category": "equipment"},
                    "UNKNOWN_CATEGORY",
                )
                await request_equipment_call_error(
                    mcp_protocol_client,
                    "create",
                    CAMERA_PROFILE_PAYLOAD,
                    "UNKNOWN_TOOL",
                )

    asyncio.run(verify_permission_rechecks())


def test_unavailable_storage_reports_storage_not_open(tmp_path):
    (tmp_path / "foreign").touch()

    async def verify_storage_unavailable_error():
        """Verify unavailable storage is distinct from a permission denial."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            await request_equipment_call_error(
                mcp_protocol_client,
                "list",
                {},
                "STORAGE_NOT_OPEN",
            )

    asyncio.run(verify_storage_unavailable_error())


def test_natural_names_only_select_read_targets(tmp_path):
    async def verify_natural_name_targets():
        """Verify exact names select read targets while writes require identifiers."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            created_device_record = await invoke_equipment_operation(
                mcp_protocol_client,
                "create",
                **{**CAMERA_PROFILE_PAYLOAD, "name": "Straße"},
            )
            created_setup_record = await invoke_equipment_operation(
                mcp_protocol_client,
                "setup_create",
                name="Straße",
                camera="STRASSE",
            )
            await invoke_equipment_operation(
                mcp_protocol_client,
                "update",
                id=created_device_record["id"],
                expected_version=1,
                status="inactive",
            )
            numeric_named_device = await invoke_equipment_operation(
                mcp_protocol_client,
                "create",
                **{**CAMERA_PROFILE_PAYLOAD, "name": str(created_device_record["id"])},
            )
            assert (
                (
                    await invoke_equipment_operation(
                        mcp_protocol_client,
                        "get",
                        name=numeric_named_device["name"],
                    )
                )["id"]
                == numeric_named_device["id"]
                != created_device_record["id"]
            )
            for equipment_operation_prefix, target_resource_record in (
                ("", created_device_record),
                ("setup_", created_setup_record),
            ):
                target_record_identifier = target_resource_record["id"]
                assert type(target_record_identifier) is int and target_record_identifier > 0
                for operation_suffix_name in ("get", "usage", "deletion_impact"):
                    equipment_operation_suffix = equipment_operation_prefix + operation_suffix_name
                    name_lookup_payload = await invoke_equipment_operation(
                        mcp_protocol_client,
                        equipment_operation_suffix,
                        name=" STRASSE ",
                    )
                    identifier_lookup_payload = await invoke_equipment_operation(
                        mcp_protocol_client,
                        equipment_operation_suffix,
                        id=target_record_identifier,
                    )
                    if name_lookup_payload.get("allowed"):
                        assert name_lookup_payload.pop("confirmation")
                        assert identifier_lookup_payload.pop("confirmation")
                    assert name_lookup_payload == identifier_lookup_payload
                for invalid_target_arguments in (
                    {},
                    {"id": target_record_identifier, "name": "Straße"},
                    {"id": True},
                    {"id": 0},
                    {"id": str(target_record_identifier)},
                    {"id": 2**53},
                    {"name": " "},
                ):
                    await request_equipment_call_error(
                        mcp_protocol_client,
                        equipment_operation_prefix + "get",
                        invalid_target_arguments,
                        "INVALID_REQUEST",
                    )
                await request_equipment_call_error(
                    mcp_protocol_client,
                    equipment_operation_prefix + "get",
                    {"name": "Stra"},
                    "RESOURCE_NOT_FOUND",
                )
                await request_equipment_call_error(
                    mcp_protocol_client,
                    equipment_operation_prefix + "update",
                    {"name": "Straße", "expected_version": 1},
                    "INVALID_REQUEST",
                )
                await request_equipment_call_error(
                    mcp_protocol_client,
                    equipment_operation_prefix + "delete",
                    {
                        "name": "Straße",
                        "expected_version": 1,
                        "confirmation": "x",
                    },
                    "INVALID_REQUEST",
                )

    asyncio.run(verify_natural_name_targets())
