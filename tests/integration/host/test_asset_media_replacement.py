"""Exercise the real protocol boundaries for replacement authorization."""

import asyncio

import numpy
import pytest
from astropy.io import fits
from fastmcp import Client
from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
    open_test_application,
)
from tests.support.http import create_route_test_client, send_http_test_request

from astrophoto.api.registry import build_http_routes
from astrophoto.mcp.registry import build_operation_catalog
from astrophoto.mcp.server import create_mcp_server


@pytest.mark.parametrize("should_use_mcp_client", [False, True])
def test_replacement_scopes_failed_unit_then_repairs_missing_file(tmp_path, should_use_mcp_client):
    async def run_replacement_protocol_flow():
        """Complete replacement, missing-file repair, and version checks over one protocol."""
        source_frame_path = tmp_path / "first.fit"
        changed_frame_path = tmp_path / "another.fit"
        source_pixel_array = numpy.arange(12, dtype=numpy.uint16).reshape(3, 4)
        fits.writeto(source_frame_path, source_pixel_array)
        fits.writeto(changed_frame_path, source_pixel_array + 1)
        async with open_test_application(tmp_path / "data") as started_application_instance:
            protocol_request_headers = {
                **LOCAL_AUTHENTICATION_HEADERS,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME_IDENTIFIER_HEADER: started_application_instance.application_runtime_context.application_runtime_identifier,
                INSTANCE_IDENTIFIER_HEADER: started_application_instance.library_storage_manager.library_instance_identifier,
            }
            async with (
                create_route_test_client(
                    *build_http_routes(started_application_instance),
                    application_runtime_context=started_application_instance.application_runtime_context,
                ) as http_test_client,
                Client(create_mcp_server(build_operation_catalog(started_application_instance))) as mcp_test_client,
            ):

                async def invoke_mcp_operation(mcp_operation_name, **mcp_operation_arguments):
                    """Invoke one discovered MCP operation through the public tool.

                    Args:
                        mcp_operation_name: Public operation name to invoke.
                        mcp_operation_arguments: JSON arguments for that operation.

                    Returns:
                        Structured content returned by the public call tool.
                    """
                    tool_call_result = await mcp_test_client.call_tool(
                        "call_tool",
                        {
                            "name": mcp_operation_name,
                            "arguments": mcp_operation_arguments,
                        },
                    )
                    return tool_call_result.structured_content

                async def wait_for_operation_completion(target_operation_identifier, expected_status_name):
                    """Poll one operation until it leaves queued or running state.

                    Args:
                        target_operation_identifier: Identifier returned by operation lookup.
                        expected_status_name: Terminal status required by the test.

                    Returns:
                        Final operation response with the expected status.
                    """
                    async with asyncio.timeout(10):
                        while True:
                            observed_operation_result = await invoke_mcp_operation(
                                "asset_operation_get",
                                operation_id=target_operation_identifier,
                            )
                            if observed_operation_result["status"] not in (
                                "queued",
                                "running",
                            ):
                                assert observed_operation_result["status"] == expected_status_name
                                return observed_operation_result
                            await asyncio.sleep(0.02)

                if should_use_mcp_client:
                    initial_import_plan = await invoke_mcp_operation(
                        "asset_import_preview",
                        media_type="image",
                        paths=[str(source_frame_path)],
                    )
                else:
                    initial_import_plan = await send_http_test_request(
                        http_test_client,
                        protocol_request_headers,
                        "POST",
                        "/asset-imports/preview",
                        json={
                            "media_type": "image",
                            "source": {
                                "kind": "host_paths",
                                "paths": [str(source_frame_path)],
                            },
                        },
                    )
                source_frame_path.unlink()
                if should_use_mcp_client:
                    assert type(initial_import_plan["preview_id"]) is int
                    refreshed_import_plan = await invoke_mcp_operation(
                        "asset_import_plan",
                        preview_id=initial_import_plan["preview_id"],
                    )
                    assert refreshed_import_plan["preview_id"] == initial_import_plan["preview_id"]
                    accepted_operation_response = await invoke_mcp_operation(
                        "asset_import_commit",
                        preview_id=initial_import_plan["preview_id"],
                    )
                    looked_up_operation = await invoke_mcp_operation(
                        "asset_operation_lookup",
                        preview_id=initial_import_plan["preview_id"],
                    )
                    assert looked_up_operation["operation_id"] == accepted_operation_response["operation_id"]
                else:
                    accepted_operation_response = await send_http_test_request(
                        http_test_client,
                        protocol_request_headers,
                        "POST",
                        "/asset-imports",
                        202,
                        json={
                            "preview_id": initial_import_plan["preview_id"],
                            "idempotency_key": "initial",
                        },
                    )
                accepted_operation_identifier = accepted_operation_response["operation_id"]
                await wait_for_operation_completion(accepted_operation_identifier, "failed")
                retry_unit_binding = {
                    "operation_id": accepted_operation_identifier,
                    "unit_index": 0,
                }
                if should_use_mcp_client:
                    replacement_import_plan = await invoke_mcp_operation(
                        "asset_import_preview",
                        media_type="image",
                        paths=[str(changed_frame_path)],
                        retry_for=retry_unit_binding,
                    )
                else:
                    replacement_import_plan = await send_http_test_request(
                        http_test_client,
                        protocol_request_headers,
                        "POST",
                        "/asset-imports/preview",
                        json={
                            "media_type": "image",
                            "source": {
                                "kind": "host_paths",
                                "paths": [str(changed_frame_path)],
                            },
                            "retry_for": retry_unit_binding,
                        },
                    )
                    await send_http_test_request(
                        http_test_client,
                        protocol_request_headers,
                        "POST",
                        "/asset-imports",
                        422,
                        json={
                            "preview_id": replacement_import_plan["preview_id"],
                            "idempotency_key": "not-new",
                        },
                    )
                retry_request_arguments = {
                    "unit_indices": [0],
                    "preview_id": replacement_import_plan["preview_id"],
                    "idempotency_key": "replace",
                }
                if should_use_mcp_client:
                    resumed_operation_response = await invoke_mcp_operation(
                        "asset_import_retry",
                        operation_id=accepted_operation_identifier,
                        **retry_request_arguments,
                    )
                else:
                    resumed_operation_response = await send_http_test_request(
                        http_test_client,
                        protocol_request_headers,
                        "POST",
                        f"/asset-imports/{accepted_operation_identifier}/retry",
                        202,
                        json=retry_request_arguments,
                    )
                assert resumed_operation_response["operation_id"] == accepted_operation_identifier
                created_asset_row = (await wait_for_operation_completion(accepted_operation_identifier, "completed"))["created"][0]
                created_asset_identifier = created_asset_row["asset_id"]
                created_asset_version = created_asset_row["row_version"]
                asset_resource_path = f"/assets/{created_asset_identifier}"
                asset_files_response = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    asset_resource_path + f"/files?expected_version={created_asset_version}",
                )
                managed_file_summary = asset_files_response["items"][0]
                managed_file_identifier = managed_file_summary["file_id"]
                with started_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                    managed_file_path = (
                        library_service_binding.active_library_services.library_media_runtime.managed_media_paths.resolve_asset_directory(
                            "image",
                            replacement_import_plan["items"][0]["asset_name"],
                        )
                        / managed_file_summary["stored_filename"]
                    )
                numpy.testing.assert_array_equal(fits.getdata(managed_file_path), source_pixel_array + 1)
                managed_file_path.unlink()
                fits.writeto(source_frame_path, source_pixel_array)
                repair_request_body = {
                    "expected_version": created_asset_version,
                    "source": {
                        "kind": "host_paths",
                        "paths": [str(source_frame_path)],
                    },
                    "idempotency_key": "missing",
                }

                async def request_managed_file_repair(expected_status_code):
                    """Request repair impact or submission through the selected protocol.

                    Args:
                        expected_status_code: Impact status for preflight or accepted status for repair.

                    Returns:
                        Structured impact response or accepted operation metadata.
                    """
                    if should_use_mcp_client:
                        return await invoke_mcp_operation(
                            "asset_repair",
                            asset_id=created_asset_identifier,
                            file_id=managed_file_identifier,
                            **repair_request_body,
                        )
                    return await send_http_test_request(
                        http_test_client,
                        protocol_request_headers,
                        "POST",
                        asset_resource_path + f"/files/{managed_file_identifier}/repairs",
                        expected_status_code,
                        json=repair_request_body,
                    )

                repair_impact_response = await request_managed_file_repair(200)
                assert (
                    repair_impact_response["file_id"] == managed_file_identifier
                    and not managed_file_path.exists()
                    and str(tmp_path) not in str(repair_impact_response)
                )
                repair_request_body["confirmation"] = repair_impact_response["confirmation"]
                assert type(repair_impact_response["confirmation"]) is (int if should_use_mcp_client else str)
                queued_repair_response = await request_managed_file_repair(202)
                await wait_for_operation_completion(queued_repair_response["operation_id"], "completed")
                numpy.testing.assert_array_equal(fits.getdata(managed_file_path), source_pixel_array)
                repaired_files_response = await send_http_test_request(
                    http_test_client,
                    protocol_request_headers,
                    "GET",
                    asset_resource_path + f"/files?expected_version={created_asset_version + 1}",
                )
                assert repaired_files_response["items"][0]["file_id"] == managed_file_identifier

    asyncio.run(run_replacement_protocol_flow())
