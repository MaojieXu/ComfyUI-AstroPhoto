"""Follow small real FITS images from HTTP imports through MCP retrieval."""

import asyncio
import time
from pathlib import Path

import numpy as np
from astropy.io import fits
from fastmcp import Client
from tests.support.application import INSTANCE, LOCAL, RUNTIME, application
from tests.support.http import client_for, request

from astrophoto.api.registry import build_routes
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server


async def _verify_agent_export(http, headers, mcp, tmp_path, asset, source):
    """Check the exported asset through the agent interface."""
    destination = tmp_path / "exports"
    destination.mkdir()
    directory = {"directory": str(destination)}
    workbench = await request(http, headers, "POST", "/asset-export-destinations", json=directory)
    args = {
        "asset_id": asset["id"],
        "expected_version": asset["row_version"],
        "idempotency_key": "agent-export",
        "destination": workbench["destination"],
    }
    denied = await mcp.call_tool("call_tool", {"name": "asset_export", "arguments": args}, raise_on_error=False)
    assert denied.is_error
    authorized = await mcp.call_tool("call_tool", {"name": "asset_export_destination", "arguments": directory})
    args["destination"] = authorized.structured_content["destination"]
    assert type(args["destination"]) is int and isinstance(workbench["destination"], str)
    accepted = await mcp.call_tool("call_tool", {"name": "asset_export", "arguments": args})
    operation_id = accepted.structured_content["operation_id"]
    key = {"kind": "export", "idempotency_key": args["idempotency_key"]}
    lookup = await mcp.call_tool("call_tool", {"name": "asset_operation_lookup", "arguments": key})
    assert lookup.structured_content["operation_id"] == operation_id
    deadline = time.monotonic() + 10
    while True:
        result = await mcp.call_tool("call_tool", {"name": "asset_operation_get", "arguments": {"operation_id": operation_id}})
        receipt = result.structured_content
        if receipt["status"] not in ("queued", "running"):
            break
        assert time.monotonic() < deadline, "MCP export timed out"
        await asyncio.sleep(0.02)
    assert receipt["status"] == "completed"
    assert receipt["copied_count"] == 1
    assert str(destination) not in str(receipt)
    (output,) = (destination / receipt["output_name"]).iterdir()
    assert output.read_bytes() == source.read_bytes()


async def _import_image(http, headers, source, name, mcp):
    """Check idempotency and the published receipt through both protocols."""
    plan = await request(
        http,
        headers,
        "POST",
        "/asset-imports/preview",
        json={
            "media_type": "image",
            "source": {"kind": "host_paths", "paths": [str(source)]},
            "name": name,
            "capture_fields": {"captured_at": "2026-12-01T23:45:00.123456+08:00"},
            "frame_type": "light",
            "role": "capture",
        },
    )
    assert plan["state"] == "ready"
    assert plan["planned_asset_count"] == 1

    accepted = await request(
        http,
        headers,
        "POST",
        "/asset-imports",
        status=202,
        json={"preview_id": plan["preview_id"], "idempotency_key": "cross-protocol-import"},
    )
    operation_id = accepted["operation_id"]
    lookup_path = "/storage/operations/lookup"
    key = {"kind": "import", "idempotency_key": "cross-protocol-import"}
    found = await request(http, headers, "POST", lookup_path, json=key)
    assert found["operation_id"] == operation_id
    await request(http, headers, "POST", lookup_path, status=404, json={**key, "original_operation_id": operation_id})
    await request(http, headers, "POST", lookup_path, status=404, json={**key, "idempotency_key": "missing"})
    deadline = time.monotonic() + 10
    while True:
        receipt = await request(http, headers, "GET", f"/asset-imports/{operation_id}")
        if receipt["status"] in {"completed", "failed", "cancelled"}:
            break
        assert time.monotonic() < deadline, "HTTP import did not finish before timeout"
        await asyncio.sleep(0.02)

    assert receipt["status"] == "completed"
    assert receipt["created_count"] == 1
    mcp_receipt = await mcp.call_tool("call_tool", {"name": "asset_operation_get", "arguments": {"operation_id": operation_id}})
    assert mcp_receipt.structured_content["created"] == receipt["created"]
    imported = receipt["created"][0]
    imported["asset_id"]
    assert imported["media_type"] == "image"
    assert imported["file_count"] == 1
    return imported


async def _compare_views(http, headers, mcp, imported, name):
    """Compare the summary, detail and file projections across protocols."""
    asset_id = imported["asset_id"]
    http_page = await request(
        http,
        headers,
        "GET",
        "/assets",
        params={"media_type": "image", "q": name},
    )
    assert http_page["total"] == 1
    http_summary = http_page["items"][0]
    http_detail = await request(http, headers, "GET", f"/assets/{asset_id}")
    http_files = await request(
        http,
        headers,
        "GET",
        f"/assets/{asset_id}/files",
        params={"expected_version": str(http_detail["row_version"])},
    )

    search = await mcp.call_tool(
        "call_tool",
        {
            "name": "asset_search",
            "arguments": {"media_type": ["image"], "q": name, "view": "summary"},
        },
    )
    assert not search.is_error
    mcp_page = search.structured_content
    assert mcp_page["total"] == http_page["total"]
    mcp_summary = mcp_page["items"][0]

    by_id = await mcp.call_tool("call_tool", {"name": "asset_get", "arguments": {"asset_id": asset_id}})
    by_name = await mcp.call_tool("call_tool", {"name": "asset_get", "arguments": {"name": name}})
    mcp_files = await mcp.call_tool(
        "call_tool",
        {
            "name": "asset_files",
            "arguments": {"asset_id": asset_id, "expected_version": http_detail["row_version"]},
        },
    )
    assert not by_id.is_error and not by_name.is_error and not mcp_files.is_error

    shared_fields = ("id", "name", "media_type", "row_version", "file_count")
    assert {key: http_summary[key] for key in shared_fields} == {key: mcp_summary[key] for key in shared_fields}
    for mcp_detail in (by_id.structured_content, by_name.structured_content):
        assert {key: http_detail[key] for key in shared_fields} == {key: mcp_detail[key] for key in shared_fields}
    assert http_detail["id"] == imported["asset_id"]
    assert http_detail["captured_at"] == "2026-12-01T15:45:00.123456Z"
    assert http_detail["name"] == name
    assert http_detail["row_version"] == imported["row_version"]
    assert http_files["total"] == imported["file_count"] == mcp_files.structured_content["total"]
    assert http_files["row_version"] == mcp_files.structured_content["row_version"]
    return http_detail, http_files, by_id


async def _resolve_and_export(http, headers, mcp, tmp_path, http_detail, http_files, by_id, source):
    """Check explicit file disclosure, export and missing-file handling."""
    asset_id = http_detail["id"]
    resolved = await mcp.call_tool("call_tool", {"name": "asset_resolve_files", "arguments": {"asset_id": asset_id}})
    location = resolved.structured_content
    assert location["row_version"] == http_detail["row_version"]
    assert len(location["files"]) == 1
    assert (Path(location["directory"]) / location["files"][0]["filename"]).is_file()
    assert "directory" not in http_files and "directory" not in by_id.structured_content
    selected_file = location["files"][0]
    args = {"asset_id": asset_id, "file_id": selected_file["file_id"]}
    selected = await mcp.call_tool("call_tool", {"name": "asset_resolve_files", "arguments": args})
    assert selected.structured_content == location
    assert Path(location["directory"]).is_relative_to(tmp_path)
    await _verify_agent_export(http, headers, mcp, tmp_path, http_detail, source)
    (Path(location["directory"]) / selected_file["filename"]).unlink()
    missing = await mcp.call_tool("call_tool", {"name": "asset_resolve_files", "arguments": args}, raise_on_error=False)
    assert missing.is_error and location["directory"] not in str(missing.content)


def test_http_imported_asset_is_queryable_and_readable_through_mcp(tmp_path):
    async def exercise():
        """Import an image over HTTP and read it back as an agent."""
        source = tmp_path / "cross-protocol.fit"
        fits.writeto(source, np.full((3, 5), 17, dtype=np.int16))
        name = "Cross Protocol M31"

        async with application(tmp_path / "data") as app:
            headers = {
                **LOCAL,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME: app.runtime.runtime_id,
                INSTANCE: app.storage.library_instance_identifier or "unavailable",
            }
            async with (
                client_for(*build_routes(app), runtime=app.runtime) as http,
                Client(create_server(build_catalog(app))) as mcp,
            ):
                imported = await _import_image(http, headers, source, name, mcp)

                detail, files, by_id = await _compare_views(http, headers, mcp, imported, name)
                await _resolve_and_export(http, headers, mcp, tmp_path, detail, files, by_id, source)

    asyncio.run(exercise())
