"""Exercise the same equipment and calibration edits via real FastMCP and HTTP."""

import asyncio

from fastmcp import Client

from astrophoto.assets.catalog import service, writes
from astrophoto.assets.imports import service as imports
from astrophoto.assets.projects import service as projects
from astrophoto.core.errors import StorageError

from tests.integration.test_calibration_ownership import upload
from tests.integration.test_photography_library import bound_server, capture_equipment, import_items, library_host, request


def test_impact_handle_requires_all_pages_from_one_snapshot(tmp_path, monkeypatch):
    from astrophoto.host.services.library import LibraryCalls

    async def exercise():
        async with library_host(tmp_path) as (browser, runtime):
            token = "first"
            removed = [{"collection": str(idx), "name": "Shared", "reason": "purpose_changed"} for idx in range(51)]
            writes_seen = []

            async def mock_impact(self, request):
                assert request == {"name": "Shared", "patch": {"master_type": "dark"}}
                return {"id": "original", "keep": [], "detach": removed, "attach": [], "confirmation_token": token}

            async def write(self, request):
                writes_seen.append(request)
                raise StorageError("REVISION_CONFLICT")

            monkeypatch.setattr(LibraryCalls, "preview_update", mock_impact)
            monkeypatch.setattr(LibraryCalls, "update_asset", write)
            async with Client(bound_server(browser, runtime)) as agent:
                async def invoke(**fields):
                    return await agent.call_tool("library_update", {"name": "Shared", **fields}, raise_on_error=False)

                first = (await invoke(master_type="dark")).data
                assert len(first["detach"]) == 50 and "confirmation" not in first
                assert (await invoke(master_type="dark", impact_offset=999)).is_error
                assert (await invoke(continue_with="invalid")).is_error
                assert (await invoke(master_type="dark", confirmation=first["continue_with"], confirmed=True)).is_error
                token = "second"
                removed.insert(0, {"collection": "Inserted", "name": "Shared", "reason": "purpose_changed"})
                stale = await invoke(continue_with=first["continue_with"])
                assert stale.is_error and "REVISION_CONFLICT" in stale.content[0].text
                first = (await invoke(master_type="dark")).data
                last = (await invoke(continue_with=first["continue_with"])).data
                assert first["detach"] + last["detach"] == removed and last["confirmation"]
                assert writes_seen == []
                assert (await invoke(master_type="dark", confirmation=last["confirmation"], confirmed=True)).is_error
                assert writes_seen == [{"name": "Shared", "patch": {"master_type": "dark"},
                                        "expected_id": "original", "confirmation_token": "second"}]
    asyncio.run(exercise())


def test_path_copy_does_not_reinterpret_selected_dark_as_bias(tmp_path, monkeypatch):
    async def exercise():
        async with library_host(tmp_path) as (browser, runtime):
            camera, group = await capture_equipment(browser)
            selected = upload(runtime.storage, {"kind": "calibration_master", "name": "Dark", "master_type": "dark",
                                                "camera_id": camera})
            source = tmp_path / "light.fit"
            source.write_bytes(b"original")
            stage = imports.stage_copy

            def change_after_stage(*args, **kwargs):
                stage(*args, **kwargs)
                service.edit_resource(runtime.storage, "image_result", selected, {"master_type": "bias"})

            monkeypatch.setattr(imports, "stage_copy", change_after_stage)
            receipt = await import_items(browser, sources=[str(source)], catalog={
                "name": "New", "kind": "subframe_collection", "frame_type": "light", "equipment_train_id": group,
                "master_ids": [selected]})
            assert receipt["copied"] == 1 and receipt["binding_error"]["code"] == "REVISION_CONFLICT"
            assert not service.list_masters(runtime.storage, receipt["collection_id"])["items"]
            assert source.read_bytes() == b"original"
    asyncio.run(exercise())


def test_mcp_preserves_import_when_both_associations_fail(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise StorageError("LIBRARY_RECORD_NOT_FOUND")

    async def exercise():
        async with library_host(tmp_path) as (browser, runtime):
            camera, _ = await capture_equipment(browser)
            upload(runtime.storage, {"kind": "calibration_master", "name": "Bias", "master_type": "bias", "camera_id": camera})
            source = tmp_path / "light.fit"
            source.write_bytes(b"source")
            async with Client(bound_server(browser, runtime)) as agent:
                await agent.call_tool("project_create", {"name": "Test"})
                monkeypatch.setattr(writes, "add_bindings", fail)
                monkeypatch.setattr(projects, "add_references_in_session", fail)
                task = (await agent.call_tool("library_import", {
                    "name": "Light", "source_paths": [str(source)], "frame_type": "light",
                    "asset_type": "subframe_collection", "equipment": {"equipment_group": "Capture test group"},
                    "master_names": ["Bias"], "project_name": "Test",
                })).data
                for _ in range(100):
                    done = (await agent.call_tool("library_import_status", {"task": task["task"]})).data
                    if done["phase"] == "completed":
                        break
                    await asyncio.sleep(0.03)
                assert done["imported"] == 1
                assert done["binding_error"]["code"] == done["project_error"]["code"] == "LIBRARY_RECORD_NOT_FOUND"
                row, = (await request(browser, "GET", "/catalog/subframe_collection", 200))["items"]
                assert row["count"] == 1 and source.read_bytes() == b"source"
    asyncio.run(exercise())


def test_equipment_and_library_edit_roundtrip(tmp_path):
    async def exercise():
        async with library_host(tmp_path) as (browser, runtime):
            camera, group = await capture_equipment(browser)
            upload(runtime.storage, {"kind": "calibration_master", "name": "Bias", "master_type": "bias", "camera_id": camera})
            upload(runtime.storage, {"kind": "calibration_master", "name": "Flat", "master_type": "flat",
                                     "equipment_train_id": group})
            source = tmp_path / "light.fit"
            source.write_bytes(b"original")
            async with Client(bound_server(browser, runtime)) as agent:
                async def call(tool, **kwargs):
                    return (await agent.call_tool(tool, kwargs)).data

                renamed = await call("equipment_update", name="Capture test camera", new_name="Main",
                                     notes="old", technical_fields={"pixel_size_um": 3.76})
                assert renamed["name"] == "Main" and renamed["pixel_size_um"] == 3.76
                cleared = await call("equipment_update", name="Main", notes=None)
                assert cleared["cleared"] == ["notes"]
                assert (await request(browser, "GET", "/equipment/" + camera, 200))["pixel_size_um"] == 3.76
                await call("equipment_group_create", name="Other")
                updated = await call("equipment_group_update", name="Other", camera="Main")
                assert updated["camera"] == "Main" and not updated["has_capture_references"]
                await call("project_create", name="Sky")
                task = await call("library_import", name="Light", source_paths=[str(source)], asset_type="subframe_collection",
                                  frame_type="light", equipment={"equipment_group": "Capture test group"},
                                  master_names=["Flat", "Bias"], project_name="Sky")
                for _ in range(100):
                    done = await call("library_import_status", task=task["task"])
                    if done["status"] not in ("queued", "running"):
                        break
                    await asyncio.sleep(0.03)
                assert done["imported"] == 1 and done["project_reference"]
                blocked = await agent.call_tool("equipment_group_update", {"name": "Capture test group", "camera": None},
                                                raise_on_error=False)
                assert blocked.is_error and "SAVE_AS_REQUIRED" in blocked.content[0].text
                args = {"name": "Light", "equipment": {"equipment_group": "Other"}}
                impact = await call("library_update", **args)
                assert impact["status"] == "preview"
                assert [item["name"] for item in impact["detach"]] == ["Flat"]
                assert [item["name"] for item in impact["keep"]] == ["Bias"]
                assert len((await call("library_get", name="Light"))["calibration_masters"]) == 2
                rejected = await agent.call_tool("library_update", {**args, "confirmation": impact["confirmation"],
                                                                  "confirmed": True, "notes": "changed"}, raise_on_error=False)
                assert rejected.is_error
                saved = await call("library_update", **args, confirmation=impact["confirmation"], confirmed=True)
                assert saved["detach_count"] == 1
                result = await call("library_get", name="Light")
                assert len(result["calibration_masters"]) == 1
                assert source.read_bytes() == b"original"
    asyncio.run(exercise())
