import asyncio

import pytest
from fastmcp import Client
from fastmcp.skills import SkillsClientExtension
from tests.support.listener import available_port
from tests.support.mcp import failure

from astrophoto.mcp.lifecycle import Listener


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_protocol_guide_and_closed_catalog(mode, monkeypatch):
    async def exercise():
        port = available_port()
        monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(port))
        listener = Listener(trusted_local=True)
        await listener.retry()
        try:
            extensions = [SkillsClientExtension()] if mode == "auto" else []
            async with Client(listener.details().url, mode=mode, extensions=extensions) as client:
                guide = await client.call_tool("usage_guide", {})
                assert "No business operations" in guide.content[0].text
                assert (await client.call_tool("list_tool_categories", {})).structured_content == {"categories": []}
                assert len(await client.list_tools()) == 4
                uri = "skill://astrophoto-management/SKILL.md"
                asset_uri = "skill://astrophoto-assets/SKILL.md"
                tuning_uri = "skill://astrophoto-node-tuning/SKILL.md"
                if mode == "auto":
                    assert {s.uri for s in await client.list_skills()} == {
                        uri,
                        asset_uri,
                        tuning_uri,
                    }
                assert "list_category_tools" in (await client.read_resource(uri))[0].text
                assert "asset_search" in (await client.read_resource(asset_uri))[0].text
                tuning = (await client.read_resource(tuning_uri))[0].text
                assert "get_node_definition" in tuning and "expected_generation" in tuning
                await failure(client, "probe_set", {}, "UNKNOWN_TOOL")
                await failure(client, "list_category_tools", {"category": "probe"}, "UNKNOWN_CATEGORY")
                for name in ("usage_guide", "call_tool", "probe_set"):
                    await failure(client, "call_tool", {"name": name}, "UNKNOWN_TOOL")
        finally:
            await listener.close()

    asyncio.run(exercise())
