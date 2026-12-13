"""The shared host service keeps one lease, one live library and one error vocabulary."""

import asyncio
import errno
from threading import Event

import pytest
from filelock import Timeout

from astrophoto.core.config import AppConfig
from astrophoto.core.errors import StorageError
from astrophoto.equipment.devices.schemas import CreateDevice, DeviceDetail
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.host.services import HostServices

URL = "http://127.0.0.1:8188"


@pytest.fixture
def host(tmp_path):
    runtime = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime)
    runtime.storage.equipment.create_equipment(
        CreateDevice(equipment_type="camera", name="Camera", product_name="Model"))
    try:
        yield runtime
    finally:
        runtime.lifecycle.close()


def test_readiness_reports_the_live_phase(host):
    services = HostServices(host, URL)
    assert services.readiness() == (True, "ready")
    host.lifecycle.close()
    assert services.readiness() == (True, "closed")


def test_invoke_reports_a_closed_library(host):
    services = HostServices(host, URL)
    host.lifecycle.close()

    async def exercise():
        with pytest.raises(StorageError) as failure:
            await services.equipment.resolve("equipment", "Camera")
        assert failure.value.code == "STORAGE_NOT_OPEN"
        assert (failure.value.diagnostic.stage, failure.value.diagnostic.reason_code) == (
            "require_storage", "storage_not_open")

    asyncio.run(exercise())


def test_invoke_normalizes_shared_failures(host):
    services = HostServices(host, URL)

    def lock_timeout(_storage):
        raise Timeout("/tmp/astrophoto.lock")

    def disk_full(_storage):
        raise OSError(errno.ENOSPC, "no space left")

    def unexpected(_storage):
        raise ValueError("driver defect")

    async def exercise():
        with pytest.raises(StorageError) as busy:
            await services._invoke(lock_timeout, response_model=None)
        assert busy.value.code == "STORAGE_BUSY"
        assert (busy.value.diagnostic.stage, busy.value.diagnostic.reason_code) == ("lock_active_root", "store_lock_held")
        with pytest.raises(StorageError) as space:
            await services._invoke(disk_full, response_model=None)
        assert space.value.code == "INSUFFICIENT_DISK_SPACE"
        assert isinstance(space.value.__cause__, OSError)
        with pytest.raises(ValueError, match="driver defect"):
            await services._invoke(unexpected, response_model=None)

    asyncio.run(exercise())


def test_invoke_keeps_only_the_declared_output(host):
    services = HostServices(host, URL)

    def work(storage):
        return {**storage.equipment.resolve_name("Camera"), "extra_field": True}

    async def exercise():
        result = await services._invoke(work, response_model=DeviceDetail)
        assert isinstance(result, dict) and "usage_summary" in result
        assert result["name"] == "Camera" and "extra_field" not in result

    asyncio.run(exercise())


def test_cancelled_waiter_keeps_the_lease_until_the_query_finishes(host, monkeypatch):
    services = HostServices(host, URL)
    storage = host.storage
    resolve_name = storage.equipment.resolve_name
    entered = Event()
    release = Event()

    def pause_read(name):
        entered.set()
        assert release.wait(10), "the test did not resume the equipment read"
        return resolve_name(name)

    monkeypatch.setattr(storage.equipment, "resolve_name", pause_read)

    async def exercise():
        reading = asyncio.create_task(services.equipment.resolve("equipment", "Camera"))
        assert await asyncio.to_thread(entered.wait, 5)
        reading.cancel()
        with pytest.raises(asyncio.CancelledError):
            await reading
        closing = asyncio.create_task(asyncio.to_thread(host.lifecycle.close))
        try:
            async with asyncio.timeout(5):
                while host.lifecycle.phase == "ready":
                    await asyncio.sleep(0)
            assert host.lifecycle.phase == "closing"
            assert not (await asyncio.wait({closing}, timeout=0.5))[0], "storage closed while the query was paused"
        finally:
            release.set()
            await closing

    asyncio.run(exercise())


def test_project_calls_report_a_closed_library(host):
    services = HostServices(host, URL)
    host.lifecycle.close()

    async def exercise():
        with pytest.raises(StorageError) as failure:
            await services.projects.project_read({"q": "", "sort": "name_asc"})
        assert failure.value.code == "STORAGE_NOT_OPEN"
        assert (failure.value.diagnostic.stage, failure.value.diagnostic.reason_code) == (
            "require_storage", "storage_not_open")

    asyncio.run(exercise())


def test_project_calls_validate_query_body_and_path(host):
    services = HostServices(host, URL)

    async def exercise():
        with pytest.raises(StorageError) as body:
            await services.projects.project_create({"name": ""})
        assert body.value.code == "INVALID_REQUEST"
        assert body.value.details == {"location": "body", "validation_type": "string_too_short", "field": "name"}
        with pytest.raises(StorageError) as query:
            await services.projects.project_read({"name": "", "view": "summary"})
        assert query.value.code == "INVALID_REQUEST"
        assert query.value.details == {"location": "query", "validation_type": "string_too_short", "field": "name"}
        with pytest.raises(StorageError) as path:
            await services.projects.project_read({"view": "summary"}, project_id="not-a-uuid")
        assert path.value.code == "INVALID_REQUEST"
        assert path.value.details["location"] == "path" and path.value.details["field"] == "id"

    asyncio.run(exercise())


def test_project_calls_round_trip_a_tree(host):
    services = HostServices(host, URL)

    async def exercise():
        created = await services.projects.project_create({"name": "M31", "notes": "original"})
        assert created["revision"] == 1 and created["notes"] == "original"
        summary = await services.projects.project_read({"name": "M31", "view": "summary"})
        assert summary["project"] == created
        project_id = created["id"]
        folders = await services.projects.project_add_folders(project_id, {"paths": ["/Raw/Lights"]})
        assert [item["name"] for item in folders["items"]] == ["Raw", "Lights"]
        node = await services.projects.project_read({"path": "/Raw", "view": "node"},
                                                    project_id=project_id)
        renamed = await services.projects.project_update_node(
            project_id, node["node"]["id"], {"revision": node["node"]["revision"], "name": "RawData"})
        assert renamed["name"] == "RawData" and renamed["revision"] == 2
        impact = await services.projects.project_read({"path": "/", "view": "impact"},
                                                      project_id=project_id)
        assert impact["affected_folders"] == 2 and impact["affected_references"] == 0
        with pytest.raises(StorageError) as missing:
            await services.projects.project_remove(project_id, None, None)
        assert missing.value.code == "REVISION_CONFLICT"
        assert missing.value.details == {"reason": "impact_confirmation_required"}
        removed = await services.projects.project_remove(project_id, None, impact["impact_token"])
        assert removed == {"id": project_id, "path": "/", "deleted": True, "affected_folders": 2, "affected_references": 0,
                           "impact_token": impact["impact_token"]}
        with pytest.raises(StorageError) as gone:
            await services.projects.project_read({"name": "M31", "view": "summary"})
        assert gone.value.code == "LIBRARY_RECORD_NOT_FOUND"

    asyncio.run(exercise())


def test_a_cancelled_project_read_keeps_the_lease(host, monkeypatch):
    from astrophoto.assets.projects import service as project_service

    services = HostServices(host, URL)
    entered, release = Event(), Event()
    original = project_service.read_projects

    def pause_read(runtime, query):
        entered.set()
        assert release.wait(10), "the test did not resume the project read"
        return original(runtime, query)

    monkeypatch.setattr(project_service, "read_projects", pause_read)

    async def exercise():
        reading = asyncio.create_task(services.projects.project_read({"q": "", "sort": "name_asc"}))
        assert await asyncio.to_thread(entered.wait, 5)
        reading.cancel()
        with pytest.raises(asyncio.CancelledError):
            await reading
        closing = asyncio.create_task(asyncio.to_thread(host.lifecycle.close))
        try:
            async with asyncio.timeout(5):
                while host.lifecycle.phase == "ready":
                    await asyncio.sleep(0)
            assert host.lifecycle.phase == "closing"
            assert not (await asyncio.wait({closing}, timeout=0.5))[0], "storage closed while the read was paused"
        finally:
            release.set()
            await closing

    asyncio.run(exercise())


def test_cancelled_project_write_keeps_lease_and_commits_once(host, monkeypatch):
    from astrophoto.assets.projects import service

    services = HostServices(host, URL)
    entered, release = Event(), Event()
    original = service.save_project
    attempts = []

    def paused(runtime, body):
        attempts.append(body.name)
        entered.set()
        assert release.wait(10)
        return original(runtime, body)

    monkeypatch.setattr(service, "save_project", paused)

    async def run():
        writing = asyncio.create_task(services.projects.project_create({"name": "Once"}))
        try:
            assert await asyncio.to_thread(entered.wait, 5)
            writing.cancel()
            with pytest.raises(asyncio.CancelledError):
                await writing
            assert host.lifecycle._requests == 1
        finally:
            release.set()
        async with asyncio.timeout(5):
            while host.lifecycle._requests:
                await asyncio.sleep(0.01)
        page = await services.projects.project_read({})
        assert attempts == ["Once"] and [row["name"] for row in page["items"]] == ["Once"]

    asyncio.run(run())


def test_all_project_tools_refuse_closing_library(host, monkeypatch):
    from fastmcp import Client
    from astrophoto.mcp.server import create_server

    services = HostServices(host, URL)
    monkeypatch.setattr(services, "readiness", lambda: (True, "closing"))
    project = {"project_name": "P"}
    cases = {
        "project_list": {}, "project_get": project, "project_create": {"name": "P"},
        "project_update": {**project, "notes": "a"}, "project_impact": project, "project_delete": project,
        "project_create_folders": {**project, "paths": ["/A"]},
        "project_add_assets": {**project, "folder_path": "/", "assets": [{"name": "A"}]},
        "project_update_node": {**project, "path": "/A", "new_name": "B"},
        "project_remove_node": {**project, "path": "/A"},
    }

    async def run():
        async with Client(create_server(URL, services=services), mode="legacy") as agent:
            for tool, args in cases.items():
                result = await agent.call_tool(tool, args, raise_on_error=False)
                assert result.is_error and result.content[0].text.startswith("INSTANCE_UNAVAILABLE:"), tool

    asyncio.run(run())


def test_project_empty_edit_preserves_impact_and_legacy_session_scope(host):
    from fastmcp import Client
    from astrophoto.mcp.server import create_server

    services = HostServices(host, URL)
    server = create_server(URL, services=services)

    async def run():
        project = await services.projects.project_create({"name": "P"})
        await services.projects.project_add_folders(project["id"], {"paths": ["/A/1", "/A/2"]})
        target = {"project_name": "P", "path": "/A"}
        async with Client(server, mode="legacy") as agent, Client(server, mode="legacy") as other:
            preview = await agent.call_tool("project_impact", target)
            page = await agent.call_tool("project_get", {**target, "limit": 1})
            for args in ({}, {"new_name": None, "new_parent_path": None}):
                result = await agent.call_tool("project_update_node", {**target, **args}, raise_on_error=False)
                assert result.is_error and result.content[0].text.startswith("INVALID_ARGUMENT:")
            second = await agent.call_tool("project_get", {
                "project_name": "P", "continue_with": page.data["continue_with"]})
            assert second.data["items"][0]["name"] == "2"
            params = {**target, "confirmation": preview.data["confirmation"], "confirmed": True}
            refused = await other.call_tool("project_remove_node", params, raise_on_error=False)
            assert refused.is_error and refused.content[0].text.startswith("CONFIRMATION_EXPIRED:")
            assert (await agent.call_tool("project_remove_node", params)).data["status"] == "removed"

    asyncio.run(run())


@pytest.mark.parametrize("action", ["rename", "move", "delete", "missing", "changed"])
def test_node_identity_survives_ancestor_rename_and_path_reuse(host, monkeypatch, action):
    """Use the originally selected ID even if another node takes over its old path."""
    from fastmcp import Client
    from astrophoto.mcp.server import create_server

    async def exercise():
        services = HostServices(host, URL)
        projects = services.projects
        project = await projects.project_create({"name": "P"})
        pid = project["id"]
        created = await projects.project_add_folders(pid, {"paths": ["/A/X", "/Dest"]})
        ancestor, selected, destination = created["items"]
        update = projects.project_update_node

        async def node(path):
            return (await projects.project_read({"path": path, "view": "node"}, project_id=pid))["node"]

        async def reuse():
            await update(pid, ancestor["id"], {"revision": ancestor["revision"], "name": "B"})
            await projects.project_add_folders(pid, {"paths": ["/A/X"]})

        async with Client(create_server(URL, services=services), mode="legacy") as client:
            args = {"project_name": "P", "path": "/A/X"}
            if action in ("rename", "move"):
                async def interleave(project_id, node_id, body):
                    assert node_id == selected["id"]
                    await reuse()
                    if action == "move":
                        await update(pid, destination["id"], {"revision": destination["revision"], "name": "Moved"})
                    return await update(project_id, node_id, body)

                monkeypatch.setattr(projects, "project_update_node", interleave)
                changes = {"new_name": "Y"} if action == "rename" else {"new_parent_path": "/Dest"}
                response = await client.call_tool("project_update_node", {**args, **changes})
                path = "/B/Y" if action == "rename" else "/Moved/X"
                assert response.data["path"] == path
                assert (await node(path))["id"] == selected["id"]
            else:
                preview = (await client.call_tool("project_impact", args)).data
                await reuse()
                if action == "missing":
                    impact = await projects.project_read({"path": "/B/X", "view": "impact"}, project_id=pid)
                    await projects.project_remove(pid, selected["id"], impact["impact_token"])
                if action == "changed":
                    await projects.project_add_folders(pid, {"paths": ["/B/X/Child"]})
                response = await client.call_tool("project_remove_node", {
                    **args, "confirmation": preview["confirmation"], "confirmed": True,
                }, raise_on_error=False)
                if action == "delete":
                    assert response.data["path"] == "/B/X"
                    with pytest.raises(StorageError, match="LIBRARY_RECORD_NOT_FOUND"):
                        await node("/B/X")
                else:
                    assert response.is_error
                    if action == "changed":
                        assert (await node("/B/X/Child"))["parent_id"] == selected["id"]
            assert (await node("/A/X"))["id"] != selected["id"]

    asyncio.run(exercise())
