import asyncio

from fastmcp import Client
from tests_new.support.equipment import application
from tests_new.support.mcp import failure

from astrophoto_new.mcp.operations import assets as asset_operations
from astrophoto_new.mcp.registry import build_catalog
from astrophoto_new.mcp.server import create_server


def test_asset_category_uses_shared_service_and_exposes_current_contract(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            assert len(asset_operations.operations(app)) == 27
            categories = (await client.call_tool("list_tool_categories", {})).structured_content["categories"]
            assert {item["name"] for item in categories} == {"equipment", "assets"}

            tools = (await client.call_tool("list_category_tools", {"category": "assets"})).structured_content["tools"]
            by_name = {item["name"]: item for item in tools}
            assert set(by_name) == {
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
            for item in tools:
                output = item["outputSchema"]
                assert isinstance(output, dict)
                assert output.get("type") == "object" or "oneOf" in output or "anyOf" in output or "$ref" in output
            assert by_name["asset_search"]["annotations"]["readOnlyHint"] is True
            assert by_name["asset_update"]["annotations"]["readOnlyHint"] is False
            assert by_name["asset_deletion_impact"]["annotations"]["readOnlyHint"] is True
            assert by_name["asset_delete"]["annotations"]["readOnlyHint"] is False
            assert set(by_name["asset_deletion_impact"]["inputSchema"]["properties"]) == {"asset_id"}
            assert by_name["asset_get"]["inputSchema"]["oneOf"] == [{"required": ["asset_id"]}, {"required": ["name"]}]
            assert set(by_name["asset_open_folder"]["inputSchema"]["properties"]) == {"asset_id"}
            assert {"asset_id", "file_id"} <= by_name["asset_frame_deletion_impact"]["inputSchema"]["properties"].keys()
            assert {"asset_id", "file_id", "expected_version", "confirmation", "idempotency_key"} <= by_name["asset_delete_frame"][
                "inputSchema"
            ]["properties"].keys()
            assert {"asset_id", "file_id", "expected_version", "source", "idempotency_key"} <= by_name["asset_repair"]["inputSchema"][
                "properties"
            ].keys()
            assert "D:/" not in str(by_name["asset_repair"])
            assert set(by_name["asset_repair"]["outputSchema"]["properties"]) == {"operation_id", "kind", "status"}
            assert set(by_name["asset_open_folder"]["outputSchema"]["properties"]) == {"asset_id", "opened"}
            assert {"asset_id", "expected_version", "destination", "idempotency_key"} <= by_name["asset_export"]["inputSchema"][
                "properties"
            ].keys()
            assert {"operation_id", "destination"} <= by_name["asset_export_verify"]["inputSchema"]["properties"].keys()
            assert set(by_name["asset_export_destination"]["outputSchema"]["properties"]) == {
                "destination",
                "display_name",
                "expires_at_utc",
            }
            assert by_name["asset_export_destination"]["outputSchema"]["properties"].get("directory") is None
            assert "MISSING" not in str(tools)

            page = (await client.call_tool("call_tool", {"name": "asset_search", "arguments": {"view": "compact"}})).structured_content
            assert page == {"items": [], "total": 0, "next_cursor": None}
            statistics = (await client.call_tool("call_tool", {"name": "asset_statistics", "arguments": {}})).structured_content
            assert statistics["totals"]["asset_count"] == 0
            assert statistics["groups"] == []

            await failure(client, "call_tool", {"name": "asset_search", "arguments": {"limit": "10"}}, "INVALID_REQUEST")
            await failure(client, "call_tool", {"name": "asset_get", "arguments": {"name": "missing"}}, "RESOURCE_NOT_FOUND")
            await failure(client, "call_tool", {"name": "asset_delete", "arguments": {"asset_id": 1}}, "INVALID_REQUEST")

    asyncio.run(exercise())


def test_search_default_limit_and_sort_across_pages(tmp_path):
    from astrophoto_new.database.models.assets import Asset

    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            with app.storage.acquire() as binding, binding.services.media.database.write() as tx:
                for i in range(11):
                    name = f"frame-{i:02}"
                    tx.session.add(Asset(name=name, name_key=name, media_type="image", role="capture", origin="imported"))
            args = {"sort": "name", "direction": "asc"}
            first = (await client.call_tool("call_tool", {"name": "asset_search", "arguments": args})).structured_content
            assert len(first["items"]) == 10 and first["next_cursor"]
            args["after"] = first["next_cursor"]
            last = (await client.call_tool("call_tool", {"name": "asset_search", "arguments": args})).structured_content
            assert [row["name"] for row in first["items"] + last["items"]] == [f"frame-{i:02}" for i in range(11)]
            assert last["next_cursor"] is None

    asyncio.run(exercise())
