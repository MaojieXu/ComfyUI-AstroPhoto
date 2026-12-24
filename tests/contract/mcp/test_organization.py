import asyncio
from functools import partial

from fastmcp import Client
from tests.support.application import application
from tests.support.mcp import failure

from astrophoto.database.models import MediaAssetRecord
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server


async def invoke(client, operation, **arguments):
    response = await client.call_tool("call_tool", {"name": operation, "arguments": arguments})
    assert not response.is_error
    return response.structured_content


def test_project_operations_are_retired(tmp_path):
    async def exercise():
        """Verify that the agent catalog omits retired project operations."""
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            assert {tool.name for tool in await client.list_tools()} == {
                "usage_guide",
                "list_tool_categories",
                "list_category_tools",
                "call_tool",
            }
            result = await client.call_tool("list_tool_categories", {})
            assert "projects" not in {row["name"] for row in result.structured_content["categories"]}
            await failure(client, "call_tool", {"name": "project_list", "arguments": {}}, "UNKNOWN_TOOL")
            await failure(client, "call_tool", {"name": "asset_search", "arguments": {"project_id": 1}}, "INVALID_REQUEST")

    asyncio.run(exercise())


def test_master_reclassification_moves_groups_without_changing_inventory(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            with (
                app.storage.acquire_library_service_binding() as binding,
                binding.active_library_services.asset_record_service.database_transaction_manager.open_write_transaction() as tx,
            ):
                master = MediaAssetRecord(
                    media_asset_name="Master",
                    asset_name_key="master",
                    asset_media_type="image",
                    media_asset_origin="imported",
                    media_asset_role="master",
                    asset_frame_type="dark",
                )
                tx.database_write_session.add(master)
                tx.database_write_session.flush()
                key = master.media_asset_id
            call = partial(invoke, client)
            for version, frame in enumerate(("dark", "flat", "light"), start=1):
                if version > 1:
                    await call("asset_update", asset_id=key, expected_version=version - 1, frame_type=frame)
                stats = await call("asset_statistics", group_by="frame_type_role", role=["master"])
                assert stats["totals"]["asset_count"] == 1
                assert [(g["frame_type"], g["role"], g["asset_count"]) for g in stats["groups"]] == [(frame, "master", 1)]
                page = await call("asset_search", frame_type=["dark", "flat", "bias", "dark_flat"], role=["master", "capture"])
                assert [item["id"] for item in page["items"]] == ([] if frame == "light" else [key])

    asyncio.run(exercise())
