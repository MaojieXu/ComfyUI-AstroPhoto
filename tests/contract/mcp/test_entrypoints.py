"""Contract checks for MCP public entrypoints and bundled skill resources."""

import asyncio

import pytest
from fastmcp import Client
from fastmcp.skills import SkillsClientExtension
from tests.support.listener import find_available_loopback_port
from tests.support.mcp import verify_tool_failure_response

from astrophoto.mcp.lifecycle import McpListenerController


@pytest.mark.parametrize("requested_protocol_mode", ["auto", "legacy"])
def test_protocol_guide_and_closed_catalog(requested_protocol_mode, monkeypatch):
    async def run_protocol_guide_check():
        """Exercise the requested MCP mode against a local listener."""
        mcp_listener_port = find_available_loopback_port()
        monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(mcp_listener_port))
        mcp_listener_controller = McpListenerController(is_trusted_local=True)
        await mcp_listener_controller.retry_listener_startup()
        try:
            skill_client_extensions = [SkillsClientExtension()] if requested_protocol_mode == "auto" else []
            async with Client(
                mcp_listener_controller.read_listener_details().listener_service_url,
                mode=requested_protocol_mode,
                extensions=skill_client_extensions,
            ) as mcp_protocol_client:
                management_guide_payload = await mcp_protocol_client.call_tool(
                    "usage_guide",
                    {},
                )
                assert "No business operations" in management_guide_payload.content[0].text
                assert (await mcp_protocol_client.call_tool("list_tool_categories", {})).structured_content == {"categories": []}
                assert len(await mcp_protocol_client.list_tools()) == 4
                management_skill_uri = "skill://astrophoto-management/SKILL.md"
                asset_skill_uri = "skill://astrophoto-assets/SKILL.md"
                tuning_skill_uri = "skill://astrophoto-node-tuning/SKILL.md"
                workflow_skill_uri = "skill://astrophoto-workflow-building/SKILL.md"
                if requested_protocol_mode == "auto":
                    assert {listed_skill_resource.uri for listed_skill_resource in await mcp_protocol_client.list_skills()} == {
                        management_skill_uri,
                        asset_skill_uri,
                        tuning_skill_uri,
                        workflow_skill_uri,
                    }
                assert "list_category_tools" in (await mcp_protocol_client.read_resource(management_skill_uri))[0].text
                assert "asset_search" in (await mcp_protocol_client.read_resource(asset_skill_uri))[0].text
                tuning_guide_text = (await mcp_protocol_client.read_resource(tuning_skill_uri))[0].text
                assert "get_node_definition" in tuning_guide_text
                assert "expected_generation" in tuning_guide_text
                assert "get_workflow_job" in (await mcp_protocol_client.read_resource(workflow_skill_uri))[0].text
                await verify_tool_failure_response(mcp_protocol_client, "probe_set", {}, "UNKNOWN_TOOL")
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "list_category_tools",
                    {"category": "probe"},
                    "UNKNOWN_CATEGORY",
                )
                for public_tool_name in ("usage_guide", "call_tool", "probe_set"):
                    await verify_tool_failure_response(
                        mcp_protocol_client,
                        "call_tool",
                        {"name": public_tool_name},
                        "UNKNOWN_TOOL",
                    )
        finally:
            await mcp_listener_controller.close_listener_controller()

    asyncio.run(run_protocol_guide_check())
