import asyncio
import time
from pathlib import Path

from fastmcp import Client
from tests.support.equipment import CAMERA, INSTANCE, LOCAL, RUNTIME, application, request
from tests.support.http import client_for

from astrophoto.api.registry import build_routes
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server


async def _verify_agent_export(http, headers, mcp, tmp_path, asset, source):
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
    for _ in range(100):
        result = await mcp.call_tool("call_tool", {"name": "asset_operation_get", "arguments": {"operation_id": operation_id}})
        receipt = result.structured_content
        if receipt["status"] not in ("queued", "running"):
            break
        await asyncio.sleep(0.02)
    assert receipt["status"] == "completed"
    assert receipt["copied_count"] == 1
    assert str(destination) not in str(receipt)
    (output,) = (destination / receipt["output_name"]).iterdir()
    assert output.read_bytes() == source.read_bytes()


def test_http_imported_asset_is_queryable_and_readable_through_mcp(tmp_path, fits_probe):
    async def exercise():
        source = tmp_path / "cross-protocol.fit"
        source.write_bytes(b"FITS-CONTENT")
        name = "Cross Protocol M31"

        async with application(tmp_path / "data") as app:
            headers = {
                **LOCAL,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME: app.runtime.runtime_id,
                INSTANCE: app.storage.instance_id or "unavailable",
            }
            async with (
                client_for(*build_routes(app), runtime=app.runtime) as http,
                Client(create_server(build_catalog(app))) as mcp,
            ):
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
                    json={"preview_id": plan["preview_id"], "idempotency_key": "phase2-protocol-import"},
                )
                operation_id = accepted["operation_id"]
                lookup_path = "/storage/operations/lookup"
                key = {"kind": "import", "idempotency_key": "phase2-protocol-import"}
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
                asset_id = imported["asset_id"]
                assert imported["media_type"] == "image"
                assert imported["file_count"] == 1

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

    asyncio.run(exercise())


def test_http_camera_images_and_mcp_sequence_share_cross_protocol_contract(tmp_path, fits_probe):
    async def exercise():
        red_source = tmp_path / "red.fit"
        blue_source = tmp_path / "blue.fit"
        red_source.write_bytes(b"FITS-RED-DATA")
        blue_source.write_bytes(b"FITS-BLUE-DATA")
        sequence_name = "Combined Sequence"

        async with application(tmp_path / "data") as app:
            headers = {
                **LOCAL,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME: app.runtime.runtime_id,
                INSTANCE: app.storage.instance_id or "unavailable",
            }
            async with (
                client_for(*build_routes(app), runtime=app.runtime) as http,
                Client(create_server(build_catalog(app))) as mcp,
            ):
                camera = await request(http, headers, "POST", "/equipment", 201, json=CAMERA)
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
                    json={"preview_id": red_plan["preview_id"], "idempotency_key": "phase2-camera-images"},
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
                sequence_id = sequence_import["asset_id"]
                assert sequence_import["media_type"] == "sequence"
                assert sequence_import["file_count"] == 2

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

                async def locate(**kwargs):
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

    asyncio.run(exercise())
