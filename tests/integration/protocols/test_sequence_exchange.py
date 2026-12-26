"""Follow small real FITS images from HTTP imports through MCP sequence creation."""

import asyncio
import time
from pathlib import Path

import numpy
from astropy.io import fits
from fastmcp import Client
from tests.support.equipment import CAMERA_PROFILE_PAYLOAD
from tests.support.http import (
    build_application_headers,
    create_route_test_client,
    open_isolated_application,
    send_http_test_request,
)

from astrophoto.api.registry import build_http_routes

TERMINAL_IMPORT_STATUS_NAMES = frozenset({"completed", "failed", "cancelled", "partial"})


async def _invoke_mcp_protocol_operation(
    mcp_protocol_client,
    mcp_operation_name,
    mcp_operation_arguments,
):
    """Invoke one business operation through the public MCP call_tool entry.

    Args:
        mcp_protocol_client: In-process client connected to the official MCP server.
        mcp_operation_name: Public operation name passed inside call_tool arguments.
        mcp_operation_arguments: Business arguments forwarded to the selected operation.

    Returns:
        Structured public payload returned by the successful operation.
    """
    mcp_tool_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": mcp_operation_name, "arguments": mcp_operation_arguments},
        raise_on_error=False,
    )
    if mcp_tool_result.is_error:
        result_content_items = [getattr(result_content_item, "text", "") for result_content_item in mcp_tool_result.content]
        raise AssertionError((mcp_operation_name, mcp_tool_result.structured_content, result_content_items))
    structured_result_payload = mcp_tool_result.structured_content
    assert isinstance(structured_result_payload, dict)
    return structured_result_payload


async def _verify_mcp_protocol_error(
    mcp_protocol_client,
    mcp_operation_name,
    mcp_operation_arguments,
):
    """Invoke one business operation and return its declared public failure.

    Args:
        mcp_protocol_client: In-process client connected to the official MCP server.
        mcp_operation_name: Public operation name passed inside call_tool arguments.
        mcp_operation_arguments: Business arguments forwarded to the selected operation.

    Returns:
        Public error mapping returned by the failed operation.
    """
    mcp_tool_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": mcp_operation_name, "arguments": mcp_operation_arguments},
        raise_on_error=False,
    )
    assert mcp_tool_result.is_error
    response_payload_projection = mcp_tool_result.structured_content
    assert isinstance(response_payload_projection, dict)
    public_error_payload = response_payload_projection["error"]
    assert isinstance(public_error_payload, dict)
    return public_error_payload


async def _wait_for_http_import_receipt(
    http_test_client,
    protocol_request_headers,
    import_operation_identifier,
    terminal_status_names,
    completion_timeout_seconds=10.0,
):
    """Read an HTTP import receipt until its operation reaches a terminal state.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        import_operation_identifier: Durable operation identifier to poll.
        terminal_status_names: Operation statuses that end the polling loop.
        completion_timeout_seconds: Maximum seconds to wait for completion.

    Returns:
        The terminal HTTP import receipt projection.
    """
    import_deadline_seconds = time.monotonic() + completion_timeout_seconds
    while True:
        import_receipt_payload = await send_http_test_request(
            http_test_client,
            protocol_request_headers,
            "GET",
            f"/asset-imports/{import_operation_identifier}",
        )
        if import_receipt_payload["status"] in terminal_status_names:
            return import_receipt_payload
        assert time.monotonic() < import_deadline_seconds, "HTTP import did not finish before timeout"
        await asyncio.sleep(0.02)


async def _wait_for_mcp_import_receipt(
    mcp_protocol_client,
    import_operation_identifier,
    terminal_status_names,
    completion_timeout_seconds=10.0,
):
    """Read an MCP import receipt until its operation reaches a terminal state.

    Args:
        mcp_protocol_client: In-process client connected to the official MCP server.
        import_operation_identifier: Durable operation identifier to poll.
        terminal_status_names: Operation statuses that end the polling loop.
        completion_timeout_seconds: Maximum seconds to wait for completion.

    Returns:
        The terminal MCP import receipt projection.
    """
    import_deadline_seconds = time.monotonic() + completion_timeout_seconds
    while True:
        import_receipt_payload = await _invoke_mcp_protocol_operation(
            mcp_protocol_client,
            "asset_operation_get",
            {"operation_id": import_operation_identifier},
        )
        if import_receipt_payload["status"] in terminal_status_names:
            return import_receipt_payload
        assert time.monotonic() < import_deadline_seconds, "MCP import did not finish before timeout"
        await asyncio.sleep(0.02)


async def _import_http_camera_pair(
    http_test_client,
    protocol_request_headers,
    first_source_path,
    second_source_path,
    camera_profile_payload,
    *,
    first_display_name="Source Red",
    second_display_name="Source Blue",
    import_idempotency_key="cross-camera-images",
):
    """Import two explicitly named camera frames in source order over HTTP.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        first_source_path: First real FITS source file in import order.
        second_source_path: Second real FITS source file in import order.
        camera_profile_payload: Existing camera profile assigned to both images.
        first_display_name: Asset display name for the first source.
        second_display_name: Asset display name for the second source.
        import_idempotency_key: Idempotency key for the import submission.

    Returns:
        Imported asset entries in source order.
    """
    import_preview_payload = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "POST",
        "/asset-imports/preview",
        json={
            "media_type": "image",
            "source": {
                "kind": "host_paths",
                "paths": [str(first_source_path), str(second_source_path)],
            },
            "names": [
                {"source_index": 0, "name": first_display_name},
                {"source_index": 1, "name": second_display_name},
            ],
            "order": "explicit",
            "frame_type": "light",
            "role": "capture",
            "camera_id": camera_profile_payload["id"],
        },
    )
    assert import_preview_payload["state"] == "ready"
    assert import_preview_payload["planned_asset_count"] == 2
    http_acceptance_payload = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "POST",
        "/asset-imports",
        expected_http_status_code=202,
        json={"preview_id": import_preview_payload["preview_id"], "idempotency_key": import_idempotency_key},
    )
    http_import_operation_identifier = http_acceptance_payload["operation_id"]
    http_import_receipt = await _wait_for_http_import_receipt(
        http_test_client,
        protocol_request_headers,
        http_import_operation_identifier,
        TERMINAL_IMPORT_STATUS_NAMES,
    )
    assert http_import_receipt["status"] == "completed"
    assert http_import_receipt["created_count"] == 2
    assert http_import_receipt["failed_count"] == 0
    imports_by_source_index = {
        created_import_entry["source_index"]: created_import_entry for created_import_entry in http_import_receipt["created"]
    }
    first_imported_payload = imports_by_source_index[0]
    second_imported_payload = imports_by_source_index[1]
    assert first_imported_payload["media_type"] == second_imported_payload["media_type"] == "image"
    assert first_imported_payload["file_count"] == second_imported_payload["file_count"] == 1
    return first_imported_payload, second_imported_payload


async def _load_camera_image_members(
    http_test_client,
    protocol_request_headers,
    mcp_protocol_client,
    camera_profile_payload,
    first_imported_payload,
    second_imported_payload,
    *,
    expected_member_names=("Source Red", "Source Blue"),
):
    """Verify imported image files and camera filters before creating a sequence.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        mcp_protocol_client: In-process client connected to the official MCP server.
        camera_profile_payload: Existing camera profile assigned to both images.
        first_imported_payload: Imported entry for the first source.
        second_imported_payload: Imported entry for the second source.
        expected_member_names: Expected asset names in source order.

    Returns:
        Per-image member records in source order.
    """
    imported_asset_entries = (first_imported_payload, second_imported_payload)
    camera_member_records = []
    for imported_asset_entry, member_display_name in zip(imported_asset_entries, expected_member_names, strict=True):
        imported_asset_identifier = imported_asset_entry["asset_id"]
        asset_detail_payload = await send_http_test_request(
            http_test_client,
            protocol_request_headers,
            "GET",
            f"/assets/{imported_asset_identifier}",
        )
        assert asset_detail_payload["name"] == member_display_name
        assert asset_detail_payload["media_type"] == "image"
        assert asset_detail_payload["camera_id"] == camera_profile_payload["id"]
        assert asset_detail_payload["row_version"] == imported_asset_entry["row_version"]
        asset_file_page = await send_http_test_request(
            http_test_client,
            protocol_request_headers,
            "GET",
            f"/assets/{imported_asset_identifier}/files",
            params={"expected_version": str(imported_asset_entry["row_version"])},
        )
        assert asset_file_page["total"] == 1
        source_file_entry = asset_file_page["items"][0]
        camera_member_records.append(
            {
                "asset_id": imported_asset_identifier,
                "row_version": imported_asset_entry["row_version"],
                "name": member_display_name,
                "file_id": source_file_entry["file_id"],
                "source_filename": source_file_entry["name"],
            }
        )

    image_asset_identifier_set = {camera_member_record["asset_id"] for camera_member_record in camera_member_records}
    http_camera_filter_page = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "GET",
        "/assets",
        params={"media_type": "image", "camera_id": str(camera_profile_payload["id"])},
    )
    assert {filtered_asset_entry["id"] for filtered_asset_entry in http_camera_filter_page["items"]} == image_asset_identifier_set

    for mcp_operation_name in ("asset_search", "asset_statistics"):
        mcp_result_payload = await _invoke_mcp_protocol_operation(
            mcp_protocol_client,
            mcp_operation_name,
            {"camera": camera_profile_payload["name"]},
        )
        observed_asset_total = (
            mcp_result_payload["total"] if mcp_operation_name == "asset_search" else mcp_result_payload["totals"]["asset_count"]
        )
        assert observed_asset_total == 2
    invalid_camera_error = await _verify_mcp_protocol_error(
        mcp_protocol_client,
        "asset_search",
        {"camera": camera_profile_payload["name"], "camera_id": camera_profile_payload["id"]},
    )
    assert invalid_camera_error["code"] == "INVALID_REQUEST"
    return camera_member_records


async def _create_mcp_sequence_asset(mcp_protocol_client, ordered_member_records, sequence_asset_name):
    """Create a sequence through MCP using the supplied member order.

    Args:
        mcp_protocol_client: In-process client connected to the official MCP server.
        ordered_member_records: Source image member records in requested order.
        sequence_asset_name: Public display name assigned to the sequence.

    Returns:
        Created asset entry returned by the completed MCP import receipt.
    """
    sequence_member_items = [
        {
            "asset_id": ordered_member_record["asset_id"],
            "expected_version": ordered_member_record["row_version"],
        }
        for ordered_member_record in ordered_member_records
    ]
    sequence_import_plan = await _invoke_mcp_protocol_operation(
        mcp_protocol_client,
        "asset_import_preview",
        {
            "media_type": "sequence",
            "images": sequence_member_items,
            "order": "explicit",
            "name": sequence_asset_name,
            "frame_type": "light",
            "role": "capture",
        },
    )
    assert sequence_import_plan["state"] == "ready"
    assert sequence_import_plan["planned_asset_count"] == 1
    sequence_commit_payload = await _invoke_mcp_protocol_operation(
        mcp_protocol_client,
        "asset_import_commit",
        {"preview_id": sequence_import_plan["preview_id"]},
    )
    sequence_operation_identifier = sequence_commit_payload["operation_id"]
    sequence_receipt_payload = await _wait_for_mcp_import_receipt(
        mcp_protocol_client,
        sequence_operation_identifier,
        TERMINAL_IMPORT_STATUS_NAMES,
    )
    assert sequence_receipt_payload["status"] == "completed"
    assert sequence_receipt_payload["created_count"] == 1
    sequence_created_payload = sequence_receipt_payload["created"][0]
    assert sequence_created_payload["media_type"] == "sequence"
    assert sequence_created_payload["file_count"] == len(ordered_member_records)
    return sequence_created_payload


async def _verify_sequence_protocol_detail(
    http_test_client,
    protocol_request_headers,
    mcp_protocol_client,
    camera_profile_payload,
    camera_member_records,
    sequence_import_payload,
    sequence_asset_name,
):
    """Read back a sequence through HTTP and MCP and verify shared projection.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        mcp_protocol_client: In-process client connected to the official MCP server.
        camera_profile_payload: Camera profile assigned to the source images.
        camera_member_records: Source image member records.
        sequence_import_payload: Created sequence entry returned by MCP.
        sequence_asset_name: Public display name assigned to the sequence.

    Returns:
        Complete HTTP sequence detail projection.
    """
    sequence_asset_identifier = sequence_import_payload["asset_id"]
    mcp_camera_filter_page = await _invoke_mcp_protocol_operation(
        mcp_protocol_client,
        "asset_search",
        {
            "media_type": ["image"],
            "camera_id": camera_profile_payload["id"],
            "view": "summary",
        },
    )
    image_asset_identifier_set = {camera_member_record["asset_id"] for camera_member_record in camera_member_records}
    assert {filtered_asset_item["id"] for filtered_asset_item in mcp_camera_filter_page["items"]} == image_asset_identifier_set

    http_sequence_detail = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "GET",
        f"/assets/{sequence_asset_identifier}",
    )
    mcp_sequence_detail = await _invoke_mcp_protocol_operation(
        mcp_protocol_client,
        "asset_get",
        {"asset_id": sequence_asset_identifier},
    )
    shared_sequence_fields = ("id", "name", "media_type", "row_version", "file_count")
    assert {public_field_name: http_sequence_detail[public_field_name] for public_field_name in shared_sequence_fields} == {
        public_field_name: mcp_sequence_detail[public_field_name] for public_field_name in shared_sequence_fields
    }
    assert http_sequence_detail["name"] == sequence_asset_name
    assert http_sequence_detail["row_version"] == sequence_import_payload["row_version"]
    assert http_sequence_detail["file_count"] == sequence_import_payload["file_count"] == len(camera_member_records)
    return http_sequence_detail


async def _verify_sequence_file_pages(
    http_test_client,
    protocol_request_headers,
    mcp_protocol_client,
    sequence_detail_payload,
    ordered_member_records,
):
    """Compare every single-member HTTP and MCP file page in sequence order.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        mcp_protocol_client: In-process client connected to the official MCP server.
        sequence_detail_payload: Complete HTTP sequence detail projection.
        ordered_member_records: Source image member records in expected sequence order.
    """
    sequence_asset_identifier = sequence_detail_payload["id"]
    sequence_row_version = sequence_detail_payload["row_version"]
    expected_member_count = len(ordered_member_records)
    for expected_position_index, expected_member_record in enumerate(ordered_member_records):
        http_file_page = await send_http_test_request(
            http_test_client,
            protocol_request_headers,
            "GET",
            f"/assets/{sequence_asset_identifier}/files",
            params={
                "expected_version": str(sequence_row_version),
                "start_position": str(expected_position_index),
                "limit": "1",
            },
        )
        mcp_file_page = await _invoke_mcp_protocol_operation(
            mcp_protocol_client,
            "asset_files",
            {
                "asset_id": sequence_asset_identifier,
                "expected_version": sequence_row_version,
                "start_position": expected_position_index,
                "limit": 1,
            },
        )
        assert http_file_page["total"] == mcp_file_page["total"] == expected_member_count
        assert http_file_page["row_version"] == mcp_file_page["row_version"] == sequence_row_version
        assert [file_summary_entry["position"] for file_summary_entry in http_file_page["items"]] == [expected_position_index]
        assert http_file_page["items"] == mcp_file_page["items"]
        received_file_entry = http_file_page["items"][0]
        assert received_file_entry["position"] == expected_position_index
        assert received_file_entry["name"] == expected_member_record["source_filename"]


async def _verify_source_asset_references(
    http_test_client,
    protocol_request_headers,
    mcp_protocol_client,
    ordered_member_records,
    sequence_asset_identifier,
    sequence_asset_name,
):
    """Verify reverse derived-result references from every source image.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        mcp_protocol_client: In-process client connected to the official MCP server.
        ordered_member_records: Source image member records in sequence order.
        sequence_asset_identifier: Created sequence asset identifier.
        sequence_asset_name: Public display name assigned to the sequence.
    """
    expected_reference_items = [{"relation": "derived_result", "id": sequence_asset_identifier, "name": sequence_asset_name}]
    for camera_member_record in ordered_member_records:
        source_asset_identifier = camera_member_record["asset_id"]
        http_reference_page = await send_http_test_request(
            http_test_client,
            protocol_request_headers,
            "GET",
            f"/assets/{source_asset_identifier}/references",
            params={"relation": "derived_result"},
        )
        mcp_reference_page = await _invoke_mcp_protocol_operation(
            mcp_protocol_client,
            "asset_references",
            {"asset_id": source_asset_identifier, "relation": "derived_result"},
        )
        assert http_reference_page["total"] == mcp_reference_page["total"] == 1
        assert http_reference_page["items"] == mcp_reference_page["items"] == expected_reference_items
        assert http_reference_page["asset_id"] == mcp_reference_page["asset_id"] == source_asset_identifier


async def _verify_sequence_source_provenance(
    http_test_client,
    protocol_request_headers,
    mcp_protocol_client,
    sequence_asset_identifier,
    ordered_member_records,
):
    """Compare ordered source identities, versions and files across protocols.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        mcp_protocol_client: In-process client connected to the official MCP server.
        sequence_asset_identifier: Created sequence asset identifier.
        ordered_member_records: Source image member records in expected sequence order.
    """
    http_provenance_page = await send_http_test_request(
        http_test_client,
        protocol_request_headers,
        "GET",
        f"/assets/{sequence_asset_identifier}/provenance",
    )
    mcp_provenance_page = await _invoke_mcp_protocol_operation(
        mcp_protocol_client,
        "asset_provenance",
        {"asset_id": sequence_asset_identifier},
    )
    assert http_provenance_page["total"] == mcp_provenance_page["total"] == len(ordered_member_records)
    assert http_provenance_page["asset_id"] == mcp_provenance_page["asset_id"] == sequence_asset_identifier
    provenance_projection_fields = (
        "position",
        "source_asset_id",
        "name",
        "media_type",
        "row_version",
        "source_deleted",
        "source_file_id",
    )
    expected_provenance_entries = [
        {
            "position": provenance_position_index,
            "source_asset_id": provenance_member_record["asset_id"],
            "name": provenance_member_record["name"],
            "media_type": "image",
            "row_version": provenance_member_record["row_version"],
            "source_deleted": False,
            "source_file_id": provenance_member_record["file_id"],
        }
        for provenance_position_index, provenance_member_record in enumerate(ordered_member_records)
    ]
    for provenance_page_payload in (http_provenance_page, mcp_provenance_page):
        assert [
            {
                provenance_field_name: provenance_source_entry[provenance_field_name]
                for provenance_field_name in provenance_projection_fields
            }
            for provenance_source_entry in provenance_page_payload["items"]
        ] == expected_provenance_entries


async def _verify_missing_sequence_member(
    mcp_protocol_client,
    sequence_asset_identifier,
    source_file_identifiers,
    temporary_root_path,
):
    """Reject an incomplete sequence group while keeping a surviving member readable.

    Args:
        mcp_protocol_client: In-process client connected to the official MCP server.
        sequence_asset_identifier: Sequence asset whose member file is removed.
        source_file_identifiers: Source image file identifiers not owned by the sequence.
        temporary_root_path: Test-owned directory containing the isolated library root.
    """

    async def locate_sequence_files(**file_locator_arguments):
        """Resolve the entire sequence or one selected member through MCP.

        Args:
            **file_locator_arguments: Asset identifier and optional selected file identifier.

        Returns:
            Raw MCP tool result for the file resolution request.
        """
        return await mcp_protocol_client.call_tool(
            "call_tool",
            {"name": "asset_resolve_files", "arguments": file_locator_arguments},
            raise_on_error=False,
        )

    resolved_group_result = await locate_sequence_files(asset_id=sequence_asset_identifier)
    resolved_group_payload = resolved_group_result.structured_content
    first_file_entry, second_file_entry = resolved_group_payload["files"]
    managed_directory_path = Path(resolved_group_payload["directory"])
    assert managed_directory_path.is_relative_to(temporary_root_path)
    (managed_directory_path / second_file_entry["filename"]).unlink()
    failed_locate_error = await _verify_mcp_protocol_error(
        mcp_protocol_client,
        "asset_resolve_files",
        {"asset_id": sequence_asset_identifier},
    )
    assert failed_locate_error["code"] == "ASSET_FILE_UNAVAILABLE"
    assert failed_locate_error["details"]["reason"] == "missing"
    assert failed_locate_error["details"]["file_id"] == second_file_entry["file_id"]
    assert str(managed_directory_path) not in str(failed_locate_error)
    surviving_member_result = await locate_sequence_files(
        asset_id=sequence_asset_identifier,
        file_id=first_file_entry["file_id"],
    )
    assert surviving_member_result.structured_content["files"] == [first_file_entry]
    wrong_file_result = await locate_sequence_files(
        asset_id=sequence_asset_identifier,
        file_id=source_file_identifiers[0],
    )
    assert wrong_file_result.is_error


def _assert_shared_public_fields(first_public_payload, second_public_payload, public_field_names):
    """Assert two public payloads expose identical values for selected fields.

    Args:
        first_public_payload: First decoded public protocol payload.
        second_public_payload: Second decoded public protocol payload.
        public_field_names: Public keys that must match exactly.
    """
    first_public_values_by_field = {public_field_name: first_public_payload[public_field_name] for public_field_name in public_field_names}
    second_public_values_by_field = {
        public_field_name: second_public_payload[public_field_name] for public_field_name in public_field_names
    }
    assert first_public_values_by_field == second_public_values_by_field


def test_http_camera_images_mcp_sequence_preserves_cross_protocol_contract(tmp_path):
    """Import camera files over HTTP and verify their sequence through both protocols."""

    async def verify_cross_protocol_sequence():
        """Verify an MCP sequence built from images imported over HTTP."""
        first_source_path = tmp_path / "red.fit"
        second_source_path = tmp_path / "blue.fit"
        fits.writeto(first_source_path, numpy.full((3, 5), 29, dtype=numpy.int16))
        fits.writeto(second_source_path, numpy.full((3, 5), 31, dtype=numpy.int16))
        sequence_asset_name = "Combined Sequence"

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
                camera_profile_payload = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "POST",
                    "/equipment",
                    201,
                    json=CAMERA_PROFILE_PAYLOAD,
                )
                imported_camera_pair = await _import_http_camera_pair(
                    http_test_client,
                    protocol_request_headers,
                    first_source_path,
                    second_source_path,
                    camera_profile_payload,
                )
                camera_member_records = await _load_camera_image_members(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    camera_profile_payload,
                    *imported_camera_pair,
                )
                sequence_import_payload = await _create_mcp_sequence_asset(
                    mcp_protocol_client,
                    camera_member_records,
                    sequence_asset_name,
                )
                sequence_detail_payload = await _verify_sequence_protocol_detail(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    camera_profile_payload,
                    camera_member_records,
                    sequence_import_payload,
                    sequence_asset_name,
                )
                await _verify_sequence_file_pages(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    sequence_detail_payload,
                    camera_member_records,
                )
                await _verify_source_asset_references(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    camera_member_records,
                    sequence_detail_payload["id"],
                    sequence_asset_name,
                )
                await _verify_sequence_source_provenance(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    sequence_detail_payload["id"],
                    camera_member_records,
                )
                await _verify_missing_sequence_member(
                    mcp_protocol_client,
                    sequence_detail_payload["id"],
                    [camera_member_record["file_id"] for camera_member_record in camera_member_records],
                    tmp_path,
                )

    asyncio.run(verify_cross_protocol_sequence())


def test_http_mcp_sequence_explicit_reverse_order_preserves_member_positions(tmp_path):
    """Create an explicit reverse-ordered sequence after importing sources A then B."""

    async def verify_reverse_member_order():
        """Verify positions, file pages, provenance and reverse references stay B then A."""
        first_source_path = tmp_path / "frame_alpha.fit"
        second_source_path = tmp_path / "frame_beta.fit"
        fits.writeto(first_source_path, numpy.full((3, 5), 41, dtype=numpy.int16))
        fits.writeto(second_source_path, numpy.full((3, 5), 43, dtype=numpy.int16))
        sequence_asset_name = "Reverse Ordered Sequence"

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
                camera_profile_payload = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "POST",
                    "/equipment",
                    201,
                    json=CAMERA_PROFILE_PAYLOAD,
                )
                imported_camera_pair = await _import_http_camera_pair(
                    http_test_client,
                    protocol_request_headers,
                    first_source_path,
                    second_source_path,
                    camera_profile_payload,
                    first_display_name="Source Alpha",
                    second_display_name="Source Beta",
                    import_idempotency_key="reverse-camera-images",
                )
                camera_member_records = await _load_camera_image_members(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    camera_profile_payload,
                    *imported_camera_pair,
                    expected_member_names=("Source Alpha", "Source Beta"),
                )
                first_imported_member, second_imported_member = camera_member_records
                assert first_imported_member["asset_id"] < second_imported_member["asset_id"]
                assert first_imported_member["source_filename"] == "frame_alpha.fit"
                assert second_imported_member["source_filename"] == "frame_beta.fit"
                ordered_member_records = [second_imported_member, first_imported_member]

                sequence_import_payload = await _create_mcp_sequence_asset(
                    mcp_protocol_client,
                    ordered_member_records,
                    sequence_asset_name,
                )
                sequence_detail_payload = await _verify_sequence_protocol_detail(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    camera_profile_payload,
                    camera_member_records,
                    sequence_import_payload,
                    sequence_asset_name,
                )
                await _verify_sequence_file_pages(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    sequence_detail_payload,
                    ordered_member_records,
                )
                await _verify_source_asset_references(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    ordered_member_records,
                    sequence_detail_payload["id"],
                    sequence_asset_name,
                )
                await _verify_sequence_source_provenance(
                    http_test_client,
                    protocol_request_headers,
                    mcp_protocol_client,
                    sequence_detail_payload["id"],
                    ordered_member_records,
                )

    asyncio.run(verify_reverse_member_order())


def test_http_mcp_partial_publish_retries_failed_unit_without_duplicates(tmp_path):
    """Recover a two-source partial import across HTTP and MCP without duplicates."""

    async def verify_partial_publish_recovery():
        """Fail only the second publication, retry it, then verify missing reads are inert."""
        first_source_path = tmp_path / "partial_a.fit"
        second_source_path = tmp_path / "partial_b.fit"
        fits.writeto(first_source_path, numpy.full((3, 5), 61, dtype=numpy.int16))
        fits.writeto(second_source_path, numpy.full((3, 5), 67, dtype=numpy.int16))
        first_asset_display_name = "Partial Alpha"
        second_asset_display_name = "Partial Beta"
        import_idempotency_key = "partial-dual-source"
        retry_idempotency_key = "partial-retry-failed"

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
            with running_application_instance.library_storage_manager.acquire_library_service_binding() as active_service_binding:
                managed_media_paths = active_service_binding.active_library_services.library_media_runtime.managed_media_paths
                image_storage_root_path = managed_media_paths.resolve_asset_parent("image")
            async with (
                create_route_test_client(
                    *build_http_routes(running_application_instance),
                    application_runtime_context=running_application_instance.application_runtime_context,
                ) as http_test_client,
                Client(mcp_listener_url) as mcp_protocol_client,
            ):
                import_plan_payload = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "POST",
                    "/asset-imports/preview",
                    json={
                        "media_type": "image",
                        "source": {
                            "kind": "host_paths",
                            "paths": [str(first_source_path), str(second_source_path)],
                        },
                        "names": [
                            {"source_index": 0, "name": first_asset_display_name},
                            {"source_index": 1, "name": second_asset_display_name},
                        ],
                        "order": "explicit",
                        "frame_type": "light",
                        "role": "capture",
                    },
                )
                assert import_plan_payload["state"] == "ready"
                assert import_plan_payload["planned_asset_count"] == 2
                reread_import_plan = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    f"/asset-imports/preview/{import_plan_payload['preview_id']}",
                )
                assert reread_import_plan == import_plan_payload

                blocked_asset_directory = managed_media_paths.resolve_asset_directory(
                    "image",
                    second_asset_display_name,
                )
                blocked_asset_directory.parent.mkdir(parents=True, exist_ok=True)
                blocked_asset_directory.mkdir()
                accepted_import_payload = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "POST",
                    "/asset-imports",
                    expected_http_status_code=202,
                    json={
                        "preview_id": import_plan_payload["preview_id"],
                        "idempotency_key": import_idempotency_key,
                    },
                )
                import_operation_identifier = accepted_import_payload["operation_id"]
                partial_http_receipt = await _wait_for_http_import_receipt(
                    http_test_client,
                    protocol_request_headers,
                    import_operation_identifier,
                    TERMINAL_IMPORT_STATUS_NAMES,
                )
                partial_mcp_receipt = await _invoke_mcp_protocol_operation(
                    mcp_protocol_client,
                    "asset_operation_get",
                    {"operation_id": import_operation_identifier, "limit": 50},
                )
                assert partial_http_receipt["status"] == "partial"
                assert partial_http_receipt["created_count"] == 1
                assert partial_http_receipt["failed_count"] == 1
                assert partial_http_receipt["remaining_count"] == 0
                assert partial_http_receipt["retryable_units"] == [1]
                shared_receipt_fields = (
                    "operation_id",
                    "kind",
                    "status",
                    "phase",
                    "planned_asset_count",
                    "created_count",
                    "failed_count",
                    "remaining_count",
                    "created",
                    "remaining",
                    "cleanup_pending",
                )
                _assert_shared_public_fields(
                    partial_http_receipt,
                    partial_mcp_receipt,
                    shared_receipt_fields,
                )
                assert partial_http_receipt["retryable_units"] == [1]
                assert partial_mcp_receipt["retryable_units"] == []
                assert partial_http_receipt["failed"][0]["retryable"] is True
                assert partial_mcp_receipt["failed"][0]["retryable"] is False
                _assert_shared_public_fields(
                    partial_http_receipt["failed"][0],
                    partial_mcp_receipt["failed"][0],
                    (
                        "unit_index",
                        "asset_id",
                        "media_type",
                        "file_count",
                        "row_version",
                        "source_index",
                        "code",
                        "stage",
                        "reason_code",
                        "request_id",
                    ),
                )
                partial_created_unit = partial_http_receipt["created"][0]
                partial_failed_unit = partial_http_receipt["failed"][0]
                assert partial_created_unit["unit_index"] == 0
                assert partial_created_unit["source_index"] == 0
                assert partial_created_unit["asset_id"] is not None
                assert partial_created_unit["file_count"] == 1
                assert partial_failed_unit["unit_index"] == 1
                assert partial_failed_unit["source_index"] == 1
                assert partial_failed_unit["code"] == "import_failed"
                assert partial_failed_unit["stage"] == "publishing"
                assert partial_failed_unit["retryable"] is True

                published_image_files = [
                    published_candidate_path
                    for published_candidate_path in image_storage_root_path.rglob("*")
                    if published_candidate_path.is_file()
                ]
                assert len(published_image_files) == 1
                assert list(blocked_asset_directory.iterdir()) == []

                operation_lookup_arguments = {
                    "kind": "import",
                    "idempotency_key": import_idempotency_key,
                }
                http_lookup_payload = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "POST",
                    "/storage/operations/lookup",
                    json=operation_lookup_arguments,
                )
                mcp_lookup_error = await _verify_mcp_protocol_error(
                    mcp_protocol_client,
                    "asset_operation_lookup",
                    operation_lookup_arguments,
                )
                assert http_lookup_payload["operation_id"] == import_operation_identifier
                assert mcp_lookup_error["code"] == "RESOURCE_NOT_FOUND"

                created_asset_identifier = partial_created_unit["asset_id"]
                http_created_detail = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    f"/assets/{created_asset_identifier}",
                )
                mcp_created_detail = await _invoke_mcp_protocol_operation(
                    mcp_protocol_client,
                    "asset_get",
                    {"asset_id": created_asset_identifier},
                )
                assert http_created_detail["name"] == first_asset_display_name
                _assert_shared_public_fields(
                    http_created_detail,
                    mcp_created_detail,
                    ("id", "name", "media_type", "row_version", "file_count", "read_state"),
                )

                blocked_asset_directory.rmdir()
                retry_accepted_payload = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "POST",
                    f"/asset-imports/{import_operation_identifier}/retry",
                    202,
                    json={
                        "unit_indices": [1],
                        "idempotency_key": retry_idempotency_key,
                    },
                )
                assert retry_accepted_payload["operation_id"] == import_operation_identifier
                final_http_receipt = await _wait_for_http_import_receipt(
                    http_test_client,
                    protocol_request_headers,
                    import_operation_identifier,
                    TERMINAL_IMPORT_STATUS_NAMES,
                )
                final_mcp_receipt = await _invoke_mcp_protocol_operation(
                    mcp_protocol_client,
                    "asset_operation_get",
                    {"operation_id": import_operation_identifier, "limit": 50},
                )
                assert final_http_receipt["status"] == "completed"
                assert final_http_receipt["created_count"] == 2
                assert final_http_receipt["failed_count"] == 0
                assert final_http_receipt["remaining_count"] == 0
                assert final_http_receipt["retryable_units"] == []
                _assert_shared_public_fields(
                    final_http_receipt,
                    final_mcp_receipt,
                    shared_receipt_fields,
                )
                final_created_units_by_index = {
                    created_unit_entry["unit_index"]: created_unit_entry for created_unit_entry in final_http_receipt["created"]
                }
                assert set(final_created_units_by_index) == {0, 1}
                original_created_unit = final_created_units_by_index[0]
                retried_created_unit = final_created_units_by_index[1]
                assert original_created_unit["asset_id"] == created_asset_identifier
                assert original_created_unit["row_version"] == partial_created_unit["row_version"]
                assert retried_created_unit["asset_id"] != created_asset_identifier
                assert len({created_asset_identifier, retried_created_unit["asset_id"]}) == 2
                final_published_image_files = [
                    published_candidate_path
                    for published_candidate_path in image_storage_root_path.rglob("*")
                    if published_candidate_path.is_file()
                ]
                assert len(final_published_image_files) == 2
                published_asset_directories = [
                    image_storage_entry for image_storage_entry in image_storage_root_path.iterdir() if image_storage_entry.is_dir()
                ]
                assert len(published_asset_directories) == 2
                for published_directory_path in published_asset_directories:
                    public_file_entries = [
                        published_file_entry
                        for published_file_entry in published_directory_path.iterdir()
                        if published_file_entry.is_file()
                    ]
                    assert len(public_file_entries) == 1

                remaining_asset_detail = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    f"/assets/{created_asset_identifier}",
                )
                remaining_asset_files = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    f"/assets/{created_asset_identifier}/files",
                    params={"expected_version": str(remaining_asset_detail["row_version"])},
                )
                assert remaining_asset_files["total"] == 1
                removed_file_summary = remaining_asset_files["items"][0]
                removed_relative_key = managed_media_paths.build_asset_relative_key(
                    "image",
                    remaining_asset_detail["name"],
                    removed_file_summary["stored_filename"],
                )
                removed_managed_path = managed_media_paths.resolve_managed_file_path(removed_relative_key)
                removed_managed_path.unlink()
                assert not removed_managed_path.exists()

                http_asset_snapshot_before = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    f"/assets/{created_asset_identifier}",
                )
                mcp_asset_snapshot_before = await _invoke_mcp_protocol_operation(
                    mcp_protocol_client,
                    "asset_get",
                    {"asset_id": created_asset_identifier},
                )
                http_receipt_snapshot_before = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    f"/asset-imports/{import_operation_identifier}",
                    params={"limit": "50"},
                )
                mcp_receipt_snapshot_before = await _invoke_mcp_protocol_operation(
                    mcp_protocol_client,
                    "asset_operation_get",
                    {"operation_id": import_operation_identifier, "limit": 50},
                )
                _assert_shared_public_fields(
                    http_asset_snapshot_before,
                    mcp_asset_snapshot_before,
                    ("id", "name", "media_type", "row_version", "file_count", "read_state"),
                )
                _assert_shared_public_fields(
                    http_receipt_snapshot_before,
                    mcp_receipt_snapshot_before,
                    shared_receipt_fields,
                )

                http_missing_error = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    f"/assets/{created_asset_identifier}/preview",
                    expected_http_status_code=409,
                    params={"expected_version": str(http_asset_snapshot_before["row_version"])},
                )
                assert http_missing_error["code"] == "ASSET_FILE_UNAVAILABLE"
                mcp_missing_error = await _verify_mcp_protocol_error(
                    mcp_protocol_client,
                    "asset_resolve_files",
                    {
                        "asset_id": created_asset_identifier,
                        "file_id": removed_file_summary["file_id"],
                    },
                )
                assert mcp_missing_error["code"] == "ASSET_FILE_UNAVAILABLE"
                assert mcp_missing_error["details"]["reason"] == "missing"

                http_asset_snapshot_after = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    f"/assets/{created_asset_identifier}",
                )
                mcp_asset_snapshot_after = await _invoke_mcp_protocol_operation(
                    mcp_protocol_client,
                    "asset_get",
                    {"asset_id": created_asset_identifier},
                )
                http_receipt_snapshot_after = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    f"/asset-imports/{import_operation_identifier}",
                    params={"limit": "50"},
                )
                mcp_receipt_snapshot_after = await _invoke_mcp_protocol_operation(
                    mcp_protocol_client,
                    "asset_operation_get",
                    {"operation_id": import_operation_identifier, "limit": 50},
                )
                assert http_asset_snapshot_after == http_asset_snapshot_before
                assert mcp_asset_snapshot_after == mcp_asset_snapshot_before
                assert http_receipt_snapshot_after == http_receipt_snapshot_before
                assert mcp_receipt_snapshot_after == mcp_receipt_snapshot_before
                assert not removed_managed_path.exists()
                remaining_published_files = [
                    published_candidate_path
                    for published_candidate_path in image_storage_root_path.rglob("*")
                    if published_candidate_path.is_file()
                ]
                assert len(remaining_published_files) == 1

    asyncio.run(verify_partial_publish_recovery())
