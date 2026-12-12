"""Regression contract for asset removal through the public MCP surface."""

import asyncio
import socket
from pathlib import Path
from uuid import uuid4

import pytest
from fastmcp import Client
import uvicorn

from astrophoto.assets.library import writes as library_writes
from astrophoto.mcp.server import create_server
from tests.integration.test_photography_library import (
    bound_server, capture_equipment, import_items, library_client, request,
)


@pytest.mark.parametrize("code", ["MANAGED_FILE_SHARED", "INTERNAL_STORAGE_ERROR"])
def test_deletion_impact_distinguishes_file_blocker_from_internal_error(tmp_path, monkeypatch, code):
    from astrophoto.assets.library import managed_delete
    from astrophoto.core.errors import StorageError

    source = tmp_path / "source.fit"
    source.write_bytes(b"original")
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={
                "kind": "image_result", "name": "Target", "asset_type": "image_result",
            })
            row, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            def fail(*_args):
                raise StorageError(code)
            monkeypatch.setattr(managed_delete.ManagedDeletion, "_prepare", fail)
            path = "/catalog/image_result/" + row["id"] + "/deletion-impact"
            result = await request(client, "GET", path, 200 if code == "MANAGED_FILE_SHARED" else 500)
            if code == "MANAGED_FILE_SHARED":
                assert result["files"][0]["blocked"] == code
            else:
                assert result["error"]["code"] == code
                assert "impact_revision" not in result
    asyncio.run(exercise())


def test_domain_deletion_enforces_impact_confirmation_without_http(tmp_path):
    from astrophoto.assets.library import managed_delete
    from astrophoto.core.errors import StorageError

    source = tmp_path / "reference.fit"
    source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={
                "kind": "image_result", "name": "Target", "asset_type": "image_result",
            })
            row, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            project = await request(client, "POST", "/catalog/projects", 201, {"name": "Project"})
            await request(client, "POST", "/catalog/projects/" + project["id"] + "/references", 201, {
                "parent_path": "/", "assets": [{"kind": "image_result", "resource_id": row["id"]}],
            })
            with pytest.raises(StorageError) as denied:
                managed_delete.remove_file(storage, "asset_lookup", row["id"], None, {})
            assert denied.value.code == "DELETION_CONFIRMATION_REQUIRED"
            impact = await request(client, "GET", "/library/assets/" + row["id"] + "/deletion-impact", 200)
            receipt = managed_delete.remove_file(storage, "asset_lookup", row["id"], None,
                                                {"impact_revision": impact["impact_revision"]})
            assert receipt["deleted"] and receipt["removed_asset_ids"] == [row["id"]]
            await request(client, "GET", "/catalog/image_result/" + row["id"], 404)
            assert source.read_bytes() == b"original"

    asyncio.run(exercise())


def test_confirmation_across_modern_http_calls(tmp_path):
    source = tmp_path / "http.fit"
    source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={
                "kind": "image_result", "name": "Target", "asset_type": "image_result",
            })
            row, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            project = await request(client, "POST", "/catalog/projects", 201, {"name": "M31"})
            await request(client, "POST", "/catalog/projects/" + project["id"] + "/references", 201, {
                "parent_path": "/", "assets": [{"kind": "image_result", "resource_id": row["id"]}],
            })
            mcp = bound_server(client, storage.host_runtime)
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            port = sock.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(mcp.http_app(path="/mcp"), log_level="error"))
            task = asyncio.create_task(server.serve(sockets=[sock]))
            try:
                while not server.started:
                    if task.done():
                        await task
                        raise AssertionError("MCP HTTP server failed to start")
                    await asyncio.sleep(.01)
                async with Client(f"http://127.0.0.1:{port}/mcp") as agent:
                    impact = (await agent.call_tool("call_tool", {
                        "name": "library_deletion_impact", "arguments": {"name": "Target"},
                    })).data
                    result = (await agent.call_tool("call_tool", {
                        "name": "library_remove", "arguments": {
                            "name": "Target", "confirmation": impact["confirmation"], "confirmed": True,
                        },
                    })).data
                    assert result["removed"]
            finally:
                server.should_exit = True
                await task
                sock.close()
            assert source.read_bytes() == b"original"

    asyncio.run(exercise())


def test_subframe_filename_must_be_unique(tmp_path):
    first = tmp_path / "a" / "light.fit"
    second = tmp_path / "b" / "light.fit"
    first.parent.mkdir()
    second.parent.mkdir()
    first.write_bytes(b"first")
    second.write_bytes(b"second")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            group = await import_items(client, sources=[str(first.parent)], catalog={
                "kind": "subframe_collection", "frame_type": "dark", "camera_id": camera_id, "name": "Lights",
            })
            other = await import_items(client, sources=[str(second.parent)], catalog={
                "kind": "subframe_collection", "frame_type": "dark", "camera_id": camera_id, "name": "Other",
            })
            route = "/catalog/subframe_collection/" + group["collection_id"] + "/files"
            first_row, = (await request(client, "GET", route, 200))["items"]
            other_route = "/catalog/subframe_collection/" + other["collection_id"] + "/files"
            from astrophoto.database.catalog_models import Subframe
            with storage.db.session(transaction="write") as session:
                duplicate_id = str(uuid4())
                library_writes.insert_asset(session, duplicate_id, first_row["file_name"], first_row["size_bytes"], 0)
                library_writes.insert_location(session, duplicate_id, workspace_id=first_row["workspace_id"],
                                               relative_key="objects/subframes/Lights/duplicate/light.fit")
                session.add(Subframe(id=duplicate_id, collection_id=group["collection_id"], frame_index=99))
            async with Client(bound_server(client, storage.host_runtime), mode="legacy") as agent:
                result = await agent.call_tool("library_remove_subframe", {
                    "collection_name": "Lights", "file_name": "light.fit",
                }, raise_on_error=False)
                assert result.is_error and "AMBIGUOUS_PATH" in result.content[0].text
                await agent.call_tool("library_remove_subframe", {
                    "collection_name": "Lights", "file_path": first_row["file_path"],
                })
            remaining = await request(client, "GET", route, 200)
            assert remaining["total"] == 1 and remaining["items"][0]["file_name"] == "light.fit"
            assert (await request(client, "GET", other_route, 200))["total"] == 1
            assert first.read_bytes() == b"first" and second.read_bytes() == b"second"

    asyncio.run(exercise())


def test_subframe_removal_pins_lookups_and_write_to_original_instance(tmp_path, monkeypatch):
    from astrophoto.host.services import HostServices

    source = tmp_path / "lights" / "frame.fit"
    source.parent.mkdir()
    source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            receipt = await import_items(client, sources=[str(source.parent)], catalog={
                "kind": "subframe_collection", "frame_type": "dark", "camera_id": camera_id, "name": "Lights",
            })
            path = "/catalog/subframe_collection/" + receipt["collection_id"] + "/files"
            member, = (await request(client, "GET", path, 200))["items"]
            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            snapshot = await services.binding()
            with monkeypatch.context() as patch:
                patch.setattr(services, "_binding",
                              lambda: {**snapshot, "storage_instance_id": "replacement-instance"})
                async with Client(create_server(url, services=services), mode="legacy") as agent:
                    denied = await agent.call_tool("library_deletion_impact", {"name": "Lights"}, raise_on_error=False)
                    assert denied.is_error and "TARGET_INSTANCE_MISMATCH" in denied.content[0].text
            seen = []
            original = services.library.delete_named
            async def observe(instance_id, body):
                seen.append((body.get("expected_member_id"), instance_id))
                return await original(instance_id, body)
            monkeypatch.setattr(services.library, "delete_named", observe)
            async with Client(create_server(url, services=services), mode="legacy") as agent:
                preview = (await agent.call_tool("library_deletion_impact", {
                    "name": "Lights", "file_name": "frame.fit",
                })).data
                assert preview["confirmation"] and "impact_revision" not in preview
                result = await agent.call_tool("library_remove_subframe", {
                    "collection_name": "Lights", "file_name": "frame.fit",
                    "confirmation": preview["confirmation"], "confirmed": True,
                }, raise_on_error=False)
                assert not result.is_error, result
            assert seen == [(member["id"], storage.workspaces.instance_id)]
            assert not Path(member["file_path"]).exists()
            assert source.read_bytes() == b"original"

    asyncio.run(exercise())


def test_library_remove_respects_file_ownership(tmp_path):
    source = tmp_path / "source.fit"
    source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={
                "kind": "image_result", "name": "Target", "asset_type": "image_result",
            })
            row, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            physical = storage.assets.resolve_asset(row["id"])
            async with Client(bound_server(client, storage.host_runtime)) as agent:
                categories = (await agent.call_tool("list_tool_categories", {})).data["categories"]
                assert "storage" not in {category["name"] for category in categories}
                result = (await agent.call_tool("library_remove", {"name": "Target"})).data
                assert result["removed"] is True
            await request(client, "GET", "/catalog/image_result/" + row["id"], 404)
            assert source.read_bytes() == b"original"
            assert not physical.exists()

    asyncio.run(exercise())


def test_deletion_impact_tracks_project_changes(tmp_path, monkeypatch):
    from astrophoto.host.services import HostServices

    source = tmp_path / "impact.fit"
    source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={
                "kind": "image_result", "name": "Target", "asset_type": "image_result",
            })
            row, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            path = "/catalog/image_result/" + row["id"]
            before = await request(client, "GET", path + "/deletion-impact", 200)
            assert not before["has_associations"]
            project = await request(client, "POST", "/catalog/projects", 201, {"name": "M31"})
            await request(client, "POST", "/catalog/projects/" + project["id"] + "/references", 201, {
                "parent_path": "/", "assets": [{"kind": "image_result", "resource_id": row["id"]}],
            })
            impact = await request(client, "GET", path + "/deletion-impact", 200)
            assert impact["has_associations"] and impact["projects"][0]["project"] == "M31"
            assert before["impact_revision"] != impact["impact_revision"]
            rejected = await request(client, "DELETE", path, 409, {"revision": row["revision"]})
            assert rejected["error"]["code"] == "DELETION_CONFIRMATION_REQUIRED"
            raw = "/library/assets/" + row["id"]
            rejected = await request(client, "DELETE", raw, 409, {})
            assert rejected["error"]["code"] == "DELETION_CONFIRMATION_REQUIRED"
            stale = await request(client, "DELETE", path, 409, {
                "revision": row["revision"], "impact_revision": before["impact_revision"],
            })
            assert stale["error"]["code"] == "REVISION_CONFLICT"
            url = f"http://127.0.0.1:{client.server.port}"
            services = HostServices(storage.host_runtime, url)
            mcp_server = create_server(url, services=services)
            async with Client(mcp_server, mode="legacy") as agent:
                preview = (await agent.call_tool("library_deletion_impact", {"name": "Target"})).data
                assert preview["confirmation"]
                assert "impact_revision" not in preview
                denied = await agent.call_tool("library_remove", {
                    "name": "Target", "confirmation": preview["confirmation"],
                }, raise_on_error=False)
                assert denied.is_error
                invalid = await agent.call_tool("library_remove", {
                    "name": "Target", "confirmation": "UNKNOWN", "confirmed": True,
                }, raise_on_error=False)
                assert invalid.is_error
                snapshot = await services.binding()
                with monkeypatch.context() as patch:
                    patch.setattr(services, "_binding",
                                  lambda: {**snapshot, "storage_instance_id": "replacement-instance"})
                    replaced = await agent.call_tool("library_remove", {
                        "name": "Target", "confirmation": preview["confirmation"], "confirmed": True,
                    }, raise_on_error=False)
                    assert replaced.is_error and "CONFIRMATION_EXPIRED" in replaced.content[0].text
                async with Client(mcp_server, mode="legacy") as other:
                    cross_session = await other.call_tool("library_remove", {
                        "name": "Target", "confirmation": preview["confirmation"], "confirmed": True,
                    }, raise_on_error=False)
                    assert cross_session.is_error
                another = await request(client, "POST", "/catalog/projects", 201, {"name": "M42"})
                await request(client, "POST", "/catalog/projects/" + another["id"] + "/references", 201, {
                    "parent_path": "/", "assets": [{"kind": "image_result", "resource_id": row["id"]}],
                })
                changed = await agent.call_tool("library_remove", {
                    "name": "Target", "confirmation": preview["confirmation"], "confirmed": True,
                }, raise_on_error=False)
                assert changed.is_error
                preview = (await agent.call_tool("library_deletion_impact", {"name": "Target"})).data
                removed = (await agent.call_tool("library_remove", {
                    "name": "Target", "confirmation": preview["confirmation"], "confirmed": True,
                })).data
                assert removed["removed"]

    asyncio.run(exercise())


def test_managed_file_removal_retries_after_catalog_rollback(tmp_path, monkeypatch):
    from astrophoto.core.errors import StorageError

    source = tmp_path / "recover.fit"
    source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={"kind": "image_result", "name": "Recover"})
            row, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            managed = storage.assets.resolve_asset(row["id"])
            path = "/catalog/image_result/" + row["id"]

            def fail(*_):
                raise StorageError("RECOVERY_REQUIRED", details={"phase": "catalog"})

            with monkeypatch.context() as patch:
                patch.setattr(library_writes, "remove_assets", fail)
                failure = await request(client, "DELETE", path, 409, {})
            assert failure["error"]["details"] == {
                "phase": "catalog", "deleted_files": [row["id"]], "catalog_state": "unconfirmed",
            }
            assert not managed.exists()
            await request(client, "GET", path, 200)
            assert (await request(client, "GET", "/storage", 200))["pending_deletion_cleanup"] == 0
            result = await request(client, "DELETE", path, 200, {})
            assert result["removed_asset_ids"] == result["deleted_files"] == [row["id"]]
            await request(client, "GET", path, 404)
            assert source.read_bytes() == b"original"

    asyncio.run(exercise())


@pytest.mark.parametrize("database_failure", [False, True])
def test_internal_failure_after_file_removal_reports_unconfirmed_catalog_state(tmp_path, monkeypatch, caplog, database_failure):
    from sqlalchemy.exc import SQLAlchemyError

    source = tmp_path / "recover.fit"
    source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={"kind": "image_result", "name": "Recover"})
            row, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            managed = storage.assets.resolve_asset(row["id"])
            path = "/catalog/image_result/" + row["id"]

            def fail(*_):
                raise (SQLAlchemyError if database_failure else ValueError)("private catalog defect")

            with monkeypatch.context() as patch:
                patch.setattr(library_writes, "remove_assets", fail)
                result = await request(client, "DELETE", path, 409 if database_failure else 500, {})
            assert result["error"]["code"] == ("RECOVERY_REQUIRED" if database_failure else "INTERNAL_STORAGE_ERROR")
            assert result["error"]["details"] == {"deleted_files": [row["id"]], "catalog_state": "unconfirmed"}
            assert "private catalog defect" not in str(result)
            assert "private catalog defect" in caplog.text
            assert not managed.exists() and source.read_bytes() == b"original"
            await request(client, "GET", path, 200)
            retried = await request(client, "DELETE", path, 200, {})
            assert retried["removed_asset_ids"] == [row["id"]]

    asyncio.run(exercise())


@pytest.mark.parametrize("failure", ["marker", "directory"])
def test_successful_deletion_reports_marker_cleanup_failure(tmp_path, monkeypatch, caplog, failure):
    from pathlib import Path

    source = tmp_path / "source.fit"
    source.write_bytes(b"original")
    unlink = Path.unlink
    rmdir = Path.rmdir

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={"kind": "image_result", "name": "Target"})
            row, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            managed = storage.assets.resolve_asset(row["id"])
            marker = storage.root / "runtime" / f"catalog-delete-{row['id']}.json"

            def fail_marker(path, *args, **kwargs):
                if failure == "marker" and path == marker:
                    raise PermissionError("injected marker cleanup failure")
                return unlink(path, *args, **kwargs)

            def fail_directory(path, *args, **kwargs):
                if failure == "directory" and path == managed.parent:
                    raise PermissionError("injected directory cleanup failure")
                return rmdir(path, *args, **kwargs)

            with monkeypatch.context() as patch:
                patch.setattr(Path, "unlink", fail_marker)
                patch.setattr(Path, "rmdir", fail_directory)
                result = await request(client, "DELETE", "/catalog/image_result/" + row["id"], 200, {})
            assert result["deleted"] is True and result["cleanup_pending"] is True
            assert result["removed_asset_ids"] == [row["id"]] and marker.exists()
            assert not managed.exists() and source.read_bytes() == b"original"
            await request(client, "GET", "/catalog/image_result/" + row["id"], 404)
            unrelated = storage.root / "runtime" / "catalog-delete-not-a-uuid.json"
            unrelated.write_text("user data", encoding="utf-8")
            other_directory = storage.root / "runtime" / f"catalog-delete-{uuid4()}.json"
            other_directory.mkdir()
            assert (await request(client, "GET", "/storage", 200))["pending_deletion_cleanup"] == 1
            assert marker.exists() and other_directory.is_dir() and unrelated.read_text(encoding="utf-8") == "user data"
            marker.unlink()
            assert (await request(client, "GET", "/storage", 200))["pending_deletion_cleanup"] == 0
            assert f"injected {failure} cleanup failure" in caplog.text

    asyncio.run(exercise())


@pytest.mark.parametrize("remove_group", [False, True])
def test_corrupt_group_dates_are_detected_before_managed_file_deletion(tmp_path, remove_group):
    from astrophoto.database.library_models import LibraryRecord

    source = tmp_path / "frame.fit"
    source.write_bytes(b"original")
    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            receipt = await import_items(client, sources=[str(source)], catalog={
                "kind": "subframe_collection", "frame_type": "dark", "camera_id": camera_id, "name": "Group",
            })
            path = "/catalog/subframe_collection/" + receipt["collection_id"]
            member, = (await request(client, "GET", path + "/files", 200))["items"]
            managed = storage.assets.resolve_asset(member["id"])
            with storage.db.session(transaction="write") as session:
                session.delete(session.get(LibraryRecord, "catalog_dates_" + receipt["collection_id"]))
            target = path if remove_group else path + "/files/" + member["id"]
            failure = await request(client, "DELETE", target, 409, {})
            assert failure["error"]["code"] == "RECOVERY_REQUIRED"
            assert managed.read_bytes() == source.read_bytes() == b"original"
            assert storage.assets.resolve_asset(member["id"]) == managed
    asyncio.run(exercise())


def test_removing_one_managed_subframe_does_not_report_nonempty_directory_as_cleanup_failure(tmp_path):
    sources = [tmp_path / "first.fit", tmp_path / "second.fit"]
    for source in sources:
        source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            receipt = await import_items(client, sources=[str(source) for source in sources], catalog={
                "kind": "subframe_collection", "frame_type": "dark", "camera_id": camera_id, "name": "Group",
            })
            path = "/catalog/subframe_collection/" + receipt["collection_id"]
            first, second = (await request(client, "GET", path + "/files", 200))["items"]
            remaining = storage.assets.resolve_asset(second["id"])
            result = await request(client, "DELETE", path + "/files/" + first["id"], 200, {})
            assert result["deleted"] is True and result["cleanup_pending"] is False
            assert remaining.read_bytes() == b"original"

    asyncio.run(exercise())


@pytest.mark.parametrize("cleanup_failure", [False, True])
def test_collection_reports_completed_members_and_retries(tmp_path, monkeypatch, cleanup_failure):
    from pathlib import Path

    sources = [tmp_path / name for name in ("first.fit", "second.fit")]
    for source in sources:
        source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            receipt = await import_items(client, sources=list(map(str, sources)), catalog={
                "kind": "subframe_collection", "frame_type": "dark", "camera_id": camera_id, "name": "Group",
            })
            path = "/catalog/subframe_collection/" + receipt["collection_id"]
            members = (await request(client, "GET", path + "/files", 200))["items"]
            first, second = sorted(member["id"] for member in members)
            blocked = storage.assets.resolve_asset(second)
            unlink = Path.unlink

            def block(path, *args, **kwargs):
                if path == blocked:
                    raise PermissionError("file in use")
                if cleanup_failure and path.name == f"catalog-delete-{first}.json":
                    raise PermissionError("marker in use")
                return unlink(path, *args, **kwargs)

            with monkeypatch.context() as patch:
                patch.setattr(Path, "unlink", block)
                failed = await request(client, "DELETE", path, 409, {})
            assert failed["error"]["code"] == "MANAGED_FILE_DELETE_FAILED"
            details = failed["error"]["details"]
            assert details["removed_asset_ids"] == details["deleted_files"] == [first]
            assert details["remaining_asset_ids"] == [second]
            assert details["cleanup_pending"] is cleanup_failure
            remaining, = (await request(client, "GET", path + "/files", 200))["items"]
            assert remaining["id"] == second and blocked.exists()
            await request(client, "DELETE", path, 200, {})
            assert not blocked.exists() and all(source.exists() for source in sources)
            await request(client, "GET", path, 404)

    asyncio.run(exercise())


@pytest.mark.parametrize("change", ["modified", "shared"])
def test_managed_protection_checks_before_unlink(tmp_path, change):

    source = tmp_path / "protected.fit"
    source.write_bytes(b"original")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            await import_items(client, sources=[str(source)], catalog={"kind": "image_result", "name": "Protected"})
            row, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            managed = storage.assets.resolve_asset(row["id"])
            path = "/catalog/image_result/" + row["id"]
            original = await request(client, "GET", path + "/deletion-impact", 200)
            if change == "modified":
                managed.write_bytes(b"replacement")
            else:
                import os
                os.link(managed, tmp_path / "shared-hardlink.fit")
            impact = await request(client, "GET", path + "/deletion-impact", 200)
            code = "SOURCE_CHANGED" if change == "modified" else "MANAGED_FILE_SHARED"
            assert impact["files"][0]["blocked"] == code
            stale = await request(client, "DELETE", path, 409, {"impact_revision": original["impact_revision"]})
            assert stale["error"]["code"] == "REVISION_CONFLICT"
            blocked = await request(client, "DELETE", path, 409, {"impact_revision": impact["impact_revision"]})
            assert blocked["error"]["code"] == code
            assert managed.read_bytes() == (b"replacement" if change == "modified" else b"original")
            await request(client, "GET", path, 200)

    asyncio.run(exercise())
