"""Follow small real FITS images from HTTP imports through MCP retrieval."""

import asyncio
import time
from pathlib import Path

import numpy
from astropy.io import fits
from fastmcp import Client
from tests.support.http import (
    build_application_headers,
    create_route_test_client,
    open_isolated_application,
    send_http_test_request,
)

from astrophoto.api.registry import build_http_routes


async def _verify_agent_asset_export(
    http_test_client,
    protocol_request_headers,
    mcp_protocol_client,
    temporary_root_path,
    asset_detail_payload,
    source_file_path,
):
    """Check an exported asset through the agent protocol.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        mcp_protocol_client: In-process client for the official MCP server.
        temporary_root_path: Test-owned directory receiving export output.
        asset_detail_payload: Imported asset detail whose files are exported.
        source_file_path: Original source file used for byte comparison.
    """
    export_directory_path = temporary_root_path / "exports"
    export_directory_path.mkdir()
    directory_request_payload = {"directory": str(export_directory_path)}
    workbench_export_destination = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "POST",
        "/asset-export-destinations",
        json=directory_request_payload,
    )
    export_request_arguments = {
        "asset_id": asset_detail_payload["id"],
        "expected_version": asset_detail_payload["row_version"],
        "idempotency_key": "agent-export",
        "destination": workbench_export_destination["destination"],
    }
    denied_export_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": "asset_export", "arguments": export_request_arguments},
        raise_on_error=False,
    )
    assert denied_export_result.is_error
    authorized_export_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": "asset_export_destination", "arguments": directory_request_payload},
    )
    export_request_arguments["destination"] = authorized_export_result.structured_content["destination"]
    assert type(export_request_arguments["destination"]) is int and isinstance(workbench_export_destination["destination"], str)
    accepted_export_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": "asset_export", "arguments": export_request_arguments},
    )
    export_operation_identifier = accepted_export_result.structured_content["operation_id"]
    operation_lookup_payload = {"kind": "export", "idempotency_key": export_request_arguments["idempotency_key"]}
    operation_lookup_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": "asset_operation_lookup", "arguments": operation_lookup_payload},
    )
    assert operation_lookup_result.structured_content["operation_id"] == export_operation_identifier
    completion_deadline_time = time.monotonic() + 10
    while True:
        export_receipt_result = await mcp_protocol_client.call_tool(
            "call_tool",
            {"name": "asset_operation_get", "arguments": {"operation_id": export_operation_identifier}},
        )
        export_receipt_payload = export_receipt_result.structured_content
        if export_receipt_payload["status"] not in ("queued", "running"):
            break
        assert time.monotonic() < completion_deadline_time, "MCP export timed out"
        await asyncio.sleep(0.02)
    assert export_receipt_payload["status"] == "completed"
    assert export_receipt_payload["copied_count"] == 1
    assert str(export_directory_path) not in str(export_receipt_payload)
    export_output_entries = list((export_directory_path / export_receipt_payload["output_name"]).iterdir())
    assert len(export_output_entries) == 1
    assert export_output_entries[0].read_bytes() == source_file_path.read_bytes()


async def _import_http_image_asset(
    http_test_client,
    protocol_request_headers,
    source_file_path,
    asset_display_name,
    mcp_protocol_client,
):
    """Import one image over HTTP and verify its operation through both protocols.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        source_file_path: Real FITS source file to import.
        asset_display_name: Public display name assigned to the imported asset.
        mcp_protocol_client: In-process client for the official MCP server.

    Returns:
        The imported asset entry returned by the completed HTTP receipt.
    """
    import_plan_payload = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "POST",
        "/asset-imports/preview",
        json={
            "media_type": "image",
            "source": {"kind": "host_paths", "paths": [str(source_file_path)]},
            "name": asset_display_name,
            "capture_fields": {"captured_at": "2026-12-01T23:45:00.123456+08:00"},
            "frame_type": "light",
            "role": "capture",
        },
    )
    assert import_plan_payload["state"] == "ready"
    assert import_plan_payload["planned_asset_count"] == 1

    accepted_import_payload = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "POST",
        "/asset-imports",
        expected_http_status_code=202,
        json={"preview_id": import_plan_payload["preview_id"], "idempotency_key": "cross-protocol-import"},
    )
    import_operation_identifier = accepted_import_payload["operation_id"]
    operation_lookup_path = "/storage/operations/lookup"
    operation_lookup_payload = {"kind": "import", "idempotency_key": "cross-protocol-import"}
    operation_lookup_result = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "POST",
        operation_lookup_path,
        json=operation_lookup_payload,
    )
    assert operation_lookup_result["operation_id"] == import_operation_identifier
    await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "POST",
        operation_lookup_path,
        expected_http_status_code=404,
        json={**operation_lookup_payload, "original_operation_id": import_operation_identifier},
    )
    await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "POST",
        operation_lookup_path,
        expected_http_status_code=404,
        json={**operation_lookup_payload, "idempotency_key": "missing"},
    )
    completion_deadline_time = time.monotonic() + 10
    while True:
        import_receipt_payload = await send_http_test_request(
            http_test_client,
            protocol_request_headers,
            "GET",
            f"/asset-imports/{import_operation_identifier}",
        )
        if import_receipt_payload["status"] in {"completed", "failed", "cancelled", "partial"}:
            break
        assert time.monotonic() < completion_deadline_time, "HTTP import did not finish before timeout"
        await asyncio.sleep(0.02)

    assert import_receipt_payload["status"] == "completed"
    assert import_receipt_payload["created_count"] == 1
    mcp_receipt_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": "asset_operation_get", "arguments": {"operation_id": import_operation_identifier}},
    )
    assert mcp_receipt_result.structured_content["created"] == import_receipt_payload["created"]
    imported_asset_payload = import_receipt_payload["created"][0]
    assert imported_asset_payload["media_type"] == "image"
    assert imported_asset_payload["file_count"] == 1
    return imported_asset_payload


async def _compare_asset_protocol_views(
    http_test_client,
    protocol_request_headers,
    mcp_protocol_client,
    imported_asset_payload,
    asset_display_name,
):
    """Compare asset summary, detail and file projections across protocols.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        mcp_protocol_client: In-process client for the official MCP server.
        imported_asset_payload: Imported asset entry returned by the receipt.
        asset_display_name: Exact display name used in name-based queries.

    Returns:
        HTTP detail, HTTP file page and MCP detail result for later checks.
    """
    imported_asset_identifier = imported_asset_payload["asset_id"]
    http_asset_page = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "GET",
        "/assets",
        params={"media_type": "image", "q": asset_display_name},
    )
    assert http_asset_page["total"] == 1
    http_summary_item = http_asset_page["items"][0]
    http_asset_detail = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "GET",
        f"/assets/{imported_asset_identifier}",
    )
    http_file_page = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "GET",
        f"/assets/{imported_asset_identifier}/files",
        params={"expected_version": str(http_asset_detail["row_version"])},
    )

    mcp_search_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {
            "name": "asset_search",
            "arguments": {"media_type": ["image"], "q": asset_display_name, "view": "summary"},
        },
    )
    assert not mcp_search_result.is_error
    mcp_asset_page = mcp_search_result.structured_content
    assert mcp_asset_page["total"] == http_asset_page["total"]
    mcp_summary_item = mcp_asset_page["items"][0]

    mcp_by_id_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": "asset_get", "arguments": {"asset_id": imported_asset_identifier}},
    )
    mcp_by_name_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": "asset_get", "arguments": {"name": asset_display_name}},
    )
    mcp_file_page_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {
            "name": "asset_files",
            "arguments": {
                "asset_id": imported_asset_identifier,
                "expected_version": http_asset_detail["row_version"],
            },
        },
    )
    assert not mcp_by_id_result.is_error and not mcp_by_name_result.is_error and not mcp_file_page_result.is_error

    shared_asset_fields = ("id", "name", "media_type", "row_version", "file_count")
    assert {public_field_name: http_summary_item[public_field_name] for public_field_name in shared_asset_fields} == {
        public_field_name: mcp_summary_item[public_field_name] for public_field_name in shared_asset_fields
    }
    for mcp_detail_payload in (mcp_by_id_result.structured_content, mcp_by_name_result.structured_content):
        assert {public_field_name: http_asset_detail[public_field_name] for public_field_name in shared_asset_fields} == {
            public_field_name: mcp_detail_payload[public_field_name] for public_field_name in shared_asset_fields
        }
    assert http_asset_detail["id"] == imported_asset_identifier
    assert http_asset_detail["captured_at"] == "2026-12-01T15:45:00.123456Z"
    assert http_asset_detail["name"] == asset_display_name
    assert http_asset_detail["row_version"] == imported_asset_payload["row_version"]
    mcp_file_page_payload = mcp_file_page_result.structured_content
    assert http_file_page["total"] == imported_asset_payload["file_count"] == mcp_file_page_payload["total"]
    assert http_file_page["row_version"] == mcp_file_page_payload["row_version"]
    return http_asset_detail, http_file_page, mcp_by_id_result


async def _resolve_asset_files_then_export(
    http_test_client,
    protocol_request_headers,
    mcp_protocol_client,
    temporary_root_path,
    http_asset_detail,
    http_file_page,
    mcp_by_id_result,
    source_file_path,
):
    """Check file disclosure, export and missing-file handling through MCP.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        mcp_protocol_client: In-process client for the official MCP server.
        temporary_root_path: Test-owned directory receiving export output.
        http_asset_detail: HTTP asset detail projection.
        http_file_page: HTTP managed-file page projection.
        mcp_by_id_result: MCP asset detail result used for privacy comparison.
        source_file_path: Original source file compared with exported bytes.
    """
    imported_asset_identifier = http_asset_detail["id"]
    resolved_files_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": "asset_resolve_files", "arguments": {"asset_id": imported_asset_identifier}},
    )
    resolved_files_payload = resolved_files_result.structured_content
    assert resolved_files_payload["row_version"] == http_asset_detail["row_version"]
    resolved_file_entries = resolved_files_payload["files"]
    assert len(resolved_file_entries) == 1
    resolved_directory_path = Path(resolved_files_payload["directory"])
    assert (resolved_directory_path / resolved_file_entries[0]["filename"]).is_file()
    assert "directory" not in http_file_page and "directory" not in mcp_by_id_result.structured_content
    selected_file_entry = resolved_file_entries[0]
    selected_request_arguments = {
        "asset_id": imported_asset_identifier,
        "file_id": selected_file_entry["file_id"],
    }
    selected_file_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": "asset_resolve_files", "arguments": selected_request_arguments},
    )
    assert selected_file_result.structured_content == resolved_files_payload
    assert resolved_directory_path.is_relative_to(temporary_root_path)
    await _verify_agent_asset_export(
        http_test_client,
        protocol_request_headers,
        mcp_protocol_client,
        temporary_root_path,
        http_asset_detail,
        source_file_path,
    )
    (resolved_directory_path / selected_file_entry["filename"]).unlink()
    missing_file_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": "asset_resolve_files", "arguments": selected_request_arguments},
        raise_on_error=False,
    )
    assert missing_file_result.is_error
    assert missing_file_result.structured_content["error"]["code"] == "ASSET_FILE_UNAVAILABLE"
    assert str(resolved_directory_path) not in str(missing_file_result.content)


def test_http_imported_asset_is_queryable_and_readable_through_mcp(tmp_path):
    """Import one HTTP asset and verify its MCP-visible public behavior."""

    async def verify_cross_protocol_exchange():
        """Import an image over HTTP and read it back as an agent."""
        source_file_path = tmp_path / "cross-protocol.fit"
        fits.writeto(source_file_path, numpy.full((3, 5), 17, dtype=numpy.int16))
        asset_display_name = "Cross Protocol M31"

        async with open_isolated_application(
            tmp_path / "data",
            should_enable_mcp_listener=True,
        ) as running_application_instance:
            protocol_request_headers = {
                **build_application_headers(running_application_instance),
                "Sec-Fetch-Site": "same-origin",
            }
            mcp_listener_instance = running_application_instance.mcp_listener_controller
            assert mcp_listener_instance is not None
            mcp_listener_url = (
                mcp_listener_instance.read_listener_details().listener_service_url
            )
            assert mcp_listener_url is not None
            async with (
                create_route_test_client(
                    *build_http_routes(running_application_instance),
                    application_runtime_context=running_application_instance.application_runtime_context,
                ) as http_test_client,
                Client(mcp_listener_url) as mcp_protocol_client,
            ):
                imported_asset_payload = await _import_http_image_asset(
                    http_test_client,
                    protocol_request_headers,
                    source_file_path,
                    asset_display_name,
                    mcp_protocol_client,
                )
                http_asset_detail, http_file_page, mcp_by_id_result = await _compare_asset_protocol_views(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    imported_asset_payload,
                    asset_display_name,
                )
                await _resolve_asset_files_then_export(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    tmp_path,
                    http_asset_detail,
                    http_file_page,
                    mcp_by_id_result,
                    source_file_path,
                )

    asyncio.run(verify_cross_protocol_exchange())
