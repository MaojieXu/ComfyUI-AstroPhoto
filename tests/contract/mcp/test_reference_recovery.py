"""Verify receipt recovery independently of the response returned at submission."""

import asyncio

import numpy as np
import pytest
from fastmcp import Client
from fastmcp.client.transports import FastMCPTransport
from tests.support.application import application
from tests.support.image_samples import write_png16

from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server


@pytest.mark.parametrize("loss", ["session", "eviction"])
def test_unconfirmed_import_reference_lifetime(tmp_path, monkeypatch, loss):
    async def exercise() -> None:
        source = tmp_path / "sample.png"
        write_png16(source, 0, np.arange(16, dtype=np.uint16).reshape(4, 4, 1))
        async with application(tmp_path / "data") as app:
            server = create_server(build_catalog(app))
            async with Client(server, mode="legacy") as client:
                preview = {"name": "asset_import_preview", "arguments": {"media_type": "image", "paths": [str(source)]}}
                plan = (await client.call_tool("call_tool", preview)).structured_content
                args = {"preview_id": plan["preview_id"]}
                # The caller lost the acceptance response. Do not replay the commit.
                await client.call_tool("call_tool", {"name": "asset_import_commit", "arguments": args})
                lookup = {"name": "asset_operation_lookup", "arguments": args}

                async def rejected(connection: Client[FastMCPTransport]) -> None:
                    result = await connection.call_tool("call_tool", lookup, raise_on_error=False)
                    assert result.is_error and result.structured_content
                    error = result.structured_content["error"]
                    assert error["code"] == "INVALID_REQUEST"
                    assert error["details"]["field"] == "preview_id"
                    assert error["details"]["validation_type"] == "invalid_reference"

                found = (await client.call_tool("call_tool", lookup)).structured_content
                operation_id = found["operation_id"]
                if loss == "eviction":
                    await client.call_tool("call_tool", preview)
                    await rejected(client)

            async with Client(server, mode="legacy") as fresh:
                await rejected(fresh)
                listing = await fresh.call_tool("call_tool", {"name": "asset_operation_list", "arguments": {"kind": "import"}})
                assert [item["operation_id"] for item in listing.structured_content["items"]] == [operation_id]
                get = {"name": "asset_operation_get", "arguments": {"operation_id": operation_id}}
                async with asyncio.timeout(10):
                    while True:
                        receipt = (await fresh.call_tool("call_tool", get)).structured_content
                        if receipt["status"] not in ("queued", "running"):
                            break
                        await asyncio.sleep(0.02)
                assert receipt["status"] == "completed" and receipt["created_count"] == 1

    if loss == "eviction":
        monkeypatch.setattr("astrophoto.mcp.references.MAX_MCP_REFERENCES", 1)
    asyncio.run(exercise())
