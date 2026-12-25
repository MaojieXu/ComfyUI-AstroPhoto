"""Small synthetic operations for catalog and protocol tests."""

import json

from tests.support.probe import ProbeRecordOutput

from astrophoto.mcp.discovery import PublicOperationDefinition
from astrophoto.schemas.schema_models import EmptyInputModel


async def fetch_category_definitions(
    mcp_protocol_client,
    operation_category_name,
):
    """List category tools, then request their detailed schemas for comparison.

    Args:
        mcp_protocol_client: Connected MCP protocol client.
        operation_category_name: Operation category name requested from the server.
    """
    category_summary_response = await mcp_protocol_client.call_tool(
        "list_category_tools",
        {"category": operation_category_name},
    )
    declared_tool_items = category_summary_response.structured_content["tools"]
    assert all(
        set(declared_tool_item) == {"name", "description", "readOnly"}
        for declared_tool_item in declared_tool_items
    )
    selected_tool_names = [
        declared_tool_item["name"] for declared_tool_item in declared_tool_items
    ]
    detail_lookup_request = {
        "category": operation_category_name,
        "names": selected_tool_names,
        "include_output": True,
    }
    detailed_tool_items = (
        await mcp_protocol_client.call_tool(
            "list_category_tools",
            detail_lookup_request,
        )
    ).structured_content["tools"]
    for declared_tool_item, tool_detail_item in zip(
        declared_tool_items,
        detailed_tool_items,
        strict=True,
    ):
        assert declared_tool_item["name"] == tool_detail_item["name"]
        assert declared_tool_item["description"] == tool_detail_item["description"]
        assert (
            declared_tool_item["readOnly"]
            == tool_detail_item["annotations"]["readOnlyHint"]
        )
        assert (
            "inputSchema" in tool_detail_item
            and "outputSchema" in tool_detail_item
        )
    return detailed_tool_items


def build_sample_operation(
    public_operation_name,
    operation_category_name="example",
    *,
    operation_execution_callback=None,
    is_read_only=True,
):
    """Build one synthetic public MCP operation for protocol tests."""
    return PublicOperationDefinition(
        public_operation_name=public_operation_name,
        operation_category_name=operation_category_name,
        operation_description_text=f"Run {public_operation_name}",
        operation_input_model=EmptyInputModel,
        operation_output_model=ProbeRecordOutput,
        operation_execution_callback=operation_execution_callback
        if operation_execution_callback is not None
        else lambda _: ProbeRecordOutput(
            value=public_operation_name,
            row_version=1,
        ),
        is_read_only=is_read_only,
        operation_visibility_predicate=lambda: True,
        operation_allowed_predicate=lambda: True,
    )


async def verify_tool_failure_response(
    mcp_protocol_client,
    public_operation_name,
    operation_input_payload,
    expected_error_code,
):
    """Invoke one MCP tool expecting a sanitized public error payload.

    Args:
        mcp_protocol_client: Connected MCP protocol client.
        public_operation_name: MCP public operation name to invoke.
        operation_input_payload: Arguments passed to the failing tool call.
        expected_error_code: Expected public error code.
    """
    tool_error_result = await mcp_protocol_client.call_tool(
        public_operation_name,
        operation_input_payload,
        raise_on_error=False,
    )
    assert tool_error_result.is_error
    decoded_error_payload = json.loads(tool_error_result.content[0].text)
    assert (
        decoded_error_payload["error"]["code"] == expected_error_code
        and decoded_error_payload["request_id"]
    )
    assert "private-value" not in str(tool_error_result)
    return decoded_error_payload["error"]
