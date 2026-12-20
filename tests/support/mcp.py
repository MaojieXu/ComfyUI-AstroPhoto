"""Small synthetic operations for catalog and protocol tests."""

import json

from tests.support.probe import Record

from astrophoto.mcp.discovery import Operation
from astrophoto.schemas.common import Empty


async def category_definitions(client, category):
    summary = await client.call_tool("list_category_tools", {"category": category})
    items = summary.structured_content["tools"]
    assert all(set(item) == {"name", "description", "readOnly"} for item in items)
    names = [item["name"] for item in items]
    request = {"category": category, "names": names, "include_output": True}
    details = (await client.call_tool("list_category_tools", request)).structured_content["tools"]
    for item, detail in zip(items, details, strict=True):
        assert item["name"] == detail["name"]
        assert item["description"] == detail["description"]
        assert item["readOnly"] == detail["annotations"]["readOnlyHint"]
        assert "inputSchema" in detail and "outputSchema" in detail
    return details


def sample_operation(name, category="example", *, execute=None, read_only=True):
    return Operation(
        name=name,
        category=category,
        description=f"Run {name}",
        parameters=Empty,
        output=Record,
        execute=execute if execute is not None else lambda _: Record(value=name, row_version=1),
        read_only=read_only,
        visible=lambda: True,
        allowed=lambda: True,
    )


async def failure(client, name, data, expected):
    result = await client.call_tool(name, data, raise_on_error=False)
    assert result.is_error
    body = json.loads(result.content[0].text)
    assert body["error"]["code"] == expected and body["request_id"]
    assert "private-value" not in str(result)
    return body["error"]
