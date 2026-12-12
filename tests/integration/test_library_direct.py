"""The migrated library tools keep the HTTP contracts while calling the business services directly."""

import asyncio
from threading import Event
from contextlib import asynccontextmanager
from unittest.mock import patch

import httpx

import pytest
from fastmcp import Client

from astrophoto import change_log
from astrophoto.assets.catalog import service as catalog
from astrophoto.assets.library import named
from astrophoto.core.errors import StorageError, WriteUnconfirmed, commit_started
from astrophoto.host.services import HostServices
from astrophoto.mcp.server import create_server
from tests.integration.test_photography_library import capture_equipment, import_items, library_client, request

READS = ("list_assets", "resolve", "list_subframes", "inspect_folder")


def correlated(payload):
    """Drop the correlation the HTTP response adds and a direct call does not."""
    return {key: value for key, value in payload.items() if key != "request_id"}


def plain(payload):
    """Also drop the revision and timestamp a second write advances independently."""
    result = correlated(payload)
    resource = result.get("resource")
    if isinstance(resource, dict):
        result["resource"] = {key: (None if key in {"revision", "updated_at_utc"} else value)
                              for key, value in resource.items()}
    return result


def bound(client, storage):
    """Return the shared services and the MCP server bound to the same runtime."""
    url = f"http://127.0.0.1:{client.server.port}"
    services = HostServices(storage.host_runtime, url)
    return services, create_server(url, services=services)


async def sample(client, tmp_path):
    """Create one camera, one collection with a frame and one calibration master."""
    camera_id, train_id = await capture_equipment(client)
    lights = tmp_path / "lights"
    lights.mkdir()
    (lights / "light.fit").write_bytes(b"light")
    dark = tmp_path / "dark.fit"
    dark.write_bytes(b"dark")
    await import_items(client, sources=[str(lights)], catalog={
        "kind": "subframe_collection", "name": "Lights", "frame_type": "light", "equipment_train_id": train_id})
    await import_items(client, sources=[str(dark)], catalog={
        "kind": "calibration_master", "name": "Dark", "master_type": "dark", "camera_id": camera_id})
    return lights, camera_id


@asynccontextmanager
async def live_tools(root):
    async with library_client(root) as (client, storage):
        await sample(client, root)
        services, _ = bound(client, storage)
        requests, events = [], []

        def deny(request):
            requests.append(request.url.path)
            raise AssertionError("unexpected HTTP")

        url = f"http://127.0.0.1:{client.server.port}"
        server = create_server(url, services=services, transport=httpx.MockTransport(deny), event_sink=events.append)
        async with Client(server) as agent:
            async def call(tool, expected=None, **args):
                result = await agent.call_tool("call_tool", {"name": "library_" + tool, "arguments": args},
                                               raise_on_error=False)
                if expected is None:
                    assert not result.is_error, result.content
                    return result.data
                assert result.is_error and expected in result.content[0].text, result.content
                return result.content[0].text

            yield call, events, services, client
        assert requests == []


def test_all_direct_calls_and_partial_batch(tmp_path):
    async def exercise():
        async with live_tools(tmp_path) as (call, events, _, client):
            first = await call("list", limit=1)
            assert (await call("list", continue_with=first["continue_with"]))["returned"] == 1
            assert (await call("inspect_folder", folder_path=str(tmp_path / "lights")))["total"] == 1
            assert (await call("list_subframes", collection_name="Lights"))["total"] == 1
            assert (await call("find_calibration", collection_name="Lights"))["total"] == 1
            assert (await call("find_import_calibration", frame_type="light",
                               equipment={"camera": "Capture test camera"}))["total"] == 1
            await request(client, "POST", "/library/named/update", 422, {"name": "Lights", "patch": {"gain": True}})
            for invalid in (True, "1"):
                await call("update", "gain", name="Lights", capture={"gain": invalid})
            assert (await call("get", name="Lights"))["capture"]["gain"] is None
            assert (await call("update", name="Lights", capture={"gain": 2}))["capture"]["gain"] == 2

            async def submit(tool, **args):
                preview = await call(tool, **args)
                result = await call(tool, **args, confirmation=preview["confirmation"], confirmed=True)
                assert result["status"] == "submitted"
                return result

            await submit("bind_calibration", collection_name="Lights", master_names=["Dark"])
            await submit("unbind_calibration", collection_name="Lights", master_name="Dark")
            for names, outcome in [(["Lights", "Missing"], "partial"), (["Missing"], "failed")]:
                receipt = await submit("batch_calibration", collection_names=names, master_name="Dark", action="bind")
                assert receipt["items"][-1]["error"] == "LIBRARY_RECORD_NOT_FOUND"
                logged = [e for e in events if e["attrs"].get("tool_name") == "library_batch_calibration"]
                assert logged[-1]["outcome"] == outcome
                assert logged[-1]["reason_code"] == "receipt_items_failed"
            assert (await call("get", name="Lights"))["calibration_masters"][0]["name"] == "Dark"
            for selector, tool, args in [
                ({"name": "Lights", "file_name": "light.fit"}, "remove_subframe",
                 {"collection_name": "Lights", "file_name": "light.fit"}),
                ({"name": "Dark"}, "remove", {"name": "Dark"}),
            ]:
                p = await call("deletion_impact", **selector)
                assert (await call(tool, **args, confirmation=p["confirmation"], confirmed=True))["removed"]

    asyncio.run(exercise())


def test_write_receipt_faults_and_empty_cursor(tmp_path):
    async def exercise():
        async with live_tools(tmp_path) as (call, events, _, client):
            with patch.object(catalog, "list_resources", return_value={"items": [], "total": 7, "next": ""}):
                await call("list", "INVALID_RESPONSE")
            original = named.update

            def broken(*args):
                result = original(*args)
                result["resource"]["revision"] = 0
                return result

            with patch.object(named, "update", side_effect=broken) as update:
                message = await call("update", "UPDATE_UNCONFIRMED", name="Lights", new_name="NewLights")
                assert "NewLights" in message and "name='Lights'" in message
                assert update.call_count == 1
            assert (await call("get", name="NewLights"))["name"] == "NewLights"

            for tool, owner, method, args in [
                ("bind_calibration", catalog, "named_binding", dict(collection_name="NewLights", master_names=["Dark"])),
                ("batch_calibration", catalog, "batch_bindings",
                 dict(collection_names=["NewLights"], master_name="Dark", action="unbind")),
            ]:
                preview = await call(tool, **args)
                real = getattr(owner, method)

                def mismatch(*values, **kwargs):
                    result = real(*values, **kwargs)
                    if method == "named_binding":
                        result["items"] = []
                    else:
                        result["items"][0]["collection_id"] = "00000000-0000-4000-8000-000000000000"
                    return result

                with patch.object(owner, method, side_effect=mismatch) as write:
                    text = await call(tool, "CALIBRATION_UNCONFIRMED", **args,
                                      confirmation=preview["confirmation"], confirmed=True)
                    assert "library_get" in text and write.call_count == 1
                linked = (await call("get", name="NewLights"))["calibration_masters"]
                assert bool(linked) == (tool == "bind_calibration")

            remove = named.delete

            def bad_id(*args):
                return {**remove(*args), "id": "00000000-0000-4000-8000-000000000000"}

            p = await call("deletion_impact", name="NewLights", file_name="light.fit")
            with patch.object(named, "delete", side_effect=bad_id):
                await call("remove_subframe", "DELETION_UNCONFIRMED", collection_name="NewLights",
                           file_name="light.fit", confirmation=p["confirmation"], confirmed=True)
            assert (await call("list_subframes", collection_name="NewLights"))["total"] == 0
            assert sum(e["outcome"] == "unconfirmed" for e in events) >= 4

    asyncio.run(exercise())


def test_replacement_library_and_post_commit_recovery(tmp_path):
    async def exercise():
        async with live_tools(tmp_path / "a") as (call, _, services, client), live_tools(tmp_path / "b") as other:
            page = await call("list", limit=1)
            preview = await call("deletion_impact", name="Lights")
            with patch.object(services, "_runtime", other[2]._runtime):
                await call("list", "CONTINUATION_EXPIRED", continue_with=page["continue_with"])
                await call("remove", "CONFIRMATION_EXPIRED", name="Lights",
                           confirmation=preview["confirmation"], confirmed=True)
                assert (await call("get", name="Lights"))["name"] == "Lights"
            publish = change_log.publish

            def fail_after(session):
                if commit_started.get():
                    raise StorageError("RECOVERY_REQUIRED", details={"path": "private-secret"})
                publish(session)

            with patch.object(change_log, "publish", side_effect=fail_after):
                message = await call("remove", "RECOVERY_REQUIRED", name="Lights",
                                     confirmation=preview["confirmation"], confirmed=True)
                assert "catalog_state=unconfirmed" in message and "private-secret" not in message
                assert preview["asset_ids"][0] in message

    asyncio.run(exercise())


def test_reads_match_the_http_projection(tmp_path):
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            lights, _camera = await sample(client, tmp_path)
            services, _ = bound(client, storage)
            instance = storage.workspaces.instance_id
            direct = await services.library.list_assets(instance, {"limit": "50", "sort": "name_asc"})
            over_http = correlated(await request(client, "GET", "/catalog/assets?limit=50&sort=name_asc", 200))
            assert direct == over_http
            assert [item["name"] for item in direct["items"]] == ["Dark", "Lights"]
            direct = await services.library.resolve(instance, {"name": "Lights"})
            over_http = correlated(await request(client, "POST", "/library/resolve", 200, {"name": "Lights"}))
            assert direct == over_http
            direct = await services.library.list_subframes(instance, {"name": "Lights"})
            over_http = correlated(await request(client, "POST", "/library/named/subframes", 200, {"name": "Lights"}))
            assert direct == over_http
            direct = await services.library.inspect_folder(instance, {"path": str(lights)}, {"limit": "100"})
            over_http = correlated(await request(client, "POST", "/catalog/source-folder?limit=100", 200,
                                             {"path": str(lights)}))
            assert direct == over_http
            assert direct["items"] == ["light.fit"]

    asyncio.run(exercise())


def test_calibration_queries_match_the_http_projection(tmp_path):
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await sample(client, tmp_path)
            services, _ = bound(client, storage)
            instance = storage.workspaces.instance_id
            direct = await services.library.calibration_candidates(instance, {"collection_name": "Lights", "limit": "50"})
            over_http = correlated(await request(client, "GET", "/catalog/calibration_master?collection_name=Lights&limit=50", 200))
            assert direct == over_http
            body = {"frame_type": "light", "selected_master_names": ["Dark"],
                    "camera": "Capture test camera"}
            direct = await services.library.import_candidates(instance, dict(body), {"limit": "50"})
            over_http = correlated(await request(client, "POST", "/catalog/calibration-candidates?limit=50", 200, dict(body)))
            assert direct == over_http
            assert [item["name"] for item in direct["items"]] == ["Dark"]

    asyncio.run(exercise())


def test_writes_match_the_http_receipts(tmp_path):
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await sample(client, tmp_path)
            services, _ = bound(client, storage)
            instance = storage.workspaces.instance_id
            body = {"name": "Dark", "patch": {"notes": "direct"}}
            before = (await services.library.resolve(instance, {"name": "Dark"}))["resource"]
            direct = await services.library.update_asset(instance, body)
            assert direct["resource"]["notes"] == "direct"
            assert direct["resource"]["revision"] == before["revision"] + 1
            restored = await request(client, "POST", "/library/named/update", 200,
                                     {"name": "Dark", "patch": {"notes": before["notes"]}})
            assert restored["resource"]["notes"] == before["notes"]
            over_http = await request(client, "POST", "/library/named/update", 200, body)
            assert over_http["resource"]["revision"] == restored["resource"]["revision"] + 1
            assert plain(direct) == plain(over_http)
            assert direct["updated_fields"] == ["notes"] and direct["cleared_fields"] == []
            direct = await services.library.bind_calibration_by_name(instance, {
                "collection_name": "Lights", "master_names": ["Dark"], "preview": True})
            over_http = plain(await request(client, "POST", "/catalog/calibration-bindings/named", 200, {
                "collection_name": "Lights", "master_names": ["Dark"], "preview": True}))
            assert plain(direct) == over_http
            direct = await services.library.batch_calibration(instance, {
                "collection_names": ["Lights"], "master_name": "Dark", "action": "bind", "preview": True})
            over_http = plain(await request(client, "POST", "/catalog/calibration-bindings/batch", 200, {
                "collection_names": ["Lights"], "master_name": "Dark", "action": "bind", "preview": True}))
            assert plain(direct) == over_http
            assert direct["items"][0]["comparison"]["name"] == "Dark"

    asyncio.run(exercise())


def test_deletion_matches_the_http_receipt(tmp_path):
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            second = tmp_path / "dark2.fit"
            second.write_bytes(b"dark2")
            _lights, camera_id = await sample(client, tmp_path)
            await import_items(client, sources=[str(second)], catalog={
                "kind": "calibration_master", "name": "Dark 2", "master_type": "dark", "camera_id": camera_id})
            services, _ = bound(client, storage)
            instance = storage.workspaces.instance_id
            direct = await services.library.deletion_impact(instance, {"name": "Dark"})
            over_http = correlated(await request(client, "POST", "/library/named/deletion-impact", 200, {"name": "Dark"}))
            assert direct == over_http
            assert direct["impact_revision"] and direct["files"]
            direct_delete = await services.library.delete_named(instance, {
                "name": "Dark", "impact_revision": direct["impact_revision"]})
            over_http_delete = await request(client, "POST", "/library/named/delete", 200, {
                "name": "Dark 2", "impact_revision": (
                    await request(client, "POST", "/library/named/deletion-impact", 200,
                                  {"name": "Dark 2"}))["impact_revision"]})
            assert direct_delete["deleted"] is True and over_http_delete["deleted"] is True
            assert direct_delete["removed_associations"] == over_http_delete["removed_associations"]
            assert direct_delete["cleanup_pending"] is False
            assert (await request(client, "POST", "/library/resolve", 404, {"name": "Dark"}))["error"]["code"] == (
                "LIBRARY_RECORD_NOT_FOUND")

    asyncio.run(exercise())


def test_direct_errors_keep_the_domain_code_and_stage(tmp_path):
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await sample(client, tmp_path)
            services, _ = bound(client, storage)
            instance = storage.workspaces.instance_id
            with pytest.raises(StorageError) as missing:
                await services.library.resolve(instance, {"name": "Missing"})
            assert missing.value.code == "LIBRARY_RECORD_NOT_FOUND"
            assert (missing.value.diagnostic.stage,
                    missing.value.diagnostic.reason_code) == ("validate_input", "validate_input")
            with pytest.raises(StorageError) as wrong_type:
                await services.library.resolve(instance, {"name": "Dark", "asset_type": "video"})
            assert wrong_type.value.code == "INVALID_ASSET_TYPE"
            with pytest.raises(StorageError) as other_instance:
                await services.library.list_assets("11111111-1111-4111-8111-111111111111", {})
            assert other_instance.value.code == "TARGET_INSTANCE_MISMATCH"
            assert (other_instance.value.diagnostic.stage,
                    other_instance.value.diagnostic.reason_code) == ("check_instance", "workspace_identity_mismatch")
            with pytest.raises(StorageError) as invalid:
                await services.library.list_assets(instance, {"limit": "0"})
            assert invalid.value.code == "INVALID_REQUEST"
            assert invalid.value.details == {"location": "query", "validation_type": "greater_than_equal",
                                             "field": "limit"}
            side_effect = await request(client, "POST", "/library/resolve", 200, {"name": "Lights"})
            assert side_effect["resource"]["name"] == "Lights"

    asyncio.run(exercise())


def test_mcp_reports_an_unconfirmed_deletion_without_retrying(tmp_path, monkeypatch):
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await sample(client, tmp_path)
            services, server = bound(client, storage)
            instance = storage.workspaces.instance_id

            attempts = []

            async def lose_receipt(instance_id, request_body):
                attempts.append(instance_id)
                raise WriteUnconfirmed("WRITE_UNCONFIRMED")

            monkeypatch.setattr(services.library, "delete_named", lose_receipt)
            async with Client(server, mode="legacy") as agent:
                preview = (await agent.call_tool("library_deletion_impact", {"name": "Lights"})).data
                result = await agent.call_tool("library_remove", {
                    "name": "Lights", "confirmation": preview["confirmation"], "confirmed": True,
                }, raise_on_error=False)
                assert result.is_error and result.content[0].text.startswith("DELETION_UNCONFIRMED:")
                assert "library_get(name='Lights')" in result.content[0].text
                assert (await agent.call_tool("library_get", {"name": "Lights"})).data["name"] == "Lights"
            assert attempts == [instance]

    asyncio.run(exercise())


def test_cancelled_waiter_keeps_the_lease_until_the_query_finishes(tmp_path, monkeypatch):
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await sample(client, tmp_path)
            services, _ = bound(client, storage)
            host = storage.host_runtime
            instance = storage.workspaces.instance_id
            entered, release = Event(), Event()

            def pause_read(runtime, kind, filters):
                entered.set()
                assert release.wait(10), "the test did not resume the catalog read"
                with runtime.db.session(transaction="read") as session:
                    from astrophoto.assets.catalog import queries
                    return queries.list_resources(session, kind, filters)

            monkeypatch.setattr("astrophoto.assets.catalog.service.list_resources", pause_read)

            async def run():
                reading = asyncio.create_task(services.library.list_assets(instance, {}))
                assert await asyncio.to_thread(entered.wait, 5)
                reading.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await reading
                assert host.lifecycle._requests == 1, "the lease was released before the read finished"
                release.set()
                async with asyncio.timeout(5):
                    while host.lifecycle._requests:
                        await asyncio.sleep(0.01)
                assert host.lifecycle._requests == 0

            await run()

    asyncio.run(exercise())


def test_unconfirmed_collection_removal_keeps_the_catalog_state(tmp_path, monkeypatch):
    from astrophoto.assets.library import writes as library_writes
    from astrophoto.core.errors import StorageError

    source = tmp_path / "frame.fit"
    source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            receipt = await import_items(client, sources=[str(source)], catalog={
                "kind": "subframe_collection", "frame_type": "dark", "camera_id": camera_id, "name": "Group"})
            member, = (await request(client, "GET", "/catalog/subframe_collection/" + receipt["collection_id"]
                                     + "/files", 200))["items"]
            _, server = bound(client, storage)
            removed = storage.assets.resolve_asset(member["id"])

            def fail(*_):
                raise StorageError("RECOVERY_REQUIRED", details={"phase": "catalog"})

            monkeypatch.setattr(library_writes, "remove_assets", fail)
            async with Client(server, mode="legacy") as agent:
                preview = (await agent.call_tool("library_deletion_impact", {"name": "Group"})).data
                result = await agent.call_tool("library_remove", {
                    "name": "Group", "confirmation": preview["confirmation"], "confirmed": True,
                }, raise_on_error=False)
            assert result.is_error
            text = result.content[0].text
            assert text.startswith("RECOVERY_REQUIRED:")
            assert "catalog_state=unconfirmed" in text
            assert member["id"] in text and "before retrying" in text
            assert not removed.exists()
            monkeypatch.undo()
            assert (await request(client, "POST", "/library/resolve", 200, {"name": "Group"}))["resource"]["name"] == "Group"
            assert source.read_bytes() == b"original"

    asyncio.run(exercise())


def test_partial_collection_removal_keeps_the_recovery_identifiers(tmp_path, monkeypatch):
    from pathlib import Path

    sources = [tmp_path / name for name in ("first.fit", "second.fit")]
    for source in sources:
        source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            receipt = await import_items(client, sources=list(map(str, sources)), catalog={
                "kind": "subframe_collection", "frame_type": "dark", "camera_id": camera_id, "name": "Group"})
            members = (await request(client, "GET", "/catalog/subframe_collection/" + receipt["collection_id"]
                                     + "/files", 200))["items"]
            first, second = sorted(member["id"] for member in members)
            blocked = storage.assets.resolve_asset(second)
            unlink = Path.unlink

            def block(path, *args, **kwargs):
                if path == blocked:
                    raise PermissionError("file in use")
                return unlink(path, *args, **kwargs)

            _, server = bound(client, storage)
            monkeypatch.setattr(Path, "unlink", block)
            async with Client(server, mode="legacy") as agent:
                preview = (await agent.call_tool("library_deletion_impact", {"name": "Group"})).data
                result = await agent.call_tool("library_remove", {
                    "name": "Group", "confirmation": preview["confirmation"], "confirmed": True,
                }, raise_on_error=False)
            assert result.is_error
            text = result.content[0].text
            assert text.startswith("MANAGED_FILE_DELETE_FAILED:")
            assert f"removed_asset_ids=['{first}']" in text
            assert f"remaining_asset_ids=['{second}']" in text
            assert blocked.exists()
            monkeypatch.undo()
            remaining, = (await request(client, "GET", "/catalog/subframe_collection/"
                                        + receipt["collection_id"] + "/files", 200))["items"]
            assert remaining["id"] == second

    asyncio.run(exercise())


def test_completed_removal_reports_pending_cleanup(tmp_path, monkeypatch):
    from pathlib import Path

    source = tmp_path / "frame.fit"
    source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            receipt = await import_items(client, sources=[str(source)], catalog={
                "kind": "subframe_collection", "frame_type": "dark", "camera_id": camera_id, "name": "Group"})
            member, = (await request(client, "GET", "/catalog/subframe_collection/" + receipt["collection_id"]
                                     + "/files", 200))["items"]
            unlink = Path.unlink

            def block(path, *args, **kwargs):
                if path.name.startswith("catalog-delete-"):
                    raise PermissionError("marker in use")
                return unlink(path, *args, **kwargs)

            _, server = bound(client, storage)
            monkeypatch.setattr(Path, "unlink", block)
            async with Client(server, mode="legacy") as agent:
                preview = (await agent.call_tool("library_deletion_impact", {"name": "Group"})).data
                result = (await agent.call_tool("library_remove", {
                    "name": "Group", "confirmation": preview["confirmation"], "confirmed": True,
                })).data
            assert result["removed"] is True and result["cleanup_pending"] is True
            assert result["deleted_files"] and result["removed_asset_ids"]
            assert not Path(member["file_path"]).exists()
            assert source.read_bytes() == b"original"

    asyncio.run(exercise())


def test_paged_subframes_match_the_http_projection(tmp_path):
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            _camera, train_id = await capture_equipment(client)
            lights = tmp_path / "lights"
            lights.mkdir()
            for name in ("a.fit", "b.fit"):
                (lights / name).write_bytes(b"light")
            await import_items(client, sources=[str(lights)], catalog={
                "kind": "subframe_collection", "name": "Lights", "frame_type": "light",
                "equipment_train_id": train_id})
            services, _ = bound(client, storage)
            instance = storage.workspaces.instance_id
            direct = await services.library.list_subframes(instance, {"name": "Lights", "limit": "1"})
            over_http = correlated(await request(client, "POST", "/library/named/subframes", 200,
                                                 {"name": "Lights", "limit": 1}))
            assert direct == over_http and direct["next"]
            following = {"name": "Lights", "limit": 1, "after": direct["next"]}
            direct_next = await services.library.list_subframes(instance, dict(following))
            over_http_next = correlated(await request(client, "POST", "/library/named/subframes", 200,
                                                      dict(following)))
            assert direct_next == over_http_next and direct_next["next"] is None
            assert direct_next["items"][0]["file_name"] != direct["items"][0]["file_name"]

    asyncio.run(exercise())


def test_closing_the_library_waits_for_a_paused_catalog_read(tmp_path, monkeypatch):
    from astrophoto.core.config import AppConfig
    from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime

    runtime = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime)
    try:
        services = HostServices(runtime, "http://127.0.0.1:8188")
        instance = runtime.storage.workspaces.instance_id
        entered, release = Event(), Event()

        def pause_read(catalog, kind, filters):
            entered.set()
            assert release.wait(10), "the test did not resume the catalog read"
            with catalog.db.session(transaction="read") as session:
                from astrophoto.assets.catalog import queries
                return queries.list_resources(session, kind, filters)

        monkeypatch.setattr("astrophoto.assets.catalog.service.list_resources", pause_read)

        async def run():
            reading = asyncio.create_task(services.library.list_assets(instance, {}))
            assert await asyncio.to_thread(entered.wait, 5)
            closing = asyncio.create_task(asyncio.to_thread(runtime.lifecycle.close))
            try:
                async with asyncio.timeout(5):
                    while runtime.lifecycle.phase == "ready":
                        await asyncio.sleep(0)
                assert runtime.lifecycle.phase == "closing"
                assert not (await asyncio.wait({closing}, timeout=0.5))[0], "storage closed while the read was paused"
            finally:
                release.set()
                await closing
            assert (await reading)["items"] == []
            assert runtime.lifecycle._requests == 0

        asyncio.run(run())
    finally:
        runtime.lifecycle.close()


def test_subframe_deletion_matches_the_http_receipt(tmp_path):
    sources = [tmp_path / name for name in ("first.fit", "second.fit")]
    for source in sources:
        source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            receipt = await import_items(client, sources=list(map(str, sources)), catalog={
                "kind": "subframe_collection", "frame_type": "dark", "camera_id": camera_id, "name": "Group"})
            services, _ = bound(client, storage)
            instance = storage.workspaces.instance_id
            direct_impact = await services.library.deletion_impact(
                instance, {"name": "Group", "file_name": "first.fit"})
            http_impact = correlated(await request(client, "POST", "/library/named/deletion-impact", 200,
                                                   {"name": "Group", "file_name": "second.fit"}))
            assert direct_impact["member_id"] and http_impact["member_id"]
            assert (direct_impact["name"], http_impact["name"]) == ("first.fit", "second.fit")
            assert direct_impact["id"] == http_impact["id"]
            direct_receipt = await services.library.delete_named(instance, {
                "name": "Group", "file_name": "first.fit",
                "impact_revision": direct_impact["impact_revision"]})
            http_receipt = correlated(await request(client, "POST", "/library/named/delete", 200, {
                "name": "Group", "file_name": "second.fit",
                "impact_revision": http_impact["impact_revision"]}))
            assert direct_receipt["deleted"] is True and http_receipt["deleted"] is True
            assert direct_receipt.keys() == http_receipt.keys()
            assert direct_receipt["cleanup_pending"] is http_receipt["cleanup_pending"] is False
            assert (await request(client, "GET", "/catalog/subframe_collection/" + receipt["collection_id"]
                                  + "/files", 200))["total"] == 0

    asyncio.run(exercise())
