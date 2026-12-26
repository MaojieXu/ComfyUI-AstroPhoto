"""Contract checks for MCP asset operations, schemas and equipment-name errors."""

import asyncio

from fastmcp import Client
from tests.support.application import open_test_application
from tests.support.equipment import CAMERA_PROFILE_PAYLOAD
from tests.support.mcp import fetch_category_definitions, verify_tool_failure_response

from astrophoto.mcp.operations import assets as asset_operation_module
from astrophoto.mcp.registry import build_operation_catalog
from astrophoto.mcp.server import create_mcp_server


def test_asset_category_uses_shared_service_and_exposes_current_contract(tmp_path):
    async def verify_asset_contract_surface():
        """Verify the declared asset operations and their public MCP schemas."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            assert len(asset_operation_module.build_domain_operations(isolated_application_context)) == 27
            category_description_records = (await mcp_protocol_client.call_tool("list_tool_categories", {})).structured_content[
                "categories"
            ]
            assert {category_description_record["name"] for category_description_record in category_description_records} == {
                "equipment",
                "assets",
            }

            category_tool_descriptions = await fetch_category_definitions(
                mcp_protocol_client,
                "assets",
            )
            category_tools_by_name = {
                tool_description_record["name"]: tool_description_record for tool_description_record in category_tool_descriptions
            }
            assert set(category_tools_by_name) == {
                "asset_search",
                "asset_statistics",
                "asset_get",
                "asset_files",
                "asset_references",
                "asset_provenance",
                "asset_update",
                "asset_set_frame_excluded",
                "asset_open_folder",
                "asset_resolve_files",
                "asset_deletion_impact",
                "asset_delete",
                "asset_frame_deletion_impact",
                "asset_delete_frame",
                "asset_repair",
                "media_capabilities",
                "asset_import_preview",
                "asset_import_plan",
                "asset_import_commit",
                "asset_import_retry",
                "asset_operation_list",
                "asset_operation_get",
                "asset_operation_lookup",
                "asset_operation_cancel",
                "asset_export_destination",
                "asset_export",
                "asset_export_verify",
            }
            for tool_description_record in category_tool_descriptions:
                declared_output_schema = tool_description_record["outputSchema"]
                assert isinstance(declared_output_schema, dict)
                assert (
                    declared_output_schema.get("type") == "object"
                    or "oneOf" in declared_output_schema
                    or "anyOf" in declared_output_schema
                    or "$ref" in declared_output_schema
                )
            assert category_tools_by_name["asset_search"]["annotations"]["readOnlyHint"] is True
            assert category_tools_by_name["asset_update"]["annotations"]["readOnlyHint"] is False
            assert category_tools_by_name["asset_deletion_impact"]["annotations"]["readOnlyHint"] is True
            assert category_tools_by_name["asset_delete"]["annotations"]["readOnlyHint"] is False
            assert set(category_tools_by_name["asset_deletion_impact"]["inputSchema"]["properties"]) == {"asset_id"}
            assert category_tools_by_name["asset_get"]["inputSchema"]["oneOf"] == [
                {"required": ["asset_id"]},
                {"required": ["name"]},
            ]
            assert set(category_tools_by_name["asset_open_folder"]["inputSchema"]["properties"]) == {"asset_id"}
            assert {
                "asset_id",
                "file_id",
            } <= category_tools_by_name["asset_frame_deletion_impact"]["inputSchema"]["properties"].keys()
            assert {
                "asset_id",
                "file_id",
                "expected_version",
                "confirmation",
                "idempotency_key",
            } <= category_tools_by_name["asset_delete_frame"]["inputSchema"]["properties"].keys()
            assert {
                "asset_id",
                "file_id",
                "expected_version",
                "source",
                "idempotency_key",
            } <= category_tools_by_name["asset_repair"]["inputSchema"]["properties"].keys()
            assert "D:/" not in str(category_tools_by_name["asset_repair"])
            repair_tool_description = category_tools_by_name["asset_repair"]
            assert "confirmation" in repair_tool_description["inputSchema"]["properties"]
            assert {
                output_schema_variant["$ref"].split("/")[-1] for output_schema_variant in repair_tool_description["outputSchema"]["anyOf"]
            } == {"AssetRepairPreviewRecord", "AcceptedMediaOperation"}
            assert set(category_tools_by_name["asset_open_folder"]["outputSchema"]["properties"]) == {"asset_id", "opened"}
            assert {
                "asset_id",
                "expected_version",
                "destination",
                "idempotency_key",
            } <= category_tools_by_name["asset_export"]["inputSchema"]["properties"].keys()
            assert {
                "operation_id",
                "destination",
            } <= category_tools_by_name["asset_export_verify"]["inputSchema"]["properties"].keys()
            assert set(category_tools_by_name["asset_export_destination"]["outputSchema"]["properties"]) == {
                "destination",
                "display_name",
                "expires_at_utc",
            }
            assert category_tools_by_name["asset_export_destination"]["outputSchema"]["properties"].get("directory") is None
            assert "MISSING" not in str(category_tool_descriptions)

            asset_search_payload = (
                await mcp_protocol_client.call_tool(
                    "call_tool",
                    {
                        "name": "asset_search",
                        "arguments": {"view": "compact"},
                    },
                )
            ).structured_content
            assert asset_search_payload == {
                "items": [],
                "total": 0,
                "next_cursor": None,
            }
            asset_statistics_payload = (
                await mcp_protocol_client.call_tool(
                    "call_tool",
                    {"name": "asset_statistics", "arguments": {}},
                )
            ).structured_content
            assert asset_statistics_payload["totals"]["asset_count"] == 0
            assert asset_statistics_payload["groups"] == []

            await verify_tool_failure_response(
                mcp_protocol_client,
                "call_tool",
                {"name": "asset_search", "arguments": {"limit": "10"}},
                "INVALID_REQUEST",
            )
            for invalid_read_arguments, expected_validation_type in (
                ({}, "target_required"),
                ({"asset_id": 1, "name": "private-value"}, "target_exclusive"),
            ):
                target_error_payload = await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {"name": "asset_get", "arguments": invalid_read_arguments},
                    "INVALID_REQUEST",
                )
                assert target_error_payload["details"] == {
                    "validation_type": expected_validation_type,
                    "related_fields": ["asset_id", "name"],
                }
            for asset_import_arguments in (
                {"paths": []},
                {"images": []},
                {"paths": ["test.fit"], "name": "one", "names": []},
            ):
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {
                        "name": "asset_import_preview",
                        "arguments": {
                            "media_type": "image",
                            **asset_import_arguments,
                        },
                    },
                    "INVALID_REQUEST",
                )
            await verify_tool_failure_response(
                mcp_protocol_client,
                "call_tool",
                {"name": "asset_get", "arguments": {"name": "missing"}},
                "RESOURCE_NOT_FOUND",
            )
            await verify_tool_failure_response(
                mcp_protocol_client,
                "call_tool",
                {"name": "asset_delete", "arguments": {"asset_id": 1}},
                "INVALID_REQUEST",
            )

    asyncio.run(verify_asset_contract_surface())


def test_search_default_limit_and_sort_across_pages(tmp_path):
    from astrophoto.database.models.assets import MediaAssetRecord

    async def verify_search_pagination_contract():
        """Verify default search paging and sort order across asset pages."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            with (
                isolated_application_context.library_storage_manager.acquire_library_service_binding() as library_service_binding,
                library_service_binding.active_library_services.library_media_runtime.database_transaction_manager.open_write_transaction() as database_write_transaction,
            ):
                for asset_fixture_index in range(11):
                    asset_display_name = f"frame-{asset_fixture_index:02}"
                    stored_asset_record = MediaAssetRecord(
                        media_asset_name=asset_display_name,
                        asset_name_key=asset_display_name,
                        asset_media_type="image",
                        media_asset_role="capture",
                        media_asset_origin="imported",
                    )
                    if asset_fixture_index == 0:
                        stored_asset_record.asset_exposure_seconds = 0.05
                        stored_asset_record.media_asset_gain = 0
                        stored_asset_record.sensor_temperature_celsius = -10
                        stored_asset_record.sensor_binning_factor = 2
                    database_write_transaction.database_write_session.add(stored_asset_record)
            shared_filter_values = {
                "gain": 0,
                "temperature_c": -10,
                "exposure_s": 0.05,
                "bin": 2,
            }
            for public_operation_name in ("asset_search", "asset_statistics"):
                asset_query_arguments = (
                    shared_filter_values
                    if public_operation_name == "asset_statistics"
                    else {**shared_filter_values, "sort": "gain", "view": "summary"}
                )
                asset_response_payload = (
                    await mcp_protocol_client.call_tool(
                        "call_tool",
                        {
                            "name": public_operation_name,
                            "arguments": asset_query_arguments,
                        },
                    )
                ).structured_content
                if public_operation_name == "asset_search":
                    assert asset_response_payload["total"] == 1
                    assert asset_response_payload["items"][0]["gain"] == 0
                else:
                    assert asset_response_payload["totals"]["asset_count"] == 1
            asset_query_arguments = {"sort": "name", "direction": "asc"}
            first_search_payload = (
                await mcp_protocol_client.call_tool(
                    "call_tool",
                    {"name": "asset_search", "arguments": asset_query_arguments},
                )
            ).structured_content
            assert len(first_search_payload["items"]) == 10
            assert first_search_payload["total"] == 11
            assert set(first_search_payload["items"][0]) == {"id", "name", "media_type", "file_count", "row_version", "match"}
            assert first_search_payload["next_cursor"]
            asset_query_arguments["after"] = first_search_payload["next_cursor"]
            asset_query_arguments["view"] = "summary"
            last_search_payload = (
                await mcp_protocol_client.call_tool(
                    "call_tool",
                    {"name": "asset_search", "arguments": asset_query_arguments},
                )
            ).structured_content
            assert [
                search_result_record["name"] for search_result_record in first_search_payload["items"] + last_search_payload["items"]
            ] == [f"frame-{frame_sequence_index:02}" for frame_sequence_index in range(11)]
            assert last_search_payload["next_cursor"] is None
            assert last_search_payload["total"] == first_search_payload["total"]
            assert "captured_at" in last_search_payload["items"][0]

    asyncio.run(verify_search_pagination_contract())


def test_equipment_names_use_one_read_and_reject_duplicates_before_lookup(tmp_path, monkeypatch):
    from astrophoto.database.connection.transactions import DatabaseTransactionManager
    from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupRecord
    from astrophoto.mcp.operations.media import FlatMediaImportInput
    from astrophoto.schemas.assets import AssetPageQueryInput, AssetStatisticsQueryInput

    async def verify_name_resolution_lookup_count():
        """Verify shared equipment-name resolution performs one read session."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            with (
                isolated_application_context.library_storage_manager.acquire_library_service_binding() as library_service_binding,
                library_service_binding.active_library_services.asset_record_service.database_transaction_manager.open_write_transaction() as database_write_transaction,
            ):
                for equipment_name_key, equipment_role_name in (
                    ("cam", "camera"),
                    ("scope", "primary_optics"),
                    ("ha", "filter"),
                    ("o3", "filter"),
                ):
                    database_write_transaction.database_write_session.add(
                        EquipmentProfileRecord(
                            equipment_profile_name=equipment_name_key,
                            equipment_name_key=equipment_name_key,
                            equipment_profile_equipment_type=equipment_role_name,
                            equipment_profile_product_name=equipment_name_key,
                        )
                    )
                database_write_transaction.database_write_session.add(
                    EquipmentSetupRecord(
                        equipment_profile_name="rig",
                        equipment_name_key="rig",
                    )
                )

            database_read_records = []
            open_read_session_method = DatabaseTransactionManager.open_read_session

            def record_database_read_session(database_transaction_manager):
                """Record one database read-session acquisition.

                Args:
                    database_transaction_manager: Transaction manager under observation.

                Returns:
                    The opened read-session context manager.
                """
                database_read_records.append(database_transaction_manager)
                return open_read_session_method(database_transaction_manager)

            monkeypatch.setattr(
                DatabaseTransactionManager,
                "open_read_session",
                record_database_read_session,
            )
            for public_operation_name in ("asset_search", "asset_statistics"):
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {
                        "name": public_operation_name,
                        "arguments": {"filters": ["Ha", "ha"]},
                    },
                    "INVALID_REQUEST",
                )
            assert not database_read_records
            equipment_name_arguments = {
                "camera": "CAM",
                "primary_optics": "scope",
                "equipment_setup": "rig",
            }
            with isolated_application_context.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                library_service_registry = library_service_binding.active_library_services
                resolved_asset_query = asset_operation_module.AssetSearchInput(
                    **equipment_name_arguments,
                    filters=["O3", "Ha"],
                ).resolve_query_input(library_service_registry, AssetPageQueryInput)
                assert len(database_read_records) == 1
                assert resolved_asset_query == AssetPageQueryInput(
                    camera_id=1,
                    primary_optics_id=2,
                    equipment_setup_id=1,
                    filter_id=[4, 3],
                    limit=10,
                )
                resolved_import_input = FlatMediaImportInput(
                    **equipment_name_arguments,
                    filter="Ha",
                    paths=["test.fit"],
                    media_type="image",
                ).convert_to_shared_input(library_service_registry)
                assert len(database_read_records) == 2
                assert resolved_import_input.filter_profile_identifier == 3
                direct_statistics_input = asset_operation_module.AssetStatisticsInput(camera_id=1)
                assert (
                    direct_statistics_input.resolve_query_input(
                        library_service_registry,
                        AssetStatisticsQueryInput,
                    )
                    is direct_statistics_input
                )
                assert len(database_read_records) == 2

    asyncio.run(verify_name_resolution_lookup_count())


def test_equipment_name_failures_project_public_validation_fields(tmp_path):
    async def verify_equipment_name_errors():
        """Check absent and wrong-role names across asset operations."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            missing_name_cases = (
                ("asset_search", {"camera": "private-value"}, "camera", "equipment_name_not_found", "equipment_list"),
                ("asset_search", {"filters": ["private-value"]}, "filters", "equipment_name_not_found", "equipment_list"),
                (
                    "asset_statistics",
                    {"filters": ["private-value"]},
                    "filters",
                    "equipment_name_not_found",
                    "equipment_list",
                ),
                (
                    "asset_search",
                    {"equipment_setup": "private-value"},
                    "equipment_setup",
                    "setup_name_not_found",
                    "equipment_setup_list",
                ),
                (
                    "asset_import_preview",
                    {"media_type": "image", "paths": ["test.fit"], "filter": "private-value"},
                    "filter",
                    "equipment_name_not_found",
                    "equipment_list",
                ),
                (
                    "asset_import_preview",
                    {"media_type": "image", "paths": ["test.fit"], "equipment_setup": "private-value"},
                    "equipment_setup",
                    "setup_name_not_found",
                    "equipment_setup_list",
                ),
            )
            for (
                operation_tool_name,
                operation_input_arguments,
                expected_public_field,
                expected_validation_type,
                expected_recovery_hint,
            ) in missing_name_cases:
                public_error_payload = await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {"name": operation_tool_name, "arguments": operation_input_arguments},
                    "INVALID_REQUEST",
                )
                assert public_error_payload["details"] == {
                    "field": expected_public_field,
                    "validation_type": expected_validation_type,
                }
                assert public_error_payload["stage"] == "resolve_equipment_names"
                assert public_error_payload["reason_code"] == expected_validation_type
                assert expected_recovery_hint in public_error_payload["message"]
                assert "numeric id or exact name" in public_error_payload["message"]
                assert "private-value" not in str(public_error_payload)

            created_camera_response = await mcp_protocol_client.call_tool(
                "call_tool",
                {"name": "equipment_create", "arguments": {**CAMERA_PROFILE_PAYLOAD, "name": "private-value"}},
            )
            assert not created_camera_response.is_error

            wrong_role_cases = (
                ("asset_search", {"filters": ["private-value"]}, "filters"),
                ("asset_statistics", {"filters": ["private-value"]}, "filters"),
                (
                    "asset_import_preview",
                    {"media_type": "image", "paths": ["test.fit"], "filter": "private-value"},
                    "filter",
                ),
            )
            for operation_tool_name, operation_input_arguments, expected_public_field in wrong_role_cases:
                public_error_payload = await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {"name": operation_tool_name, "arguments": operation_input_arguments},
                    "INVALID_REQUEST",
                )
                assert public_error_payload["details"] == {
                    "field": expected_public_field,
                    "validation_type": "equipment_name_not_found",
                }
                assert public_error_payload["stage"] == "resolve_equipment_names"
                assert public_error_payload["reason_code"] == "equipment_name_not_found"
                assert "numeric id or exact name" in public_error_payload["message"]
                assert "private-value" not in str(public_error_payload)

    asyncio.run(verify_equipment_name_errors())
