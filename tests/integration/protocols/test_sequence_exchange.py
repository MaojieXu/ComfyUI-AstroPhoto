"""Follow small real FITS images from HTTP imports through MCP sequence creation."""

import asyncio
import time
from pathlib import Path

import numpy as np
from astropy.io import fits
from fastmcp import Client
from tests.support.application import INSTANCE, LOCAL, RUNTIME, application
from tests.support.equipment import CAMERA
from tests.support.http import client_for, request

from astrophoto.api.registry import build_routes
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server


async def _import_pair(http, headers, red_source, blue_source, camera):
    """Import two explicitly named camera frames in source order."""
    red_plan = await request(
        http,
        headers,
        "POST",
        "/asset-imports/preview",
        json={
            "media_type": "image",
            "source": {
                "kind": "host_paths",
                "paths": [str(red_source), str(blue_source)],
            },
            "names": [
                {"source_index": 0, "name": "Source Red"},
                {"source_index": 1, "name": "Source Blue"},
            ],
            "order": "explicit",
            "frame_type": "light",
            "role": "capture",
            "camera_id": camera["id"],
        },
    )
    assert red_plan["state"] == "ready"
    assert red_plan["planned_asset_count"] == 2
    http_accepted = await request(
        http,
        headers,
        "POST",
        "/asset-imports",
        status=202,
        json={"preview_id": red_plan["preview_id"], "idempotency_key": "cross-camera-images"},
    )
    http_operation_id = http_accepted["operation_id"]
    deadline = time.monotonic() + 10
    while True:
        http_receipt = await request(http, headers, "GET", f"/asset-imports/{http_operation_id}")
        if http_receipt["status"] in {"completed", "failed", "cancelled"}:
            break
        assert time.monotonic() < deadline, "HTTP image import did not finish before timeout"
        await asyncio.sleep(0.02)

    assert http_receipt["status"] == "completed"
    assert http_receipt["created_count"] == 2
    assert http_receipt["failed_count"] == 0
    imported_by_source = {item["source_index"]: item for item in http_receipt["created"]}
    red_import = imported_by_source[0]
    blue_import = imported_by_source[1]
    assert red_import["media_type"] == blue_import["media_type"] == "image"
    assert red_import["file_count"] == blue_import["file_count"] == 1
    return red_import, blue_import


async def _camera_members(http, headers, mcp, camera, red_import, blue_import):
    """Verify member files and camera filters before creating a sequence."""
    image_ids = [red_import["asset_id"], blue_import["asset_id"]]
    image_versions = [red_import["row_version"], blue_import["row_version"]]
    image_names = ["Source Red", "Source Blue"]
    image_file_ids = []
    for image_id, image_version, image_name in zip(image_ids, image_versions, image_names, strict=True):
        detail = await request(http, headers, "GET", f"/assets/{image_id}")
        assert detail["name"] == image_name
        assert detail["media_type"] == "image"
        assert detail["camera_id"] == camera["id"]
        assert detail["row_version"] == image_version
        files = await request(
            http,
            headers,
            "GET",
            f"/assets/{image_id}/files",
            params={"expected_version": str(image_version)},
        )
        assert files["total"] == 1
        image_file_ids.append(files["items"][0]["file_id"])

    http_camera_filter = await request(
        http,
        headers,
        "GET",
        "/assets",
        params={"media_type": "image", "camera_id": str(camera["id"])},
    )
    assert {item["id"] for item in http_camera_filter["items"]} == set(image_ids)

    for tool in ("asset_search", "asset_statistics"):
        result = await mcp.call_tool("call_tool", {"name": tool, "arguments": {"camera": camera["name"]}})
        payload = result.structured_content
        assert (payload["total"] if tool == "asset_search" else payload["totals"]["asset_count"]) == 2
    invalid = await mcp.call_tool(
        "call_tool",
        {"name": "asset_search", "arguments": {"camera": camera["name"], "camera_id": camera["id"]}},
        raise_on_error=False,
    )
    assert invalid.is_error
    return image_ids, image_versions, image_names, image_file_ids


async def _make_sequence(mcp, image_ids, image_versions, sequence_name):
    """Wait for the MCP sequence commit and verify the resulting receipt."""
    image_preview_result = await mcp.call_tool(
        "call_tool",
        {
            "name": "asset_import_preview",
            "arguments": {
                "media_type": "sequence",
                "images": [
                    {"asset_id": image_ids[0], "expected_version": image_versions[0]},
                    {"asset_id": image_ids[1], "expected_version": image_versions[1]},
                ],
                "order": "explicit",
                "name": sequence_name,
                "frame_type": "light",
                "role": "capture",
            },
        },
    )
    assert not image_preview_result.is_error
    image_plan = image_preview_result.structured_content
    assert image_plan["state"] == "ready"
    assert image_plan["planned_asset_count"] == 1
    sequence_commit_result = await mcp.call_tool(
        "call_tool",
        {
            "name": "asset_import_commit",
            "arguments": {"preview_id": image_plan["preview_id"]},
        },
    )
    assert not sequence_commit_result.is_error
    sequence_operation_id = sequence_commit_result.structured_content["operation_id"]
    deadline = time.monotonic() + 10
    while True:
        sequence_receipt_result = await mcp.call_tool(
            "call_tool",
            {
                "name": "asset_operation_get",
                "arguments": {"operation_id": sequence_operation_id},
            },
        )
        assert not sequence_receipt_result.is_error
        sequence_receipt = sequence_receipt_result.structured_content
        if sequence_receipt["status"] in {"completed", "failed", "cancelled"}:
            break
        assert time.monotonic() < deadline, "MCP sequence import did not finish before timeout"
        await asyncio.sleep(0.02)

    assert sequence_receipt["status"] == "completed"
    assert sequence_receipt["created_count"] == 1
    sequence_import = sequence_receipt["created"][0]
    sequence_import["asset_id"]
    assert sequence_import["media_type"] == "sequence"
    assert sequence_import["file_count"] == 2
    return sequence_import


async def _verify_sequence(http, headers, mcp, camera, image_ids, sequence_import, sequence_name):
    """Read back the sequence and verify both pages and camera references."""
    sequence_id = sequence_import["asset_id"]
    mcp_camera_filter_result = await mcp.call_tool(
        "call_tool",
        {
            "name": "asset_search",
            "arguments": {"media_type": ["image"], "camera_id": camera["id"], "view": "summary"},
        },
    )
    assert not mcp_camera_filter_result.is_error
    mcp_camera_filter = mcp_camera_filter_result.structured_content
    assert {item["id"] for item in mcp_camera_filter["items"]} == set(image_ids)

    http_sequence = await request(http, headers, "GET", f"/assets/{sequence_id}")
    mcp_sequence_result = await mcp.call_tool("call_tool", {"name": "asset_get", "arguments": {"asset_id": sequence_id}})
    assert not mcp_sequence_result.is_error
    mcp_sequence = mcp_sequence_result.structured_content
    shared_fields = ("id", "name", "media_type", "row_version", "file_count")
    assert {key: http_sequence[key] for key in shared_fields} == {key: mcp_sequence[key] for key in shared_fields}
    assert http_sequence["name"] == sequence_name
    assert http_sequence["row_version"] == sequence_import["row_version"]
    assert http_sequence["file_count"] == sequence_import["file_count"] == 2
    return http_sequence


async def _verify_pages(http, headers, mcp, http_sequence):
    """Compare page offsets, positions and names."""
    sequence_id = http_sequence["id"]
    first_frame = await request(
        http,
        headers,
        "GET",
        f"/assets/{sequence_id}/files",
        params={"expected_version": str(http_sequence["row_version"]), "start_position": "0", "limit": "1"},
    )
    assert [item["position"] for item in first_frame["items"]] == [0]
    http_second_page = await request(
        http,
        headers,
        "GET",
        f"/assets/{sequence_id}/files",
        params={
            "expected_version": str(http_sequence["row_version"]),
            "start_position": "1",
            "limit": "1",
        },
    )
    mcp_second_page_result = await mcp.call_tool(
        "call_tool",
        {
            "name": "asset_files",
            "arguments": {
                "asset_id": sequence_id,
                "expected_version": http_sequence["row_version"],
                "start_position": 1,
                "limit": 1,
            },
        },
    )
    assert not mcp_second_page_result.is_error
    mcp_second_page = mcp_second_page_result.structured_content
    assert http_second_page["total"] == mcp_second_page["total"] == 2
    assert [item["position"] for item in http_second_page["items"]] == [1]
    assert http_second_page["items"] == mcp_second_page["items"]
    assert http_second_page["items"][0]["name"] == "blue.fit"


async def _verify_references(http, headers, mcp, image_ids, sequence_id, sequence_name):
    """Verify reverse references from both source images."""
    for image_id in image_ids:
        http_references = await request(
            http,
            headers,
            "GET",
            f"/assets/{image_id}/references",
            params={"relation": "derived_result"},
        )
        mcp_references_result = await mcp.call_tool(
            "call_tool",
            {
                "name": "asset_references",
                "arguments": {"asset_id": image_id, "relation": "derived_result"},
            },
        )
        assert not mcp_references_result.is_error
        mcp_references = mcp_references_result.structured_content
        assert http_references["total"] == mcp_references["total"] == 1
        assert (
            http_references["items"]
            == mcp_references["items"]
            == [{"relation": "derived_result", "id": sequence_id, "name": sequence_name}]
        )
        assert http_references["asset_id"] == mcp_references["asset_id"] == image_id


async def _verify_provenance(http, headers, mcp, sequence_id, members):
    """Compare the ordered source identities and versions."""
    image_ids, image_versions, image_names, image_file_ids = members
    http_provenance = await request(http, headers, "GET", f"/assets/{sequence_id}/provenance")
    mcp_provenance_result = await mcp.call_tool(
        "call_tool",
        {"name": "asset_provenance", "arguments": {"asset_id": sequence_id}},
    )
    assert not mcp_provenance_result.is_error
    mcp_provenance = mcp_provenance_result.structured_content
    assert http_provenance["total"] == mcp_provenance["total"] == 2
    assert http_provenance["asset_id"] == mcp_provenance["asset_id"] == sequence_id
    provenance_fields = (
        "position",
        "source_asset_id",
        "name",
        "media_type",
        "row_version",
        "source_deleted",
        "source_file_id",
    )
    expected_provenance = [
        {
            "position": position,
            "source_asset_id": image_id,
            "name": image_name,
            "media_type": "image",
            "row_version": image_version,
            "source_deleted": False,
            "source_file_id": file_id,
        }
        for position, (image_id, image_name, image_version, file_id) in enumerate(
            zip(image_ids, image_names, image_versions, image_file_ids, strict=True)
        )
    ]
    for page in (http_provenance, mcp_provenance):
        assert [{key: item[key] for key in provenance_fields} for item in page["items"]] == expected_provenance


async def _verify_missing_member(mcp, sequence_id, image_file_ids, tmp_path):
    """Reject an incomplete group but keep the surviving member readable."""

    async def locate(**kwargs):
        """Locate the file backing the selected sequence member."""
        return await mcp.call_tool("call_tool", {"name": "asset_resolve_files", "arguments": kwargs}, raise_on_error=False)

    group = (await locate(asset_id=sequence_id)).structured_content
    first, second = group["files"]
    folder = Path(group["directory"])
    assert folder.is_relative_to(tmp_path)
    (folder / second["filename"]).unlink()
    failed = await locate(asset_id=sequence_id)
    assert failed.is_error
    error = failed.content[0].text
    assert "ASSET_FILE_UNAVAILABLE" in error and "missing" in error and "file_id" in error
    assert folder.name not in error
    one = await locate(asset_id=sequence_id, file_id=first["file_id"])
    assert one.structured_content["files"] == [first]
    assert (await locate(asset_id=sequence_id, file_id=image_file_ids[0])).is_error


def test_http_camera_images_and_mcp_sequence_share_cross_protocol_contract(tmp_path):
    async def exercise():
        """Import camera files over HTTP and observe their sequence through MCP."""
        red_source = tmp_path / "red.fit"
        blue_source = tmp_path / "blue.fit"
        fits.writeto(red_source, np.full((3, 5), 29, dtype=np.int16))
        fits.writeto(blue_source, np.full((3, 5), 31, dtype=np.int16))
        sequence_name = "Combined Sequence"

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
                camera = await request(http, headers, "POST", "/equipment", 201, json=CAMERA)
                pair = await _import_pair(http, headers, red_source, blue_source, camera)
                members = await _camera_members(http, headers, mcp, camera, *pair)
                image_ids, versions, _, file_ids = members

                sequence = await _make_sequence(mcp, image_ids, versions, sequence_name)

                detail = await _verify_sequence(http, headers, mcp, camera, image_ids, sequence, sequence_name)
                await _verify_pages(http, headers, mcp, detail)
                await _verify_references(http, headers, mcp, image_ids, detail["id"], sequence_name)
                await _verify_provenance(http, headers, mcp, detail["id"], members)
                await _verify_missing_member(mcp, detail["id"], file_ids, tmp_path)

    asyncio.run(exercise())
