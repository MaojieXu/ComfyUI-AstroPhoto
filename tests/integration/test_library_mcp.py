"""FastMCP against the real extension catalog and storage API."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import anyio
import httpx
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from fastmcp import Client
from fastmcp.exceptions import ToolError

from astrophoto.api.routes import register_routes
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.host.services import HostServices
from astrophoto.system.startup_log import StartupLog
from astrophoto.core.config import AppConfig
from astrophoto.core.errors import StorageError
from astrophoto.mcp.server import create_server


def test_mcp_logs_before_host_then_browser_opens_first_library(tmp_path, monkeypatch):
    root = tmp_path / ".astrophoto"
    monkeypatch.setenv("ASTROPHOTO_MCP_LOG_DATA_ROOT", str(root))

    def offline(request):
        raise httpx.ConnectError("offline test host", request=request)

    async def exercise():
        assert not root.exists()
        async with Client(create_server("http://127.0.0.1:1", transport=httpx.MockTransport(offline)),
                          mode="legacy") as agent:
            result = await agent.call_tool("project_create", {"name": "offline"}, raise_on_error=False)
            assert result.is_error and "HOST_NOT_BOUND" in result.content[0].text
        # A standalone MCP server has no host event sink and must not create log files.
        assert not root.exists()

        runtime = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", root),
                            host_temp=tmp_path / "host-temp", on_ready=lambda _storage: None)
        runtime.startup_log = StartupLog(tmp_path / "pending", "test")
        runtime.lifecycle.startup_log = runtime.startup_log
        runtime.runlog.start(runtime.startup_log)
        assert runtime.runlog.record("backend.started", "finished", outcome="succeeded", source="host.lifecycle")
        runtime.trusted_local = True
        routes = web.RouteTableDef()
        register_routes(routes, runtime)
        app = web.Application()
        app.add_routes(routes)
        try:
            async with TestClient(TestServer(app)) as browser:
                resp = await browser.get("/astrophoto/v1/status")
                assert (await resp.json())["storage"]["status"] == "not_open"
                resp = await browser.post("/astrophoto/v1/storage/open", headers={
                    "X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin",
                })
                assert resp.status in (200, 202), await resp.text()
                with anyio.fail_after(10):
                    while (await resp.json())["status"] != "ready":
                        await asyncio.sleep(.025)
                        resp = await browser.get("/astrophoto/v1/storage/lifecycle", headers={
                            "X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin",
                        })
                        assert resp.status == 200, await resp.text()
                url = f"http://127.0.0.1:{browser.server.port}"
                async with Client(create_server(url, services=HostServices(runtime, url)), mode="legacy") as agent:
                    assert (await agent.call_tool("library_list", {})).data["items"] == []
            assert (root / "database" / "assets.db").is_file()
            assert runtime.startup_log.path.parent == root / "runtime/logs"
            assert runtime.startup_log.path.is_file()
        finally:
            runtime.lifecycle.close()
            runtime.runlog.close()

    asyncio.run(exercise())


def test_append_subframes_pins_target_before_lookup_and_submission(tmp_path, monkeypatch):
    from tests.integration.test_photography_library import capture_equipment, import_items, library_client

    source = tmp_path / "lights" / "frame.fit"
    source.parent.mkdir()
    source.write_bytes(b"original")
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            await import_items(client, sources=[str(source.parent)], catalog={
                "kind": "subframe_collection", "name": "Lights", "frame_type": "dark", "camera_id": camera_id,
            })
            from astrophoto.core.errors import StorageError

            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            seen = []
            async def reject_append(instance_id, operation_id, collection_name, sources):
                seen.append((instance_id, collection_name, sources))
                raise StorageError("TARGET_INSTANCE_MISMATCH")
            monkeypatch.setattr(services.imports, "append", reject_append)
            async with Client(create_server(url, services=services), mode="legacy") as agent:
                result = await agent.call_tool("library_add_subframes", {
                    "collection_name": "Lights", "source_paths": [str(source.parent)],
                }, raise_on_error=False)
                assert result.is_error and "TARGET_INSTANCE_MISMATCH" in result.content[0].text
            assert seen == [(storage.workspaces.instance_id, "Lights", [str(source.parent)])]
            assert source.read_bytes() == b"original"
    asyncio.run(exercise())


def test_asset_update_pins_lookup_and_write_to_original_instance(tmp_path, monkeypatch):
    from tests.integration.test_photography_library import import_items, library_client, request

    source = tmp_path / "result.fit"
    source.write_bytes(b"original")
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={
                "kind": "image_result", "name": "Result", "asset_type": "image_result",
            })
            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            seen = []
            async def reject_update(instance_id, body):
                assert body == {"name": "Result", "patch": {"notes": "changed", "equipment_group": None,
                                                            "filter_name": None, "filter_state": "unknown"}}
                seen.append(instance_id)
                raise ToolError("TARGET_INSTANCE_MISMATCH: selected instance changed")
            monkeypatch.setattr(services.library, "update_asset", reject_update)
            async with Client(create_server(url, services=services), mode="legacy") as agent:
                result = await agent.call_tool("library_update", {
                    "name": "Result", "notes": "changed", "equipment": None,
                }, raise_on_error=False)
                assert result.is_error and "TARGET_INSTANCE_MISMATCH" in result.content[0].text
            assert seen == [storage.workspaces.instance_id]
            row, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            assert row["notes"] is None
    asyncio.run(exercise())


def test_asset_import_submits_names_to_original_instance(tmp_path, monkeypatch):
    from tests.integration.test_photography_library import capture_equipment, import_items, library_client, request

    source = tmp_path / "lights" / "frame.fit"
    source.parent.mkdir()
    source.write_bytes(b"original")
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            await import_items(client, sources=[str(source.parent)], catalog={
                "kind": "subframe_collection", "name": "Lights", "frame_type": "dark", "camera_id": camera_id,
            })
            seen = []
            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            async def reject_submit(instance_id, operation_id, sources, catalog, project):
                assert sources == [str(source)]
                assert catalog == {"kind": "image_result", "asset_type": "master_frame", "name": "Master",
                                  "master_type": "dark", "camera": "Capture test camera", "filter_state": "unknown"}
                assert project is None
                seen.append(instance_id)
                raise StorageError("TARGET_INSTANCE_MISMATCH")
            monkeypatch.setattr(services.imports, "submit", reject_submit)
            async with Client(create_server(url, services=services), mode="legacy") as agent:
                result = await agent.call_tool("library_import", {
                    "asset_type": "master_frame", "name": "Master", "source_paths": [str(source)],
                    "master_type": "dark", "equipment": {"camera": "Capture test camera", "filter_state": "unknown"},
                }, raise_on_error=False)
                assert result.is_error and "TARGET_INSTANCE_MISMATCH" in result.content[0].text
            assert seen == [storage.workspaces.instance_id]
            rows = (await request(client, "GET", "/catalog/assets", 200))["items"]
            assert [row["name"] for row in rows] == ["Lights"]
            assert source.read_bytes() == b"original"
    asyncio.run(exercise())


def test_project_asset_addition_pins_lookups_and_write(tmp_path, monkeypatch):
    from tests.integration.test_photography_library import import_items, library_client, request

    source = tmp_path / "result.fit"
    source.write_bytes(b"original")
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={
                "kind": "image_result", "name": "Result", "asset_type": "image_result",
            })
            project = await request(client, "POST", "/catalog/projects", 201, {"name": "Project"})
            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            read = services.projects.project_read
            seen = []
            async def observe_read(instance_id, query, *, project_id=None):
                seen.append(("project", instance_id))
                return await read(instance_id, query, project_id=project_id)
            async def reject_write(instance_id, project_id, body):
                seen.append(("write", instance_id))
                raise StorageError("TARGET_INSTANCE_MISMATCH")
            monkeypatch.setattr(services.projects, "project_read", observe_read)
            monkeypatch.setattr(services.projects, "project_add_references", reject_write)
            async with Client(create_server(url, services=services), mode="legacy") as agent:
                result = await agent.call_tool("project_add_assets", {
                    "project_name": "Project", "folder_path": "/", "assets": [{"name": "Result"}],
                }, raise_on_error=False)
                assert result.is_error and "TARGET_INSTANCE_MISMATCH" in result.content[0].text
            assert [step for step, _ in seen] == ["project", "write"]
            assert all(identity == storage.workspaces.instance_id for _, identity in seen)
            current = await request(client, "GET", "/catalog/projects/" + project["id"], 200)
            assert current["items"] == []
            assert source.read_bytes() == b"original"
    asyncio.run(exercise())


def test_project_create_binds_the_instance_before_writing(tmp_path, monkeypatch):
    from tests.integration.test_photography_library import library_client, request

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            async def switched():
                return {"base_url": url, "registered": True, "phase": "ready",
                        "storage_instance_id": "11111111-1111-4111-8111-111111111111"}
            monkeypatch.setattr(services, "binding", switched)
            async with Client(create_server(url, services=services), mode="legacy") as agent:
                result = await agent.call_tool("project_create", {"name": "Stale"}, raise_on_error=False)
                assert result.is_error and "TARGET_INSTANCE_MISMATCH" in result.content[0].text
            assert (await request(client, "GET", "/catalog/projects", 200))["items"] == []
    asyncio.run(exercise())


def test_project_create_reports_unconfirmed_when_receipt_fails_after_commit(tmp_path, monkeypatch):
    from astrophoto.assets.projects import service as projects
    from tests.integration.test_photography_library import library_client, request

    original = projects.save_project
    def invalid_response(*args, **kwargs):
        return {**original(*args, **kwargs), "notes": object()}
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            monkeypatch.setattr(projects, "save_project", invalid_response)
            async with Client(create_server(url, services=services), mode="legacy") as agent:
                result = await agent.call_tool("project_create", {"name": "M31"}, raise_on_error=False)
                assert result.is_error and "PROJECT_CREATE_UNCONFIRMED" in result.content[0].text
            rows = (await request(client, "GET", "/catalog/projects", 200))["items"]
            assert [row["name"] for row in rows] == ["M31"]
    asyncio.run(exercise())


def test_project_removal_keeps_library_records_and_files(tmp_path):
    from tests.integration.test_photography_library import import_items, library_client, request

    source = tmp_path / "result.fit"
    source.write_bytes(b"original")
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={
                "kind": "image_result", "name": "Result", "asset_type": "image_result",
            })
            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            before, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            managed = Path(storage.assets.resolve_asset(before["id"]))
            assert managed != source and managed.read_bytes() == b"original"
            async with Client(create_server(url, services=services), mode="legacy") as agent:
                await agent.call_tool("project_create", {"name": "M31"})
                await agent.call_tool("project_create_folders", {"project_name": "M31", "paths": ["/Raw"]})
                added = await agent.call_tool("project_add_assets", {
                    "project_name": "M31", "folder_path": "/Raw", "assets": [{"name": "Result"}],
                })
                assert added.data["items"][0]["path"] == "/Raw/Result"
                refused = await agent.call_tool("project_remove_node", {"project_name": "M31", "path": "/Raw"},
                                                raise_on_error=False)
                assert refused.is_error and "CONFIRMATION_REQUIRED" in refused.content[0].text
                preview = (await agent.call_tool("project_impact", {"project_name": "M31"})).data
                assert preview["affected_references"] == 1 and preview["affected_folders"] == 1
                removed = (await agent.call_tool("project_delete", {
                    "project_name": "M31", "confirmation": preview["confirmation"], "confirmed": True})).data
                assert removed["status"] == "removed" and removed["affected_references"] == 1
                assert (await agent.call_tool("project_list", {})).data["items"] == []
                assert (await agent.call_tool("library_get", {"name": "Result"})).data["name"] == "Result"
            rows = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            assert [row["name"] for row in rows] == ["Result"]
            assert rows[0]["id"] == before["id"] and managed.read_bytes() == b"original"
            assert source.read_bytes() == b"original"
    asyncio.run(exercise())


@pytest.mark.parametrize("tool", ["library_bind_calibration", "library_unbind_calibration"])
def test_calibration_changes_pin_all_lookups_and_write(tmp_path, monkeypatch, tool):
    from tests.integration.test_photography_library import capture_equipment, import_items, library_client, request

    source = tmp_path / "lights" / "frame.fit"
    source.parent.mkdir()
    source.write_bytes(b"original")
    master_source = tmp_path / "dark.fit"
    master_source.write_bytes(b"master")
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, train_id = await capture_equipment(client)
            receipt = await import_items(client, sources=[str(source.parent)], catalog={
                "kind": "subframe_collection", "name": "Lights", "frame_type": "light", "equipment_train_id": train_id,
            })
            await import_items(client, sources=[str(master_source)], catalog={
                "kind": "calibration_master", "name": "Dark", "master_type": "dark", "camera_id": camera_id,
            })
            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            seen = []
            async def reject_write(instance_id, body):
                seen.append(("write", instance_id))
                raise ToolError("TARGET_INSTANCE_MISMATCH: selected instance changed")
            monkeypatch.setattr(services.library, "bind_calibration_by_name", reject_write)
            monkeypatch.setattr(services.library, "batch_calibration", reject_write)
            args = {"collection_name": "Lights", **({"master_names": ["Dark"]} if tool == "library_bind_calibration" else {"master_name": "Dark"})}
            async with Client(create_server(url, services=services), mode="legacy") as agent:
                result = await agent.call_tool(tool, args, raise_on_error=False)
                assert result.is_error and "TARGET_INSTANCE_MISMATCH" in result.content[0].text
            assert [step for step, _ in seen] == ["write"]
            assert all(identity == storage.workspaces.instance_id for _, identity in seen)
            bindings = await request(client, "GET", f"/catalog/subframe_collection/{receipt['collection_id']}/bindings", 200)
            assert bindings["items"] == []
            assert source.read_bytes() == b"original"
    asyncio.run(exercise())


def test_import_failure_limit_matches_mcp_completed_receipt():
    from astrophoto.assets.imports.service import AssetImportService, COUNTS
    from astrophoto.mcp.api.library import models

    service = object.__new__(AssetImportService)
    service.ops = SimpleNamespace(advance=lambda *_args, **_kwargs: None)
    receipt = {**COUNTS, "processed": 0, "total": 102, "errors": []}
    for _ in range(101):
        receipt = service._record("operation", receipt, "failed", StorageError("SOURCE_NOT_FOUND"))
    receipt = service._record("operation", receipt, "copied")
    assert receipt["failed"] == 101 and len(receipt["errors"]) == 100
    operation = "12345678-1234-4123-8123-123456789abc"
    status = models.ImportStatus.model_validate({
        "operation_id": operation, "phase": "completed", "status": "partial", "receipt": receipt})
    assert status.receipt.failed == 101 and len(status.receipt.errors) == 100
    assert status.receipt.errors[0].reason_code == "source_file_not_found"


def test_name_tools_import_append_and_calibration(tmp_path, monkeypatch):
    lights_folder = tmp_path / 'lights'
    dark_folder = tmp_path / 'darks'
    lights_folder.mkdir()
    dark_folder.mkdir()
    first_light = lights_folder / 'one.fit'
    second_light = lights_folder / 'two.fit'
    third_light = tmp_path / 'three.fit'
    dark_frame = dark_folder / 'dark.fit'
    other_dark = tmp_path / 'dark2.fit'
    final_image = tmp_path / 'final.fit'
    for path in (first_light, dark_frame, other_dark, final_image):
        path.write_bytes(b'fixture')

    def collection_sources(folder, *files):
        return [str(file) for file in files]

    root = tmp_path / 'data'
    runtime = bootstrap(lambda: True, AppConfig('ComfyUI_AstroPhoto', '0.0.1', root))
    initialize_storage_runtime(runtime)
    runtime.trusted_local = True
    assert runtime.storage is not None, runtime.storage_error
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)

    async def exercise():
        async with TestClient(TestServer(app)) as browser, Client(
            create_server(f'http://127.0.0.1:{browser.server.port}',
                          services=HostServices(runtime, f'http://127.0.0.1:{browser.server.port}')), mode='legacy'
        ) as agent:
            async def call(tool, **args):
                return (await agent.call_tool(tool, args)).data

            async def finish(result, expected='completed'):
                assert result['task'].startswith('v1.')
                with anyio.fail_after(15):
                    while True:
                        state = await call('library_import_status', task=result['task'])
                        if state['status'] in ('completed', 'partial', 'failed', 'cancelled'):
                            break
                        await asyncio.sleep(.025)
                assert state['status'] == expected, state
                return state

            tools = (await agent.call_tool('list_category_tools', {'category': 'library'})).data['tools']
            names = {tool['name'] for tool in tools}
            assert {'library_get', 'library_add_subframes', 'library_find_calibration', 'library_bind_calibration'} <= names
            assert 'calibration_bind' not in names
            assert set(next(tool for tool in tools if tool['name'] == 'library_get')['inputSchema']['properties']) == {'name'}
            from tests.integration.test_photography_library import capture_equipment
            await capture_equipment(browser)
            started = await call('library_import', asset_type='subframe_collection', name='Lights',
                                 equipment={'equipment_group': 'Capture test group'},
                                 source_paths=collection_sources(lights_folder, first_light), frame_type='light', capture={'gain': 100})
            await finish(started)
            second_light.write_bytes(b'fixture')
            added = await finish(await call('library_add_subframes', collection_name='Lights',
                                            source_paths=collection_sources(lights_folder, second_light)),
                                 'completed')
            assert added['skipped'] == 0
            group = await call('library_get', name='Lights')
            assert group['subframe_count'] == 2 and group['capture']['gain'] == 100 and 'reference' not in group
            assert len((await call('library_list_subframes', collection_name='Lights'))['items']) == 2
            third_light.write_bytes(b'fixture')
            partial = await finish(await call('library_add_subframes', collection_name='Lights',
                                              source_paths=collection_sources(lights_folder, second_light, third_light)), 'partial')
            assert partial['failed'] == 1 and partial['errors'][0]['code'] == 'OBJECT_CONFLICT'
            assert (await call('library_get', name='Lights'))['subframe_count'] == 3
            listed = await call('library_list_subframes', collection_name='Lights')
            second = next(item for item in listed['items'] if item['file_name'] == 'two.fit')
            await call('library_remove_subframe', collection_name='Lights', file_name='two.fit')
            assert second_light.exists()
            assert not Path(second['file_path']).exists()
            restored = await finish(await call('library_add_subframes', collection_name='Lights',
                                               source_paths=collection_sources(lights_folder, second_light)),
                                    'completed')
            assert restored['skipped'] == 0
            assert (await call('library_get', name='Lights'))['subframe_count'] == 3
            await finish(await call('library_import', asset_type='master_frame', name='Dark',
                                    source_paths=[str(dark_frame)], master_type='dark', equipment={'camera': 'Capture test camera'}, capture={'gain': 200}))
            await finish(await call('library_import', asset_type='master_frame', name='Dark2',
                                    source_paths=[str(other_dark)], master_type='dark', equipment={'camera': 'Capture test camera'}, capture={'gain': 100}))
            candidates = await call('library_find_calibration', collection_name='Lights')
            assert next(item for item in candidates['items'] if item['name'] == 'Dark')['status'] == 'difference'
            preview = await call('library_bind_calibration', collection_name='Lights', master_names=['Dark'])
            assert preview['status'] == 'preview' and preview['confirmation']
            bound = await call('library_bind_calibration', collection_name='Lights', master_names=['Dark'],
                               confirmation=preview['confirmation'], confirmed=True)
            assert bound['status'] == 'submitted'
            preview = await call('library_unbind_calibration', collection_name='Lights', master_name='Dark')
            assert preview['status'] == 'preview' and preview['confirmation']
            unbound = await call('library_unbind_calibration', collection_name='Lights', master_name='Dark',
                                 confirmation=preview['confirmation'], confirmed=True)
            assert unbound['status'] == 'submitted'
            updated_group = await call('library_update', name='Lights', frame_type='light', capture={'offset': 0})
            assert updated_group['capture']['offset'] == 0
            await call('library_update', name='Lights', frame_type='dark')
            assert (await call('library_get', name='Lights'))['frame_type'] == 'dark'
            await call('library_update', name='Dark', notes='Corrected')
            assert (await call('library_get', name='Dark'))['notes'] == 'Corrected'
            await call('library_update', name='Dark', capture={'gain': 0})
            dark = await call('library_get', name='Dark')
            assert dark['notes'] == 'Corrected' and dark['capture']['gain'] == 0
            cleared = await call('library_update', name='Dark', notes=None, capture={'gain': None})
            assert set(cleared['updated_fields']) == {'notes', 'gain'}
            assert set(cleared['cleared_fields']) == {'notes', 'gain'}
            dark = await call('library_get', name='Dark')
            assert dark.get('notes') is None and dark['capture']['gain'] is None
            assert [item['name'] for item in (await call('library_list', sort_by='name_asc'))['items']] == ['Dark', 'Dark2', 'Lights']
            assert [item['name'] for item in (await call('library_list', sort_by='created_desc'))['items']] == ['Dark2', 'Dark', 'Lights']
            await call('project_create', name='M31', notes='original')
            updated = await call('project_update', project_name='M31', new_name='M31')
            assert updated['notes'] == 'original'
            updated = await call('project_update', project_name='M31', notes='changed')
            assert updated['notes'] == 'changed'
            updated = await call('project_update', project_name='M31', notes=None)
            assert updated['notes'] is None
            await call('project_create_folders', project_name='M31', paths=['/Raw/L', '/Raw/R', '/Integrate'])
            await call('project_add_assets', project_name='M31', folder_path='/Raw/L',
                       assets=[{'name': 'Lights', 'alias': 'Light frames'}, {'name': 'Dark'}])
            assert {item['asset_name'] for item in (await call('project_get', project_name='M31', path='/Raw/L'))['items']} == {'Lights', 'Dark'}
            detail = await call('project_get', project_name='M31', path='/Raw/L/Dark')
            assert detail['asset']['name'] == 'Dark' and 'reference' not in detail['asset']
            paths_seen, cursor = [], None
            while True:
                page = (await call('project_get', project_name='M31', recursive=True, limit=1)
                        if cursor is None else await call('project_get', project_name='M31', continue_with=cursor))
                paths_seen.extend(item['path'] for item in page['items'])
                cursor = page['continue_with']
                if cursor is None:
                    break
            assert paths_seen == ['/Integrate', '/Raw', '/Raw/L', '/Raw/L/Dark', '/Raw/L/Light frames', '/Raw/R']
            first = await call('project_get', project_name='M31', recursive=True, limit=1)
            invalid_cursor = await agent.call_tool('project_get', {'project_name': 'M31', 'path': '/Raw',
                                                   'recursive': True, 'limit': 1, 'continue_with': first['continue_with']},
                                                   raise_on_error=False)
            assert invalid_cursor.is_error
            collision = await agent.call_tool('project_create_folders', {'project_name': 'M31',
                                              'paths': ['/New', '/Raw/L/Dark/Sub']}, raise_on_error=False)
            assert collision.is_error
            assert '/New' not in [item['path'] for item in (await call('project_get', project_name='M31'))['items']]
            duplicate = await agent.call_tool('project_add_assets', {'project_name': 'M31', 'folder_path': '/Raw/R',
                                            'assets': [{'name': 'Dark2'}, {'name': 'Dark2'}]}, raise_on_error=False)
            assert duplicate.is_error
            assert (await call('project_get', project_name='M31', path='/Raw/R'))['items'] == []
            await call('project_update_node', project_name='M31', path='/Raw/L/Light frames', new_parent_path='/Raw/R')
            assert (await call('project_get', project_name='M31', path='/Raw/R'))['items'][0]['asset_name'] == 'Lights'
            preview = await call('project_impact', project_name='M31', path='/Raw/R')
            assert preview['affected_references'] == 1
            await call('project_create_folders', project_name='M31', paths=['/Raw/R/Added after preview'])
            with pytest.raises(ToolError, match='REVISION_CONFLICT'):
                await call('project_remove_node', project_name='M31', path='/Raw/R',
                           confirmation=preview['confirmation'], confirmed=True)
            preview = await call('project_impact', project_name='M31', path='/Raw/R')
            removed = await call('project_remove_node', project_name='M31', path='/Raw/R',
                                 confirmation=preview['confirmation'], confirmed=True)
            assert removed['affected_folders'] == 1 and removed['affected_references'] == 1
            assert (await call('library_get', name='Lights'))['name'] == 'Lights'
            preview = await call('project_impact', project_name='M31')
            token = preview.pop('confirmation')
            assert preview == {'project_name': 'M31', 'path': '/', 'affected_references': 1, 'affected_folders': 3}
            await call('project_delete', project_name='M31', confirmation=token, confirmed=True)
            assert (await call('project_list'))['items'] == []
            assert first_light.exists() and (await call('library_get', name='Dark'))['name'] == 'Dark'
            await finish(await call('library_import', asset_type='subframe_collection', name='Dark source',
                                    source_paths=collection_sources(dark_folder, dark_frame), frame_type='dark', equipment={'camera': 'Capture test camera'}, capture={'binning': '2'}))
            await finish(await call('library_import', asset_type='master_frame', name='Explicit unknown',
                                   source_paths=[str(dark_frame)], master_type='dark', equipment={'camera': 'Capture test camera'},
                                   capture={'binning': None}))
            assert (await call('library_get', name='Explicit unknown'))['capture']['binning'] is None
            await finish(await call('library_import', asset_type='master_frame', name='Explicit value',
                                   source_paths=[str(dark_frame)], master_type='dark', equipment={'camera': 'Capture test camera'},
                                   capture={'binning': '3'}))
            assert (await call('library_get', name='Explicit value'))['capture']['binning'] == '3'
            frame, = (await call('library_list_subframes', collection_name='Dark source'))['items']
            await call('library_remove_subframe', collection_name='Dark source', file_path=frame['file_path'])
            assert (await call('library_get', name='Dark source'))['subframe_count'] == 0
            assert not Path(frame['file_path']).exists()
            assert dark_frame.read_bytes() == b'fixture'
            await call('library_update', name='Dark source', new_name='Renamed dark')
            await finish(await call('library_add_subframes', collection_name='Renamed dark',
                                    source_paths=collection_sources(dark_folder, other_dark)))
            assert (await call('library_get', name='Renamed dark'))['subframe_count'] == 1
            headers = {'X-AstroPhoto-Local': '1', 'Sec-Fetch-Site': 'same-origin'}
            response = await browser.post('/astrophoto/v1/equipment', headers=headers,
                                          json={'equipment_type': 'filter', 'name': 'L filter', 'product_name': 'L'})
            assert response.status == 201
            filter_id = (await response.json())['id']
            response = await browser.post('/astrophoto/v1/optical-trains', headers=headers,
                                          json={'name': 'Test train', 'filter_ids': [filter_id]})
            assert response.status == 201
            final_import = await finish(await call('library_import', asset_type='image_result', name='Final', source_paths=[str(final_image)],
                                   equipment={'equipment_group': 'Test train', 'filter_name': 'L filter'}))
            final = await call('library_get', name='Final')
            assert final_import['asset']['asset_type'] == final['asset_type'] == 'image_result'
            assert final['equipment_group'] == 'Test train' and final['filter_name'] == 'L filter'
            response = await browser.post('/astrophoto/v1/optical-trains', headers=headers,
                                          json={'name': 'Concurrent train'})
            assert response.status == 201
            concurrent_train = (await response.json())['id']
            response = await browser.get('/astrophoto/v1/catalog/image_result', headers=headers)
            assert response.status == 200
            final_id = next(item['id'] for item in (await response.json())['items'] if item['name'] == 'Final')
            response = await browser.patch('/astrophoto/v1/catalog/image_result/' + final_id, headers=headers,
                                           json={'equipment_train_id': concurrent_train})
            assert response.status == 200
            await call('library_update', name='Final', equipment={'filter_state': 'none'})
            final = await call('library_get', name='Final')
            assert final['equipment_group'] == 'Concurrent train' and final['filter_state'] == 'none'
            with pytest.raises(ToolError, match='INVALID_LIBRARY_REFERENCE'):
                await call('library_update', name='Final', notes='Must roll back', equipment={'filter_name': 'L filter'})
            final = await call('library_get', name='Final')
            assert final.get('notes') is None and final['filter_state'] == 'none'
            final = await call('library_update', name='Final',
                               equipment={'equipment_group': 'Test train', 'filter_name': 'L filter'})
            assert final['equipment_group'] == 'Test train' and final['filter_name'] == 'L filter'
            final = await call('library_update', name='Final', equipment=None)
            assert final.get('equipment_group') is None and final['filter_state'] == 'unknown'
            return started['task']
    try:
        task = asyncio.run(exercise())
    finally:
        runtime.storage.close()
    restarted = bootstrap(lambda: True, AppConfig('ComfyUI_AstroPhoto', '0.0.1', root))
    initialize_storage_runtime(restarted)
    restarted.trusted_local = True

    async def verify_after_restart():
        url = 'http://127.0.0.1:8188'
        services = HostServices(restarted, url)
        async with Client(create_server(url, services=services)) as agent:
            result = (await agent.call_tool('library_import_status', {'task': task})).data
            assert result['status'] == 'completed' and result['asset']['name'] == 'Lights'
            assert result['task'] == task
    try:
        asyncio.run(verify_after_restart())
    finally:
        restarted.storage.close()


@pytest.mark.parametrize("tool,method,args,code", [
    ("project_create", "save_project", {"name": "Second", "notes": "requested"}, "CREATE"),
    ("project_update", "save_project", {"notes": "updated"}, "UPDATE"),
    ("project_create_folders", "add_folders", {"paths": ["/New"]}, "FOLDERS"),
    ("project_add_assets", "add_references", {"folder_path": "/", "assets": [{"name": "Result"}]}, "REFERENCES"),
    ("project_update_node", "save_node", {"path": "/Raw", "new_name": "New"}, "NODE_UPDATE"),
    ("project_remove_node", "remove", {"path": "/Raw"}, "REMOVE"),
    ("project_delete", "remove", {}, "REMOVE"),
])
def test_project_commit_with_inconsistent_receipt(tmp_path, monkeypatch, tool, method, args, code):
    from astrophoto.assets.projects import service
    from tests.integration.test_photography_library import import_items, library_client, request

    calls = []
    original = getattr(service, method)

    def corrupt(*values, **options):
        calls.append(method)
        result = original(*values, **options)
        other = "11111111-1111-4111-8111-111111111111"
        if method == "save_project":
            return {**result, "notes": "wrong"}
        if method == "remove":
            return {**result, "impact_token": "wrong"}
        if method == "save_node":
            return {**result, "project_id": other}
        return {"items": [{**row, "project_id": other} for row in result["items"]]}

    async def run():
        async with library_client(tmp_path) as (client, storage):
            if method == "add_references":
                source = tmp_path / "result.fit"
                source.write_bytes(b"original")
                await import_items(client, sources=[str(source)], catalog={
                    "kind": "image_result", "name": "Result", "asset_type": "image_result"})
            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            transport = httpx.MockTransport(lambda req: pytest.fail(f"unexpected HTTP: {req.url.path}"))
            async with Client(create_server(url, services=services, transport=transport), mode="legacy") as agent:
                await agent.call_tool("project_create", {"name": "P"})
                await agent.call_tool("project_create_folders", {"project_name": "P", "paths": ["/Raw"]})
                params = dict(args) if tool == "project_create" else {"project_name": "P", **args}
                if method == "remove":
                    impact = await agent.call_tool("project_impact", params)
                    params.update(confirmation=impact.data["confirmation"], confirmed=True)
                monkeypatch.setattr(service, method, corrupt)
                result = await agent.call_tool(tool, params, raise_on_error=False)
                assert result.is_error and result.content[0].text.startswith(f"PROJECT_{code}_UNCONFIRMED:")
                assert calls == [method]
            rows = (await request(client, "GET", "/catalog/projects", 200))["items"]
            if tool == "project_delete":
                assert rows == []
            elif tool == "project_create":
                assert [row["notes"] for row in rows if row["name"] == "Second"] == ["requested"]
            elif tool == "project_update":
                assert rows[0]["notes"] == "updated" and rows[0]["revision"] == 2
            else:
                tree = await request(client, "GET", "/catalog/projects/" + rows[0]["id"], 200)
                expected = {"add_folders": ["New", "Raw"], "add_references": ["Raw", "Result"],
                            "save_node": ["New"], "remove": []}
                assert sorted(row["name"] for row in tree["items"]) == expected[method]

    asyncio.run(run())
