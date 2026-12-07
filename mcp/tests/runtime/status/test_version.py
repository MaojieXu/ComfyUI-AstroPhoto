import asyncio
import json

import pytest
from fastmcp import Client

from astrophoto_mcp import __version__

@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_version_tool_reports_installed_package(server, mode):
    async def exercise():
        async with Client(server, mode=mode) as client:
            result = await client.call_tool("version", {})
            assert not result.is_error
            assert result.structured_content == {"name": "astrophoto-mcp", "version": __version__}
            assert result.data == result.structured_content
            assert json.loads(result.content[0].text) == result.structured_content
    asyncio.run(exercise())
