"""Contract checks for MCP media import, export and durable operation tools."""

import asyncio

import pytest
from fastmcp import Client
from pydantic import ValidationError
from tests.support.application import open_test_application
from tests.support.mcp import fetch_category_definitions, verify_tool_failure_response

from astrophoto.mcp.operations.media import FlatMediaImportInput, MediaOperationResult
from astrophoto.mcp.registry import build_operation_catalog
from astrophoto.mcp.server import create_mcp_server
from astrophoto.schemas.media import AssetExportReceiptRecord, SequenceAppendReceiptRecord


def test_media_operations_share_assets_category_and_service(tmp_path):
    async def verify_media_category_contract():
        """Verify media operation schemas and shared assets-category exposure."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            category_description_records = (await mcp_protocol_client.call_tool("list_tool_categories", {})).structured_content[
                "categories"
            ]
            assert [category_description_record["name"] for category_description_record in category_description_records].count(
                "assets"
            ) == 1

            category_tools_by_name = {
                tool_description_record["name"]: tool_description_record
                for tool_description_record in await fetch_category_definitions(
                    mcp_protocol_client,
                    "assets",
                )
            }
            expected_operation_names = {
                "media_capabilities",
                "asset_import_preview",
                "asset_import_plan",
                "asset_import_commit",
                "asset_operation_list",
                "asset_operation_get",
                "asset_operation_lookup",
                "asset_operation_cancel",
                "asset_export_destination",
                "asset_export",
                "asset_export_verify",
            }
            assert expected_operation_names <= category_tools_by_name.keys()
            assert category_tools_by_name["media_capabilities"]["annotations"]["readOnlyHint"] is True
            assert category_tools_by_name["asset_import_commit"]["annotations"]["readOnlyHint"] is False
            assert category_tools_by_name["asset_export_destination"]["annotations"]["readOnlyHint"] is False
            assert category_tools_by_name["asset_export"]["annotations"]["readOnlyHint"] is False
            preview_input_properties = category_tools_by_name["asset_import_preview"]["inputSchema"]["properties"]
            assert "project_target" not in preview_input_properties
            assert {
                "media_type",
                "paths",
                "directory",
                "images",
                "sequence_frame",
                "preview_id",
                "indices",
            } <= preview_input_properties.keys()
            assert not {"source", "uploads"} & preview_input_properties.keys()
            commit_input_schema = category_tools_by_name["asset_import_commit"]["inputSchema"]
            assert set(commit_input_schema["properties"]) == {"preview_id"}
            assert commit_input_schema["properties"]["preview_id"]["type"] == "integer"
            assert category_tools_by_name["asset_import_preview"]["outputSchema"]["properties"]["preview_id"]["type"] == "integer"
            assert category_tools_by_name["asset_export"]["inputSchema"]["properties"]["destination"]["type"] == "integer"
            assert category_tools_by_name["asset_delete"]["inputSchema"]["properties"]["confirmation"]["type"] == "integer"
            assert category_tools_by_name["asset_search"]["inputSchema"]["properties"]["after"]["type"] == "integer"
            assert set(category_tools_by_name["asset_export_destination"]["inputSchema"]["properties"]) == {"directory"}
            assert {
                "asset_id",
                "expected_version",
                "destination",
                "idempotency_key",
            } <= category_tools_by_name["asset_export"]["inputSchema"]["properties"].keys()
            destination_output_properties = category_tools_by_name["asset_export_destination"]["outputSchema"]["properties"]
            assert set(destination_output_properties) == {
                "destination",
                "display_name",
                "expires_at_utc",
            }
            lookup_input_schema = category_tools_by_name["asset_operation_lookup"]["inputSchema"]
            assert lookup_input_schema["oneOf"] == [
                {"required": ["preview_id"]},
                {"required": ["kind", "idempotency_key"]},
            ]
            operation_get_output_schema = category_tools_by_name["asset_operation_get"]["outputSchema"]
            operation_get_variants = operation_get_output_schema.get(
                "oneOf",
                operation_get_output_schema.get("anyOf", []),
            )
            assert len(operation_get_variants) == 4
            resolved_output_variants = [
                (
                    operation_get_output_schema.get("$defs", {}).get(
                        output_schema_variant["$ref"].rsplit("/", 1)[-1],
                        output_schema_variant,
                    )
                    if "$ref" in output_schema_variant
                    else output_schema_variant
                )
                for output_schema_variant in operation_get_variants
            ]
            assert any(
                "verified_bytes" in output_schema_variant.get("properties", {}) for output_schema_variant in resolved_output_variants
            )
            assert {
                "camera",
                "camera_id",
                "primary_optics",
                "primary_optics_id",
                "equipment_setup",
                "equipment_setup_id",
                "filter",
                "filter_id",
            } <= preview_input_properties.keys()
            assert "is_calibrated" in preview_input_properties
            assert {
                "operation_id",
                "unit_indices",
                "idempotency_key",
                "preview_id",
            } <= category_tools_by_name["asset_import_retry"]["inputSchema"]["properties"].keys()
            assert {
                "operation_id",
                "after",
                "limit",
            } <= category_tools_by_name["asset_operation_get"]["inputSchema"]["properties"].keys()

            media_capabilities_result = await mcp_protocol_client.call_tool(
                "call_tool",
                {"name": "media_capabilities", "arguments": {}},
            )
            media_capability_items = media_capabilities_result.structured_content["items"]
            assert isinstance(media_capability_items, list) and media_capability_items
            for media_capability_record in media_capability_items:
                assert media_capability_record["import"] in {"supported", "conditional", "unsupported"}
                assert type(media_capability_record["probe"]) is bool
            operation_list_result = await mcp_protocol_client.call_tool(
                "call_tool",
                {"name": "asset_operation_list", "arguments": {}},
            )
            assert operation_list_result.structured_content["items"] == []

    asyncio.run(verify_media_category_contract())


@pytest.mark.usefixtures("runtime_without_database")
def test_media_page_operations_expose_strict_integer_inputs(tmp_path):
    async def verify_media_page_contracts():
        """Verify media page schemas and strict runtime limits."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            asset_category_tools_by_name = {
                tool_summary_record["name"]: tool_summary_record
                for tool_summary_record in await fetch_category_definitions(mcp_protocol_client, "assets")
            }
            for page_operation_name in ("asset_import_plan", "asset_operation_get", "asset_operation_list"):
                operation_schema_properties = asset_category_tools_by_name[page_operation_name]["inputSchema"]["properties"]
                after_schema_property = operation_schema_properties["after"]
                after_schema_variants = after_schema_property.get("anyOf", [after_schema_property])
                assert any(after_schema_variant.get("type") == "integer" for after_schema_variant in after_schema_variants)
                assert all(after_schema_variant.get("type") in {"integer", "null"} for after_schema_variant in after_schema_variants)
                assert operation_schema_properties["limit"]["type"] == "integer"
            list_schema_properties = asset_category_tools_by_name["asset_operation_list"]["inputSchema"]["properties"]
            assert "kind" in list_schema_properties and "view" in list_schema_properties
            for invalid_limit_value in ("10", "010", True):
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {"name": "asset_operation_list", "arguments": {"limit": invalid_limit_value}},
                    "INVALID_REQUEST",
                )
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {"name": "asset_operation_get", "arguments": {"operation_id": 99999, "limit": invalid_limit_value}},
                    "INVALID_REQUEST",
                )

    asyncio.run(verify_media_page_contracts())


def test_flat_import_input_requires_one_source_and_exclusive_equipment_selector():
    with pytest.raises(ValidationError, match="Provide exactly one source"):
        FlatMediaImportInput(media_type="image")
    with pytest.raises(ValidationError, match="Provide camera or camera_id"):
        FlatMediaImportInput(media_type="image", paths=["D:/Lights/M42.fit"], camera="Main", camera_id=1)


def test_operation_get_reads_one_snapshot_for_each_receipt(tmp_path):
    from sqlalchemy import event

    from astrophoto.database.repositories.media_operations import MediaOperationInput, MediaOperationItemInput, create_media_operation

    async def verify_operation_snapshot_reads():
        """Verify operation reads use one snapshot and hide private receipt fields."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            with isolated_application_context.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                database_transaction_manager = (
                    library_service_binding.active_library_services.library_media_runtime.database_transaction_manager
                )
                with database_transaction_manager.open_write_transaction() as database_write_transaction:
                    operation_identifiers_by_kind = {}
                    for media_operation_kind in ("import", "export", "delete"):
                        operation_identifiers_by_kind[media_operation_kind] = create_media_operation(
                            database_write_transaction.database_write_session,
                            MediaOperationInput(
                                media_operation_kind=media_operation_kind,
                                media_operation_caller_scope="agent",
                                media_operation_status="failed",
                                media_operation_phase="finished",
                                target_asset_id=5,
                                media_operation_idempotency_key=media_operation_kind,
                                media_operation_request_digest="a" * 64,
                                media_operation_receipt={"path": "private"},
                            ),
                            (MediaOperationItemInput(operation_item_index=0, operation_unit_index=0, operation_stage_name="queued"),)
                            if media_operation_kind == "import"
                            else (),
                        ).media_operation_id
            operation_select_statements = []

            def record_sql_query(
                database_connection_handle,
                database_cursor_object,
                sql_statement_text,
                sql_parameter_values,
                execution_context_record,
                is_executemany_operation,
            ):
                """Record public operation SELECT statements executed through SQLAlchemy.

                Args:
                    database_connection_handle: Connection executing the statement.
                    database_cursor_object: Cursor used for the statement.
                    sql_statement_text: Rendered SQL text.
                    sql_parameter_values: Bound SQL parameter values.
                    execution_context_record: SQLAlchemy execution context.
                    is_executemany_operation: Whether execution uses executemany mode.
                """
                if sql_statement_text.startswith("SELECT") and "asset_operation" in sql_statement_text:
                    operation_select_statements.append(sql_statement_text)

            event.listen(
                database_transaction_manager._database_read_engine,
                "before_cursor_execute",
                record_sql_query,
            )
            try:
                for (
                    media_operation_kind,
                    media_operation_identifier,
                ) in operation_identifiers_by_kind.items():
                    operation_select_statements.clear()
                    operation_get_request = {
                        "name": "asset_operation_get",
                        "arguments": {"operation_id": media_operation_identifier},
                    }
                    operation_get_response = (
                        await mcp_protocol_client.call_tool(
                            "call_tool",
                            operation_get_request,
                        )
                    ).structured_content
                    assert operation_get_response["kind"] == media_operation_kind
                    assert "private" not in str(operation_get_response)
                    assert len(operation_select_statements) == (2 if media_operation_kind == "import" else 1)
                    if media_operation_kind == "import":
                        assert operation_get_response["remaining"] == operation_get_response["retryable_units"] == [0]
                    elif media_operation_kind == "export":
                        assert operation_get_response["asset_id"] == 5
                        assert operation_get_response["verified_bytes"] == 0
                    else:
                        assert operation_get_response["resource_id"] == 5
                        assert operation_get_response["result"] == {}
            finally:
                event.remove(
                    database_transaction_manager._database_read_engine,
                    "before_cursor_execute",
                    record_sql_query,
                )

    asyncio.run(verify_operation_snapshot_reads())


def test_mcp_operation_result_preserves_pending_append_receipt_without_claiming_success():
    validated_operation_result = MediaOperationResult.model_validate(
        SequenceAppendReceiptRecord(
            media_operation_identifier=9,
            media_operation_kind="import",
            operation_status_kind="running",
            operation_phase_kind="copying",
            processed_item_count=1,
            total_item_count=3,
            is_cancellation_requested=False,
            is_operation_cancellable=True,
            is_cleanup_pending=False,
            created_at_utc="2026-12-18T09:00:00Z",
            updated_at_utc="2026-12-18T09:00:01Z",
            operation_error_record=None,
            target_asset_identifier=4,
            added_file_count=None,
            asset_file_count=None,
            asset_row_version=None,
        )
    )
    serialized_operation_result = validated_operation_result.model_dump(
        mode="json",
        by_alias=True,
    )
    assert serialized_operation_result["status"] == "running"
    assert serialized_operation_result["asset_id"] == 4
    assert serialized_operation_result["added_count"] is None
    assert serialized_operation_result["file_count"] is None
    assert serialized_operation_result["row_version"] is None


def test_mcp_operation_result_preserves_export_receipt_without_destination_path():
    validated_operation_result = MediaOperationResult.model_validate(
        AssetExportReceiptRecord(
            media_operation_identifier=9,
            media_operation_kind="export",
            operation_status_kind="completed",
            operation_phase_kind="finished",
            processed_item_count=2,
            total_item_count=2,
            is_cancellation_requested=False,
            is_operation_cancellable=False,
            is_cleanup_pending=False,
            created_at_utc="2026-12-18T09:00:00Z",
            updated_at_utc="2026-12-18T09:00:01Z",
            operation_error_record=None,
            exported_asset_identifier=4,
            exported_file_count=2,
            copied_file_count=2,
            verified_byte_count=4096,
            output_file_name="M42",
        )
    )
    serialized_operation_result = validated_operation_result.model_dump(
        mode="json",
        by_alias=True,
    )
    assert serialized_operation_result["kind"] == "export"
    assert serialized_operation_result["verified_bytes"] == 4096
    assert serialized_operation_result["output_name"] == "M42"
    assert not {"directory", "path", "destination"}.intersection(serialized_operation_result)
