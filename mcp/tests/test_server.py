import asyncio
import json
import re
from pathlib import Path

import httpx
import pytest
from fastmcp import Client
from fastmcp.skills import SkillsClientExtension

from astrophoto_mcp.server import create_server
from astrophoto_mcp.tools.status import register_status
from mcp.types import Tool


async def business_tools(client):
    categories = (await client.call_tool('list_tool_categories', {})).data['categories']
    pages = [await client.call_tool('list_category_tools', {'category': c['name']}) for c in categories]
    return [Tool.model_validate(item) for page in pages for item in page.data['tools']]


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_registered_tool_schemas(server, mode):
    original = json.loads((Path(__file__).parent / "fixtures/status_contract.json").read_text(encoding="utf-8"))

    async def exercise():
        async with Client(server, mode=mode) as client:
            tools = await business_tools(client)
            assert set(original).issubset({tool.name for tool in tools})
            for tool in (item for item in tools if item.name in original):
                # v4 drops cosmetic argument titles and explicitly forbids extra
                # properties. The established no-argument interface is unchanged.
                expected = dict(original[tool.name]["inputSchema"])
                expected.pop("title")
                expected["additionalProperties"] = False
                assert tool.input_schema == expected
                assert tool.output_schema == original[tool.name]["outputSchema"]
    asyncio.run(exercise())


def test_packaged_management_skill_is_discoverable_and_matches_tools(monkeypatch, tmp_path):
    monkeypatch.delenv("COMFYUI_URL", raising=False)

    async def exercise():
        async with Client(create_server("http://127.0.0.1:8188"), extensions=[SkillsClientExtension()]) as client:
            entry, = await client.list_skills()
            skill = await client.read_skill(entry.uri)
            assert skill.name == "astrophoto-management"
            tools = {tool.name for tool in await business_tools(client)}
            mentioned = set(re.findall(
                r"`((?:connection|library|equipment|optical_train|project|storage)_[a-z_]+)`",
                skill.files["SKILL.md"].decode("utf-8"),
            ))
            assert {"library_import", "equipment_create", "project_add_assets"} <= mentioned <= tools
            destination = skill.to_directory(tmp_path / skill.name)
            assert (destination / "SKILL.md").read_bytes() == skill.files["SKILL.md"]

    asyncio.run(exercise())


def test_duplicate_registration_fails(server):
    with pytest.raises(ValueError):
        register_status(server, "http://127.0.0.1:8188")


@pytest.mark.parametrize("host", ["comfy.test", "127.0.0.1"])
def test_in_memory_status_contract(host):
    paths = []

    def handler(request):
        path = request.url.path
        paths.append(path)
        if path.endswith("/astrophoto/v1/status"):
            return httpx.Response(200, json={
                "extension": {"id": "ComfyUI_AstroPhoto"}, "runtime": {"routes_registered": True},
                "data_home": "fixture-data", "storage_instance_id": "fixture-instance",
            })
        data = {"system": {"os": "test"}} if path.endswith("system_stats") else {"AstroPhotoFileSource": {}}
        return httpx.Response(200, json=data)

    async def exercise():
        server = create_server(f"http://{host}/proxy", transport=httpx.MockTransport(handler))
        async with Client(server) as client:
            result = await client.call_tool("connection_status", {})
            assert not result.is_error
            expected = {
                "reachable": True, "extension_registered": True, "system": {"os": "test"},
                "source": "bound", "address": f"http://{host}/proxy/",
            }
            expected_paths = ["/proxy/system_stats", "/proxy/object_info/AstroPhotoFileSource"]
            if host == "127.0.0.1":
                expected["astrophoto_loaded"] = True
                expected_paths.append("/proxy/astrophoto/v1/status")
            assert result.structured_content == expected
            assert paths == expected_paths
    asyncio.run(exercise())


@pytest.mark.parametrize("failure", ["404", "500", "disconnect", "timeout", "invalid-json", "wrong-shape"])
def test_diagnostic_failures_are_mcp_errors(failure):
    def handler(request):
        if failure == "disconnect":
            raise httpx.ConnectError("disconnected", request=request)
        if failure == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if failure == "invalid-json":
            return httpx.Response(200, text="not JSON")
        if failure == "wrong-shape":
            return httpx.Response(200, json=[])
        return httpx.Response(int(failure))

    async def exercise():
        async with Client(create_server("http://comfy.test", transport=httpx.MockTransport(handler))) as client:
            result = await client.call_tool("connection_status", {}, raise_on_error=False)
            assert result.is_error
    asyncio.run(exercise())


def test_invalid_packaged_skill_fails_startup(monkeypatch, tmp_path):
    import astrophoto_mcp.server as module

    skill = tmp_path / "broken"
    skill.mkdir()
    (skill / "SKILL.md").write_text("missing frontmatter", encoding="utf-8")
    monkeypatch.setattr(module, "SKILLS_DIRECTORY", tmp_path)
    with pytest.raises(ValueError):
        module.create_server("http://comfy.test")
