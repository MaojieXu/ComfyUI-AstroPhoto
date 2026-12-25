"""Equipment constants and MCP calls for isolated protocol tests."""

CAMERA_PROFILE_PAYLOAD = {
    "name": "Main",
    "product_name": "ASI2600",
    "equipment_type": "camera",
}


async def invoke_equipment_operation(
    mcp_protocol_client,
    equipment_operation_name,
    **equipment_operation_arguments,
):
    """Invoke one equipment operation over the MCP protocol.

    Args:
        mcp_protocol_client: Connected MCP protocol client.
        equipment_operation_name: Equipment operation suffix used in the tool call.
        equipment_operation_arguments: Equipment operation arguments forwarded to the tool.
    """
    tool_call_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {
            "name": "equipment_" + equipment_operation_name,
            "arguments": equipment_operation_arguments,
        },
    )
    assert not tool_call_result.is_error
    return tool_call_result.structured_content
