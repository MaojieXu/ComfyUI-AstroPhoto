"""Equipment constants and MCP calls for isolated protocol tests."""

CAMERA = {"name": "Main", "product_name": "ASI2600", "equipment_type": "camera"}


async def call(client, operation, **kwargs):
    result = await client.call_tool("call_tool", {"name": "equipment_" + operation, "arguments": kwargs})
    assert not result.is_error
    return result.structured_content
