import asyncio

from fastmcp import Client
from pydantic import ValidationError
from tests.support.application import application
from tests.support.mcp import category_definitions

from astrophoto.mcp.operations.media import FlatMediaImportInput, OperationResult
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server
from astrophoto.schemas.media import AppendReceipt, ExportReceipt


def test_media_operations_share_assets_category_and_service(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            categories = (await client.call_tool("list_tool_categories", {})).structured_content["categories"]
            assert [item["name"] for item in categories].count("assets") == 1

            tools = {item["name"]: item for item in await category_definitions(client, "assets")}
            expected = {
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
            assert expected <= tools.keys()
            assert tools["media_capabilities"]["annotations"]["readOnlyHint"] is True
            assert tools["asset_import_commit"]["annotations"]["readOnlyHint"] is False
            assert tools["asset_export_destination"]["annotations"]["readOnlyHint"] is False
            assert tools["asset_export"]["annotations"]["readOnlyHint"] is False
            preview_fields = tools["asset_import_preview"]["inputSchema"]["properties"]
            assert "project_target" not in preview_fields
            assert {"media_type", "paths", "directory", "images", "sequence_frame", "preview_id", "indices"} <= preview_fields.keys()
            assert not {"source", "uploads"} & preview_fields.keys()
            commit_schema = tools["asset_import_commit"]["inputSchema"]
            assert set(commit_schema["properties"]) == {"preview_id"}
            assert commit_schema["properties"]["preview_id"]["type"] == "integer"
            assert tools["asset_import_preview"]["outputSchema"]["properties"]["preview_id"]["type"] == "integer"
            assert tools["asset_export"]["inputSchema"]["properties"]["destination"]["type"] == "integer"
            assert tools["asset_delete"]["inputSchema"]["properties"]["confirmation"]["type"] == "integer"
            assert tools["asset_search"]["inputSchema"]["properties"]["after"]["type"] == "integer"
            assert set(tools["asset_export_destination"]["inputSchema"]["properties"]) == {"directory"}
            assert {"asset_id", "expected_version", "destination", "idempotency_key"} <= tools["asset_export"]["inputSchema"][
                "properties"
            ].keys()
            destination_output = tools["asset_export_destination"]["outputSchema"]["properties"]
            assert set(destination_output) == {"destination", "display_name", "expires_at_utc"}
            lookup_schema = tools["asset_operation_lookup"]["inputSchema"]
            assert lookup_schema["oneOf"] == [{"required": ["preview_id"]}, {"required": ["kind", "idempotency_key"]}]
            output = tools["asset_operation_get"]["outputSchema"]
            variants = output.get("oneOf", output.get("anyOf", []))
            assert len(variants) == 4
            resolved = [
                output.get("$defs", {}).get(variant["$ref"].rsplit("/", 1)[-1], variant) if "$ref" in variant else variant
                for variant in variants
            ]
            assert any("verified_bytes" in variant.get("properties", {}) for variant in resolved)
            assert {
                "camera",
                "camera_id",
                "primary_optics",
                "primary_optics_id",
                "equipment_setup",
                "equipment_setup_id",
                "filter",
                "filter_id",
            } <= preview_fields.keys()
            assert "is_calibrated" in preview_fields
            assert {"operation_id", "unit_indices", "idempotency_key", "preview_id"} <= tools["asset_import_retry"]["inputSchema"][
                "properties"
            ].keys()
            assert {"operation_id", "after", "limit"} <= tools["asset_operation_get"]["inputSchema"]["properties"].keys()

            capabilities = await client.call_tool("call_tool", {"name": "media_capabilities", "arguments": {}})
            assert isinstance(capabilities.structured_content["items"], list)
            page = await client.call_tool("call_tool", {"name": "asset_operation_list", "arguments": {}})
            assert page.structured_content["items"] == []

    asyncio.run(exercise())


def test_flat_import_input_requires_one_source_and_exclusive_equipment_selector():
    try:
        FlatMediaImportInput(media_type="image")
    except ValidationError:
        pass
    else:
        raise AssertionError("A media source is required")

    try:
        FlatMediaImportInput(media_type="image", paths=["D:/Lights/M42.fit"], camera="Main", camera_id=1)
    except ValidationError:
        pass
    else:
        raise AssertionError("Equipment name and ID selectors are exclusive")


def test_operation_get_reads_one_snapshot_for_each_receipt(tmp_path):
    from sqlalchemy import event

    from astrophoto.database.repositories.media_operations import MediaOperationInput, MediaOperationItemInput, create_media_operation

    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            with app.storage.acquire_library_service_binding() as binding:
                database = binding.active_library_services.library_media_runtime.database_transaction_manager
                with database.open_write_transaction() as tx:
                    ids = {}
                    for kind in ("import", "export", "delete"):
                        ids[kind] = create_media_operation(
                            tx.database_write_session,
                            MediaOperationInput(
                                media_operation_kind=kind,
                                media_operation_caller_scope="agent",
                                media_operation_status="failed",
                                media_operation_phase="finished",
                                target_asset_id=5,
                                media_operation_idempotency_key=kind,
                                media_operation_request_digest="a" * 64,
                                media_operation_receipt={"path": "private"},
                            ),
                            (MediaOperationItemInput(operation_item_index=0, operation_unit_index=0, operation_stage_name="queued"),)
                            if kind == "import"
                            else (),
                        ).media_operation_id
            queries = []

            def record(connection, cursor, statement, parameters, context, executemany):
                if statement.startswith("SELECT") and "asset_operation" in statement:
                    queries.append(statement)

            event.listen(database._database_read_engine, "before_cursor_execute", record)
            try:
                for kind, operation_id in ids.items():
                    queries.clear()
                    args = {"name": "asset_operation_get", "arguments": {"operation_id": operation_id}}
                    result = (await client.call_tool("call_tool", args)).structured_content
                    assert result["kind"] == kind
                    assert "private" not in str(result)
                    assert len(queries) == (2 if kind == "import" else 1)
                    if kind == "import":
                        assert result["remaining"] == result["retryable_units"] == [0]
                    elif kind == "export":
                        assert result["asset_id"] == 5 and result["verified_bytes"] == 0
                    else:
                        assert result["resource_id"] == 5 and result["result"] == {}
            finally:
                event.remove(database._database_read_engine, "before_cursor_execute", record)

    asyncio.run(exercise())


def test_mcp_operation_result_preserves_pending_append_receipt_without_claiming_success():
    operation = OperationResult.model_validate(
        AppendReceipt(
            operation_id=9,
            kind="import",
            status="running",
            phase="copying",
            processed=1,
            total=3,
            cancel_requested=False,
            cancellable=True,
            cleanup_pending=False,
            created_at_utc="2026-12-18T09:00:00Z",
            updated_at_utc="2026-12-18T09:00:01Z",
            error=None,
            asset_id=4,
            added_count=None,
            file_count=None,
            row_version=None,
        )
    )
    result = operation.model_dump(mode="json")
    assert result["status"] == "running"
    assert result["asset_id"] == 4
    assert result["added_count"] is None
    assert result["file_count"] is None
    assert result["row_version"] is None


def test_mcp_operation_result_preserves_export_receipt_without_destination_path():
    operation = OperationResult.model_validate(
        ExportReceipt(
            operation_id=9,
            kind="export",
            status="completed",
            phase="finished",
            processed=2,
            total=2,
            cancel_requested=False,
            cancellable=False,
            cleanup_pending=False,
            created_at_utc="2026-12-18T09:00:00Z",
            updated_at_utc="2026-12-18T09:00:01Z",
            error=None,
            asset_id=4,
            file_count=2,
            copied_count=2,
            verified_bytes=4096,
            output_name="M42",
        )
    )
    result = operation.model_dump(mode="json")
    assert result["kind"] == "export"
    assert result["verified_bytes"] == 4096
    assert result["output_name"] == "M42"
    assert not {"directory", "path", "destination"}.intersection(result)
