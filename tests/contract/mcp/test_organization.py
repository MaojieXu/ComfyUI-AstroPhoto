"""Contract checks for retired project tools and asset reclassification."""

import asyncio
from functools import partial

import pytest
from fastmcp import Client
from tests.support.application import open_test_application
from tests.support.mcp import verify_tool_failure_response

from astrophoto.database.models import MediaAssetRecord
from astrophoto.mcp.registry import build_operation_catalog
from astrophoto.mcp.server import create_mcp_server


async def invoke_public_operation(
    mcp_protocol_client,
    public_operation_name,
    **operation_input_arguments,
):
    """Invoke one public MCP operation and return its structured payload.

    Args:
        mcp_protocol_client: Connected FastMCP client.
        public_operation_name: Declared public operation name.
        operation_input_arguments: Operation arguments forwarded through call_tool.

    Returns:
        Structured content returned by the public operation.
    """
    tool_call_response = await mcp_protocol_client.call_tool(
        "call_tool",
        {
            "name": public_operation_name,
            "arguments": operation_input_arguments,
        },
    )
    assert not tool_call_response.is_error
    return tool_call_response.structured_content


@pytest.mark.usefixtures("runtime_without_database")
def test_project_operations_are_retired(tmp_path):
    async def verify_retired_project_operations():
        """Verify that the agent catalog omits retired project operations."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            assert {listed_public_tool.name for listed_public_tool in await mcp_protocol_client.list_tools()} == {
                "usage_guide",
                "list_tool_categories",
                "list_category_tools",
                "call_tool",
            }
            category_listing_response = await mcp_protocol_client.call_tool(
                "list_tool_categories",
                {},
            )
            assert "projects" not in {
                category_description_record["name"]
                for category_description_record in category_listing_response.structured_content["categories"]
            }
            await verify_tool_failure_response(
                mcp_protocol_client,
                "call_tool",
                {"name": "project_list", "arguments": {}},
                "UNKNOWN_TOOL",
            )
            await verify_tool_failure_response(
                mcp_protocol_client,
                "call_tool",
                {"name": "asset_search", "arguments": {"project_id": 1}},
                "INVALID_REQUEST",
            )

    asyncio.run(verify_retired_project_operations())


def test_master_reclassification_moves_groups_without_changing_inventory(tmp_path):
    async def verify_asset_group_reclassification():
        """Verify frame-type edits move reported master groups without widening inventory."""
        async with (
            open_test_application(tmp_path) as isolated_application_context,
            Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
        ):
            with (
                isolated_application_context.library_storage_manager.acquire_library_service_binding() as library_service_binding,
                library_service_binding.active_library_services.asset_record_service.database_transaction_manager.open_write_transaction() as database_write_transaction,
            ):
                master_asset_record = MediaAssetRecord(
                    media_asset_name="Master",
                    asset_name_key="master",
                    asset_media_type="image",
                    media_asset_origin="imported",
                    media_asset_role="master",
                    asset_frame_type="dark",
                )
                database_write_transaction.database_write_session.add(master_asset_record)
                database_write_transaction.database_write_session.flush()
                master_asset_identifier = master_asset_record.media_asset_id
            bound_operation_invoker = partial(
                invoke_public_operation,
                mcp_protocol_client,
            )
            for asset_version_number, frame_type_name in enumerate(
                ("dark", "flat", "light"),
                start=1,
            ):
                if asset_version_number > 1:
                    await bound_operation_invoker(
                        "asset_update",
                        asset_id=master_asset_identifier,
                        expected_version=asset_version_number - 1,
                        frame_type=frame_type_name,
                    )
                asset_statistics_payload = await bound_operation_invoker(
                    "asset_statistics",
                    group_by="frame_type_role",
                    role=["master"],
                )
                assert asset_statistics_payload["totals"]["asset_count"] == 1
                assert [
                    (
                        statistics_group_record["frame_type"],
                        statistics_group_record["role"],
                        statistics_group_record["asset_count"],
                    )
                    for statistics_group_record in asset_statistics_payload["groups"]
                ] == [(frame_type_name, "master", 1)]
                asset_search_payload = await bound_operation_invoker(
                    "asset_search",
                    frame_type=["dark", "flat", "bias", "dark_flat"],
                    role=["master", "capture"],
                )
                assert [search_result_record["id"] for search_result_record in asset_search_payload["items"]] == (
                    [] if frame_type_name == "light" else [master_asset_identifier]
                )

    asyncio.run(verify_asset_group_reclassification())
