"""Small synthetic operations for catalog and protocol tests."""

import json

from tests_new.support.probe import Record

from astrophoto_new.mcp.discovery import Operation
from astrophoto_new.schemas.common import Empty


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
