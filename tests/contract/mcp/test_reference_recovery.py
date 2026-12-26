"""Verify receipt recovery independently of the response returned at submission."""

import asyncio

import numpy
import pytest
from fastmcp import Client
from fastmcp.client.transports import FastMCPTransport
from tests.support.application import open_test_application
from tests.support.image_samples import write_sixteen_bit_png

from astrophoto.mcp.registry import build_operation_catalog
from astrophoto.mcp.server import create_mcp_server


@pytest.mark.parametrize("reference_loss_mode", ["session", "eviction"])
def test_unconfirmed_import_reference_lifetime(tmp_path, monkeypatch, reference_loss_mode):
    async def verify_reference_recovery() -> None:
        """Verify reference loss recovery across sessions and eviction."""
        source_image_path = tmp_path / "sample.png"
        write_sixteen_bit_png(
            source_image_path,
            0,
            numpy.arange(16, dtype=numpy.uint16).reshape(4, 4, 1),
        )
        async with open_test_application(tmp_path / "data") as isolated_application_context:
            mcp_server_instance = create_mcp_server(build_operation_catalog(isolated_application_context))
            async with Client(mcp_server_instance, mode="legacy") as mcp_protocol_client:
                preview_tool_request = {
                    "name": "asset_import_preview",
                    "arguments": {
                        "media_type": "image",
                        "paths": [str(source_image_path)],
                    },
                }
                import_preview_payload = (await mcp_protocol_client.call_tool("call_tool", preview_tool_request)).structured_content
                commit_operation_arguments = {"preview_id": import_preview_payload["preview_id"]}
                # The caller lost the acceptance response. Do not replay the commit.
                await mcp_protocol_client.call_tool(
                    "call_tool",
                    {
                        "name": "asset_import_commit",
                        "arguments": commit_operation_arguments,
                    },
                )
                lookup_tool_request = {
                    "name": "asset_operation_lookup",
                    "arguments": commit_operation_arguments,
                }

                async def verify_rejected_reference(
                    lookup_protocol_client: Client[FastMCPTransport],
                ) -> None:
                    """Verify an unavailable reference produces the public input error.

                    Args:
                        lookup_protocol_client: Client checking an evicted or session-bound reference.
                    """
                    rejected_tool_result = await lookup_protocol_client.call_tool(
                        "call_tool",
                        lookup_tool_request,
                        raise_on_error=False,
                    )
                    assert rejected_tool_result.is_error
                    assert rejected_tool_result.structured_content
                    public_error_payload = rejected_tool_result.structured_content["error"]
                    assert public_error_payload["code"] == "INVALID_REQUEST"
                    assert public_error_payload["details"]["field"] == "preview_id"
                    assert public_error_payload["details"]["validation_type"] == "invalid_reference"

                lookup_operation_payload = (await mcp_protocol_client.call_tool("call_tool", lookup_tool_request)).structured_content
                media_operation_identifier = lookup_operation_payload["operation_id"]
                if reference_loss_mode == "eviction":
                    await mcp_protocol_client.call_tool("call_tool", preview_tool_request)
                    await verify_rejected_reference(mcp_protocol_client)

            async with Client(
                mcp_server_instance,
                mode="legacy",
            ) as fresh_protocol_client:
                await verify_rejected_reference(fresh_protocol_client)
                operation_listing_result = await fresh_protocol_client.call_tool(
                    "call_tool",
                    {
                        "name": "asset_operation_list",
                        "arguments": {"kind": "import"},
                    },
                )
                assert [
                    listed_operation_summary["operation_id"]
                    for listed_operation_summary in operation_listing_result.structured_content["items"]
                ] == [media_operation_identifier]
                operation_get_request = {
                    "name": "asset_operation_get",
                    "arguments": {"operation_id": media_operation_identifier},
                }
                async with asyncio.timeout(10):
                    while True:
                        operation_receipt_payload = (
                            await fresh_protocol_client.call_tool(
                                "call_tool",
                                operation_get_request,
                            )
                        ).structured_content
                        if operation_receipt_payload["status"] not in ("queued", "running"):
                            break
                        await asyncio.sleep(0.02)
                assert operation_receipt_payload["status"] == "completed"
                assert operation_receipt_payload["created_count"] == 1

    if reference_loss_mode == "eviction":
        monkeypatch.setattr("astrophoto.mcp.references.MAX_MCP_REFERENCES", 1)
    asyncio.run(verify_reference_recovery())
