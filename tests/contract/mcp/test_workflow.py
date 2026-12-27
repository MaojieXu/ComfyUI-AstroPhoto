"""Contract checks for live MCP workflow discovery and asset-node insertion."""

import asyncio

import pytest
from fastmcp import Client
from tests.support.application import (
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
    open_test_application,
)
from tests.support.http import create_route_test_client, send_http_test_request
from tests.support.mcp import fetch_category_definitions
from tests.support.media import create_asset_file, create_two_frame_sequence

from astrophoto.api.registry import build_http_routes
from astrophoto.mcp.registry import build_operation_catalog
from astrophoto.mcp.server import create_mcp_server
from astrophoto.schemas.workflow import WorkflowReplyDocument
from astrophoto.services.workflow import WorkflowClientRouterService


@pytest.mark.usefixtures("runtime_without_database")
def test_live_workflow_contract_roundtrip(tmp_path):
    async def verify_live_workflow_contract():
        """Verify workflow discovery, offline errors and browser reply roundtrips."""
        async with open_test_application(tmp_path) as isolated_application_context:
            running_event_loop = asyncio.get_running_loop()
            workflow_message_queue = asyncio.Queue()
            isolated_application_context.workflow_router_service = WorkflowClientRouterService(
                lambda workflow_event_name, workflow_message_data, workflow_session_identifier: running_event_loop.call_soon_threadsafe(
                    workflow_message_queue.put_nowait,
                    (
                        workflow_event_name,
                        workflow_message_data,
                        workflow_session_identifier,
                    ),
                ),
                lambda workflow_session_identifier: workflow_session_identifier == "page",
            )
            registered_http_routes = build_http_routes(
                isolated_application_context,
                selected_group_names=[],
            )
            runtime_request_headers = {
                **LOCAL_AUTHENTICATION_HEADERS,
                RUNTIME_IDENTIFIER_HEADER: isolated_application_context.application_runtime_context.application_runtime_identifier,
                "Sec-Fetch-Site": "same-origin",
            }
            async with (
                create_route_test_client(
                    *registered_http_routes,
                    application_runtime_context=isolated_application_context.application_runtime_context,
                ) as http_protocol_client,
                Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client,
            ):
                workflow_tool_definitions = await fetch_category_definitions(mcp_protocol_client, "workflow")
                assert len({tool_description_record["name"] for tool_description_record in workflow_tool_definitions}) == 23
                list_canvas_request = {"name": "list_canvas", "arguments": {}}
                offline_tool_response = await mcp_protocol_client.call_tool(
                    "call_tool",
                    list_canvas_request,
                )
                assert offline_tool_response.structured_content["error"] == "FRONTEND_OFFLINE"
                await send_http_test_request(
                    http_protocol_client,
                    runtime_request_headers,
                    "POST",
                    "/workflow/register",
                    204,
                    json={"client_id": "page"},
                )
                workflow_tool_task = asyncio.create_task(mcp_protocol_client.call_tool("call_tool", list_canvas_request))
                (
                    workflow_event_name,
                    list_request_payload,
                    list_browser_client_id,
                ) = await asyncio.wait_for(workflow_message_queue.get(), 3)
                assert (
                    workflow_event_name,
                    list_request_payload["operation"],
                    list_browser_client_id,
                ) == ("astrophoto.workflow", "list_canvas", "page")
                workflow_reply_result = {
                    "ok": True,
                    "data": {"workflows": [{"canvas_id": 7, "saved": False}]},
                }
                workflow_reply_receipt = {
                    "request_id": list_request_payload["request_id"],
                    "client_id": list_browser_client_id,
                    "result": workflow_reply_result,
                }
                await send_http_test_request(
                    http_protocol_client,
                    runtime_request_headers,
                    "POST",
                    "/workflow/reply",
                    204,
                    json=workflow_reply_receipt,
                )
                listed_canvas_payload = (await workflow_tool_task).structured_content["data"]
                selected_page_identifier = listed_canvas_payload["client_id"]
                listed_workflow_records = listed_canvas_payload["workflows"]
                selected_canvas_identifier = listed_workflow_records[0]["canvas_id"]
                assert type(selected_canvas_identifier) is int and selected_canvas_identifier > 0
                assert listed_workflow_records == [{"canvas_id": selected_canvas_identifier, "saved": False}]
                workflow_tool_task = asyncio.create_task(
                    mcp_protocol_client.call_tool(
                        "call_tool",
                        {
                            "name": "get_workflow",
                            "arguments": {"canvas_id": selected_canvas_identifier},
                        },
                    )
                )
                (
                    received_event_name,
                    graph_request_payload,
                    graph_browser_client_id,
                ) = await asyncio.wait_for(workflow_message_queue.get(), 3)
                assert received_event_name == "astrophoto.workflow" and graph_browser_client_id == list_browser_client_id
                assert graph_request_payload["arguments"] == {"canvas_id": 7}
                workflow_reply_receipt["request_id"] = graph_request_payload["request_id"]
                workflow_reply_receipt["result"] = {
                    "ok": True,
                    "data": {"canvas_id": 7, "workflow": {"id": "native", "canvas_id": 7}},
                }
                await send_http_test_request(
                    http_protocol_client,
                    runtime_request_headers,
                    "POST",
                    "/workflow/reply",
                    204,
                    json=workflow_reply_receipt,
                )
                assert (await workflow_tool_task).structured_content["data"] == {
                    "client_id": selected_page_identifier,
                    "canvas_id": selected_canvas_identifier,
                    "workflow": {"id": "native", "canvas_id": 7},
                }

    asyncio.run(verify_live_workflow_contract())


def test_add_asset_node_resolves_selection_before_dispatch(tmp_path):
    async def verify_add_asset_node_selection():
        """Check which resolved asset selection reaches the workflow bridge."""
        async with open_test_application(tmp_path) as isolated_application_context:
            with isolated_application_context.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                library_media_runtime = library_service_binding.active_library_services.library_media_runtime
                (
                    sequence_asset_identifier,
                    first_frame_file_identifier,
                    second_frame_file_identifier,
                    sequence_row_version,
                    _,
                ) = create_two_frame_sequence(
                    library_media_runtime.database_transaction_manager,
                    library_media_runtime,
                )
                (
                    image_asset_identifier,
                    image_file_identifier,
                    _,
                ) = create_asset_file(
                    library_media_runtime.database_transaction_manager,
                    library_media_runtime.managed_media_paths,
                    asset_display_name="Single",
                )
                library_instance_identifier = library_service_binding.library_instance_identifier
            sent_workflow_commands = []
            created_node_reply = {"node_id": 0}

            def capture_workflow_command(
                received_event_name,
                workflow_message_payload,
                workflow_session_identifier,
            ):
                """Capture one outgoing workflow command and return a fake reply.

                Args:
                    received_event_name: Workflow bridge event name.
                    workflow_message_payload: Outgoing workflow request payload.
                    workflow_session_identifier: Registered client display session.
                """
                sent_workflow_commands.append(
                    (
                        workflow_session_identifier,
                        workflow_message_payload["operation"],
                        workflow_message_payload["arguments"],
                    )
                )
                workflow_reply_data = (
                    {"workflows": [{"canvas_id": 7}]} if workflow_message_payload["operation"] == "list_canvas" else created_node_reply
                )
                workflow_router_service.receive_workflow_reply(
                    WorkflowReplyDocument.model_validate(
                        {
                            "client_id": workflow_session_identifier,
                            "request_id": workflow_message_payload["request_id"],
                            "result": {"ok": True, "data": workflow_reply_data},
                        }
                    )
                )

            workflow_router_service = WorkflowClientRouterService(
                capture_workflow_command,
                lambda workflow_session_identifier: True,
            )
            isolated_application_context.workflow_router_service = workflow_router_service
            workflow_router_service.register_workflow_client("page")
            async with Client(create_mcp_server(build_operation_catalog(isolated_application_context))) as mcp_protocol_client:

                async def invoke_public_operation(
                    public_operation_name,
                    **operation_input_arguments,
                ):
                    """Call one public MCP operation and return its structured payload.

                    Args:
                        public_operation_name: Public operation name forwarded as the MCP tool call's name.
                        operation_input_arguments: Arguments for the declared operation.

                    Returns:
                        Structured MCP response content.
                    """
                    tool_call_reply = await mcp_protocol_client.call_tool(
                        "call_tool",
                        {
                            "name": public_operation_name,
                            "arguments": operation_input_arguments,
                        },
                        raise_on_error=False,
                    )
                    return tool_call_reply.structured_content

                workflow_tools_by_name = {
                    tool_description_record["name"]: tool_description_record
                    for tool_description_record in await fetch_category_definitions(
                        mcp_protocol_client,
                        "workflow",
                    )
                }
                add_node_tool_description = workflow_tools_by_name["add_asset_node"]
                assert add_node_tool_description["annotations"]["readOnlyHint"] is False
                assert set(add_node_tool_description["inputSchema"]["required"]) == {
                    "canvas_id",
                    "asset_id",
                    "expected_version",
                }
                canvas_listing_payload = (await invoke_public_operation("list_canvas"))["data"]
                selected_canvas_identifier = canvas_listing_payload["workflows"][0]["canvas_id"]
                selected_page_identifier = canvas_listing_payload["client_id"]
                asset_file_items = (
                    await invoke_public_operation(
                        "asset_files",
                        asset_id=sequence_asset_identifier,
                        expected_version=sequence_row_version,
                    )
                )["items"]
                for asset_file_item, sequence_file_identifier in zip(
                    asset_file_items,
                    (
                        first_frame_file_identifier,
                        second_frame_file_identifier,
                    ),
                    strict=True,
                ):
                    assert asset_file_item["file_id"] == sequence_file_identifier
                    add_node_tool_reply = await invoke_public_operation(
                        "add_asset_node",
                        canvas_id=selected_canvas_identifier,
                        expected_version=1,
                        asset_id=sequence_asset_identifier,
                        file_id=sequence_file_identifier,
                        position=[4, 5],
                    )
                    (
                        target_browser_client_id,
                        workflow_operation_name,
                        workflow_command_arguments,
                    ) = sent_workflow_commands[-1]
                    registered_node_type = workflow_command_arguments["type"]
                    assert registered_node_type == "AstroPhotoFileSource"
                    assert add_node_tool_reply["data"] == {
                        "node_id": 0,
                        "node_type": registered_node_type,
                        "title": asset_file_item["name"],
                        "asset_id": sequence_asset_identifier,
                        "file_id": sequence_file_identifier,
                        "client_id": selected_page_identifier,
                    }
                    assert (
                        target_browser_client_id,
                        workflow_operation_name,
                        workflow_command_arguments["canvas_id"],
                        workflow_command_arguments["position"],
                    ) == ("page", "add_node", 7, [4, 5])
                    assert workflow_command_arguments["title"] == asset_file_item["name"]
                    assert workflow_command_arguments["parameters"] == {
                        "source": (f"asset:{library_instance_identifier}:{sequence_asset_identifier}:{sequence_file_identifier}")
                    }
                image_tool_reply = await invoke_public_operation(
                    "add_asset_node",
                    canvas_id=selected_canvas_identifier,
                    expected_version=1,
                    asset_id=image_asset_identifier,
                )
                (
                    target_browser_client_id,
                    workflow_operation_name,
                    workflow_command_arguments,
                ) = sent_workflow_commands[-1]
                image_node_type = workflow_command_arguments["type"]
                assert image_node_type == "AstroPhotoFileSource"
                assert image_tool_reply["data"] == {
                    "node_id": 0,
                    "node_type": image_node_type,
                    "title": "Single",
                    "asset_id": image_asset_identifier,
                    "client_id": selected_page_identifier,
                }
                assert (
                    target_browser_client_id,
                    workflow_operation_name,
                    workflow_command_arguments["canvas_id"],
                ) == ("page", "add_node", 7)
                assert workflow_command_arguments["title"] == "Single"
                assert workflow_command_arguments["parameters"] == {
                    "source": f"asset:{library_instance_identifier}:{image_asset_identifier}"
                }

                sent_workflow_commands.clear()
                rejected_tool_result = await invoke_public_operation(
                    "add_asset_node",
                    canvas_id=selected_canvas_identifier,
                    expected_version=1,
                    asset_id=sequence_asset_identifier,
                    file_id=image_file_identifier,
                )
                assert rejected_tool_result["error"]["code"] == "RESOURCE_NOT_FOUND"
                assert (
                    await invoke_public_operation(
                        "add_asset_node",
                        canvas_id=selected_canvas_identifier + 1,
                        expected_version=1,
                        asset_id=sequence_asset_identifier,
                    )
                )["error"] == "CANVAS_NOT_FOUND"
                assert not sent_workflow_commands

                created_node_reply["node_id"] = True
                unconfirmed_node_result = await invoke_public_operation(
                    "add_asset_node",
                    canvas_id=selected_canvas_identifier,
                    expected_version=1,
                    asset_id=image_asset_identifier,
                )
                assert unconfirmed_node_result["error"] == "RESULT_UNCONFIRMED"
                assert len(sent_workflow_commands) == 1

    asyncio.run(verify_add_asset_node_selection())
