import asyncio
import re

import pytest
from fastmcp import Client
from fastmcp.skills import SkillsClientExtension

from astrophoto.mcp.server import create_server


def test_packaged_management_skill_is_discoverable_and_matches_tools(monkeypatch, tmp_path, business_tools):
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
            guidance = skill.files["SKILL.md"].decode("utf-8")
            assert "`task` credential" in guidance and "library_import_status" in guidance
            assert "If no credential was received at all, stop and ask the user" in guidance
            assert "original instance" in guidance and "do not guess the task or resubmit" in guidance
            assert "Never submit the same import or append twice" in guidance
            destination = skill.to_directory(tmp_path / skill.name)
            assert (destination / "SKILL.md").read_bytes() == skill.files["SKILL.md"]

    asyncio.run(exercise())


def test_invalid_packaged_skill_fails_startup(monkeypatch, tmp_path):
    import astrophoto.mcp.server as module

    skill = tmp_path / "broken"
    skill.mkdir()
    (skill / "SKILL.md").write_text("missing frontmatter", encoding="utf-8")
    monkeypatch.setattr(module, "SKILLS_DIRECTORY", tmp_path)
    with pytest.raises(ValueError):
        module.create_server("http://comfy.test")
