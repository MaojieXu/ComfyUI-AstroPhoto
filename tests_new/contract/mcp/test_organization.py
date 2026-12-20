import asyncio
from functools import partial

from fastmcp import Client
from tests_new.support.equipment import application
from tests_new.support.mcp import failure

from astrophoto_new.database.models import Asset
from astrophoto_new.mcp.registry import build_catalog
from astrophoto_new.mcp.server import create_server


async def invoke(client, operation, **arguments):
    response = await client.call_tool("call_tool", {"name": operation, "arguments": arguments})
    assert not response.is_error
    return response.structured_content


def test_organization_discovery_keeps_operations_private_and_declares_versions(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            assert {tool.name for tool in await client.list_tools()} == {
                "usage_guide",
                "list_tool_categories",
                "list_category_tools",
                "call_tool",
            }
            for category, prefix, extra in [
                ("projects", "project", ["folder_create", "folder_update", "folder_delete", "add_assets", "remove_asset"]),
            ]:
                result = await client.call_tool("list_category_tools", {"category": category})
                tools = {t["name"]: t for t in result.structured_content["tools"]}
                assert set(tools) == {f"{prefix}_{op}" for op in ["list", "get", "create", "update", "delete", *extra]}
                for name, tool in tools.items():
                    assert tool["annotations"]["readOnlyHint"] == name.endswith(("_list", "_get"))
                    assert "MISSING" not in str(tool)
                    if name.endswith("_delete"):
                        assert {"expected_version", "confirmed"} <= set(tool["inputSchema"]["required"])
            assert {"project_id", "folder_id", "expected_version"} <= set(tools["project_add_assets"]["inputSchema"]["required"])

    asyncio.run(exercise())


def test_mcp_project_references_by_asset_id(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            with app.storage.acquire() as binding, binding.services.assets.database.write() as tx:
                asset = Asset(name="Dark", name_key="dark", media_type="image", origin="imported", role="capture", frame_type="dark")
                tx.session.add(asset)
                tx.session.flush()
                key = asset.id
            call = partial(invoke, client)

            project = await call("project_create", name="Sky", notes="Plan")
            pid = project["id"]
            await call("project_update", project_id=pid, expected_version=1, name="Orion")
            assert (await call("project_get", target="Orion"))["notes"] == "Plan"
            folder = await call(
                "project_folder_create", project_id=pid, expected_version=2, parent_id=project["root_folder_id"], name="Raw"
            )
            destination = {"project_id": pid, "folder_id": folder["folder_id"]}
            await call("project_folder_update", **destination, expected_version=3, name="Ha")
            source = {**destination, "asset_ids": [key], "expected_version": 4}
            assert (await call("project_add_assets", **source))["added_count"] == 1
            await failure(client, "call_tool", {"name": "project_add_assets", "arguments": source}, "REVISION_CONFLICT")
            skipped = await call("project_add_assets", **destination, expected_version=5, asset_ids=[key])
            assert skipped == {"added_count": 0, "skipped_count": 1, "row_version": 5}
            assert (await call("project_list", q="Orion", sort="asset_count", has_assets=True))["items"][0]["asset_count"] == 1
            assert (await call("asset_search", project_id=pid))["total"] == 1
            refs = await call("asset_references", asset_id=key, relation="project")
            assert refs["items"][0]["folder_path"] == ["Ha"] and refs["counts"] == {"project": 1}
            assert (await call("asset_search", project_folder_id=folder["folder_id"]))["total"] == 1
            await call("project_remove_asset", **destination, asset_id=key, expected_version=5)
            await call("project_folder_delete", **destination, expected_version=6, confirmed=True)
            await call("project_delete", project_id=pid, expected_version=7, confirmed=True)
            assert (await call("project_list"))["total"] == 0
            assert (await call("asset_references", asset_id=key, relation="project"))["items"] == []
            assert (await call("asset_get", asset_id=key))["row_version"] == 1

    asyncio.run(exercise())


def test_master_reclassification_moves_groups_without_changing_inventory(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            with app.storage.acquire() as binding, binding.services.assets.database.write() as tx:
                master = Asset(
                    name="Master",
                    name_key="master",
                    media_type="image",
                    origin="imported",
                    role="master",
                    frame_type="dark",
                )
                tx.session.add(master)
                tx.session.flush()
                key = master.id
            call = partial(invoke, client)
            for version, frame in enumerate(("dark", "flat", "light"), start=1):
                if version > 1:
                    await call("asset_update", asset_id=key, expected_version=version - 1, frame_type=frame)
                stats = await call("asset_statistics", group_by="frame_type_role", role=["master"])
                assert stats["totals"]["asset_count"] == 1
                assert [(g["frame_type"], g["role"], g["asset_count"]) for g in stats["groups"]] == [(frame, "master", 1)]
                page = await call("asset_search", frame_type=["dark", "flat", "bias", "dark_flat"], role=["master", "capture"])
                assert [item["id"] for item in page["items"]] == ([] if frame == "light" else [key])

    asyncio.run(exercise())
