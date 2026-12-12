"""Cross-module wire contracts on the host's native aiohttp route table."""

import asyncio
from functools import partial
import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from tests.integration.test_photography_library import (
    AGENT, BASE, BROWSER, import_items, library_client, request, wait_import,
)
from tests.library_http_report import observe_library_response


def test_library_http_report_ignores_an_unregistered_handler():
    async def exercise():
        async def stub(_request):
            return web.json_response({})

        observed = set()
        app = web.Application()
        app.router.add_get(BASE + "/equipment", stub)
        app.on_response_prepare.append(partial(observe_library_response, observed=observed))
        async with TestClient(TestServer(app)) as client:
            response = await client.get(BASE + "/equipment")
            assert response.status == 200
            assert await response.json() == {}
        assert observed == set()

    asyncio.run(exercise())


@pytest.mark.parametrize(("collection", "extra"), [
    ("/equipment", {"equipment_type": "camera", "product_name": "CCD"}),
    ("/optical-trains", {}),
], ids=["equipment", "optical-train"])
def test_deleted_equipment_is_hidden_and_returns_empty_receipt(tmp_path, collection, extra):
    async def exercise():
        async with library_client(tmp_path) as (client, _):
            created = await request(client, "POST", collection, 201, {
                "name": "Imaging", "notes": "Original notes", **extra,
            })
            path = collection + "/" + created["id"]
            assert (await request(client, "GET", path, 200))["notes"] == "Original notes"
            impact = await request(client, "GET", path + "/deletion-impact", 200)
            assert impact["target"]["id"] == created["id"]
            removed = await client.delete(BASE + path, headers=BROWSER, json={"token": impact["token"]})
            assert removed.status == 204 and await removed.read() == b""
            assert (await request(client, "GET", collection, 200))["total"] == 0
            await request(client, "GET", path, 404)
            assert str(UUID(removed.headers["X-Request-ID"])) == removed.headers["X-Request-ID"]
    asyncio.run(exercise())


async def queued_import(client, storage, source, monkeypatch):
    def unavailable(_operation_id):
        raise RuntimeError("scheduler unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(storage.operations, "submit", unavailable)
        rejected = await request(client, "POST", "/assets/import", 503, {
            "sources": [str(source)], "idempotency_key": str(uuid4()),
        })
    assert rejected["error"]["code"] == "IMPORT_SCHEDULING_FAILED"
    job_id = rejected["error"]["details"]["operation_id"]
    queued = await request(client, "GET", f"/assets/imports/{job_id}", 200)
    assert queued["phase"] == "queued" and queued["kind"] == "import"
    return job_id


def test_cancel_queued_import_leaves_no_registered_file(tmp_path, monkeypatch):
    source = tmp_path / "capture.fit"
    source.write_bytes(b"original image")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            job_id = await queued_import(client, storage, source, monkeypatch)
            path = f"/assets/imports/{job_id}"
            cancelled = await request(client, "POST", path + "/cancel", 200)
            assert cancelled["operation_id"] == job_id and cancelled["cancel_requested"]
            async with asyncio.timeout(10):
                while (await request(client, "GET", path, 200))["phase"] != "cancelled":
                    await asyncio.sleep(0.025)
            assert not (await request(client, "GET", "/library/assets", 200))["items"]
    asyncio.run(exercise())


def test_retry_queued_import_copies_file_and_preserves_original(tmp_path, monkeypatch):
    source = tmp_path / "capture.fit"
    source.write_bytes(b"original image")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            job_id = await queued_import(client, storage, source, monkeypatch)
            retried = await request(client, "POST", f"/assets/imports/{job_id}/retry", 202)
            assert retried["operation_id"] == job_id
            assert (await wait_import(client, job_id))["copied"] == 1
            asset, = (await request(client, "GET", "/library/assets", 200))["items"]
            target = "/assets/" + asset["id"]
            copied = Path((await request(client, "GET", target + "/path", 200))["path"])
            assert copied != source and copied.read_bytes() == source.read_bytes() == b"original image"
            await request(client, "DELETE", "/library/assets/" + asset["id"], 200, {})
            assert not copied.exists() and source.read_bytes() == b"original image"
    asyncio.run(exercise())


def test_import_and_project_routes_enforce_their_own_json_limits(tmp_path):
    source = tmp_path / "capture.fit"
    source.write_bytes(b"fits")

    async def exercise():
        async with library_client(tmp_path) as (client, _):
            async def post(path, data, length, expected):
                body = json.dumps(data).encode().ljust(length, b" ")
                response = await client.post(BASE + path, headers={**BROWSER, "Content-Type": "application/json"},
                                             data=body)
                message = await response.json()
                assert response.status == expected, (path, length, message)
                if expected == 422:
                    assert message["error"]["code"] == "INVALID_REQUEST"
                return message

            project = {"name": "Limit"}
            assert (await post("/catalog/projects", project, 65536, 201))["name"] == "Limit"
            await post("/catalog/projects", {"name": "Too large"}, 65537, 422)

            async def chunks():
                yield b'{"name":"Chunked"}'.ljust(65536, b" ")
                yield b" "

            chunked = await client.post(BASE + "/catalog/projects", data=chunks(),
                                        headers={**BROWSER, "Content-Type": "application/json"})
            assert chunked.status == 422 and (await chunked.json())["error"]["code"] == "INVALID_REQUEST"
            assert (await request(client, "GET", "/catalog/projects", 200))["total"] == 1

            files = {"sources": [str(source)]}
            assert (await post("/assets/import/preview", files, 512 * 1024, 200))["file_count"] == 1
            await post("/assets/import/preview", files, 512 * 1024 + 1, 422)
            submission = {**files, "idempotency_key": str(uuid4())}
            accepted = await post("/assets/import", submission, 512 * 1024, 202)
            assert (await wait_import(client, accepted["operation_id"]))["copied"] == 1
            await post("/assets/import", submission, 512 * 1024 + 1, 422)
            settings = await request(client, "GET", "/storage", 200)
            current = settings
            manifest = {"files": [{"name": "other.fit", "size_bytes": 4}],
                        "settings_revision": current["settings_revision"]}
            assert (await post("/library/direct-imports/preview", manifest, 16 * 1024**2, 200))["file_count"] == 1
            await post("/library/direct-imports/preview", manifest, 16 * 1024**2 + 1, 422)
    asyncio.run(exercise())


def test_import_caller_policies_apply_before_field_validation(tmp_path):
    async def exercise():
        async with library_client(tmp_path) as (client, _):
            browser = await request(client, "POST", "/library/catalog-import", 403, {"unrecognized": True})
            agent = await request(client, "POST", f"/library/imports/{uuid4()}/retry-remaining", 403,
                                  {"unrecognized": True}, AGENT)
            assert browser["error"]["code"] == agent["error"]["code"] == "UNAUTHORIZED_LIBRARY_OPERATION"
    asyncio.run(exercise())


def test_agent_folder_import_append_and_calibration_bindings(tmp_path):
    folder = tmp_path / "lights"
    folder.mkdir()
    first = folder / "first.fit"
    first.write_bytes(b"first exposure")
    master_source = tmp_path / "master.fit"
    master_source.write_bytes(b"dark master")

    async def exercise():
        async with library_client(tmp_path) as (client, _):
            manifest = await request(client, "POST", "/catalog/source-folder", 200, {"path": str(folder)})
            assert manifest["names"] == [first.name]
            camera = await request(client, "POST", "/equipment", 201, {
                "name": "Camera", "equipment_type": "camera", "product_name": "CCD",
            })
            train = await request(client, "POST", "/optical-trains", 201, {
                "name": "Imaging train", "camera_id": camera["id"],
            })
            accepted = await request(client, "POST", "/library/catalog-import", 202, {
                "sources": [str(folder)],
                "catalog": {"kind": "subframe_collection", "name": "Night", "frame_type": "light", "equipment_train_id": train["id"]},
            }, AGENT)
            operation_id = accepted["operation_id"]
            assert accepted["task"] == "IMP-" + operation_id.replace("-", "")[:8].upper()
            receipt = await wait_import(client, operation_id)
            task = await request(client, "GET", "/library/catalog-import/" + accepted["task"], 200, headers=AGENT)
            assert task["phase"] == "completed" and task["receipt"]["collection_id"] == receipt["collection_id"]
            group = "/catalog/subframe_collection/" + receipt["collection_id"]
            member, = (await request(client, "GET", group + "/files", 200))["items"]
            member_path = group + "/files/" + member["id"]
            detail = await request(client, "GET", member_path, 200)
            assert detail["id"] == member["id"]
            assert Path(detail["file_path"]) != first and Path(detail["file_path"]).read_bytes() == first.read_bytes()
            impact = await request(client, "GET", member_path + "/deletion-impact", 200)
            assert impact["member_id"] == member["id"] and impact["asset_ids"] == [member["id"]]

            second = folder / "second.fit"
            second.write_bytes(b"second exposure")
            appended = await request(client, "POST", group + "/files", 202, {"sources": [str(folder)]})
            append_receipt = await wait_import(client, appended["operation_id"])
            assert append_receipt["copied"] == append_receipt["failed"] == 1
            assert append_receipt["errors"][0]["code"] == "OBJECT_CONFLICT"
            members = await request(client, "GET", group + "/files", 200)
            assert [row["file_name"] for row in members["items"]] == [first.name, second.name]

            await import_items(client, sources=[str(master_source)], catalog={
                "kind": "calibration_master", "name": "Dark", "master_type": "dark", "camera_id": camera["id"],
            })
            master, = (await request(client, "GET", "/catalog/calibration_master", 200))["items"]
            bindings = group + "/bindings"
            preview = await request(client, "POST", bindings, 200, {"master_ids": [master["id"]], "preview": True})
            assert (await request(client, "GET", bindings, 200))["items"] == []
            await request(client, "POST", bindings, 200, {"master_ids": [master["id"]],
                                                          "confirmation_token": preview["confirmation_token"]})
            bound, = (await request(client, "GET", bindings, 200))["items"]
            assert bound["id"] == master["id"] and bound["master_type"] == "dark"
            assert (await request(client, "DELETE", bindings + "/" + master["id"], 200))["deleted"]
            assert (await request(client, "GET", bindings, 200))["items"] == []

            removed = await request(client, "DELETE", group, 200, {})
            assert set(removed["removed_asset_ids"]) == {row["id"] for row in members["items"]}
            assert first.read_bytes() == b"first exposure" and second.read_bytes() == b"second exposure"
    asyncio.run(exercise())


def test_library_errors_state_the_stage_and_reason_that_observed_them(tmp_path):
    async def exercise():
        async with library_client(tmp_path) as (client, _):
            unregistered = await request(client, "GET", f"/assets/{uuid4()}/path", 404)
            error = unregistered["error"]
            assert (error["stage"], error["reason_code"]) == ("resolve_asset", "lookup_missing")

            stale_settings = await request(client, "POST", "/assets/import/preview", 409, {
                "sources": [str(tmp_path / "missing.fit")], "settings_revision": 9999,
            })
            error = stale_settings["error"]
            assert (error["stage"], error["reason_code"]) == ("validate_import_sources", "revision_mismatch")

            project = await request(client, "POST", "/catalog/projects", 201, {"name": "Evidence"})
            duplicate = await request(client, "POST", "/catalog/projects", 409, {"name": "Evidence"})
            error = duplicate["error"]
            assert (error["stage"], error["reason_code"]) == ("save_project", "duplicate_resource")
            unknown_node = await request(client, "GET", f"/catalog/projects/{project['id']}?path=/Missing", 404)
            error = unknown_node["error"]
            assert (error["stage"], error["reason_code"]) == ("resolve_tree_node", "lookup_missing")

    asyncio.run(exercise())


def test_project_paths_resolve_to_the_project_tree(tmp_path):
    async def exercise():
        async with library_client(tmp_path) as (client, _):
            project = await request(client, "POST", "/catalog/projects", 201, {"name": "M42"})
            project_path = "/catalog/projects/" + project["id"]
            listed, = (await request(client, "GET", "/catalog/projects?path=unused", 200))["items"]
            assert listed["id"] == project["id"]
            summary = await request(client, "GET", project_path + "?view=summary&path=unused&limit=bad", 200)
            assert summary["project"]["name"] == "M42"
            assert (await request(client, "GET", "/catalog/assets", 200))["items"] == []
            node = await request(client, "POST", project_path + "/nodes", 201, {"kind": "folder", "name": "Data"})
            renamed = await request(client, "PATCH", project_path + "/nodes/" + node["id"], 200,
                                    {"name": "Calibrated", "revision": node["revision"]})
            assert renamed["id"] == node["id"] and renamed["revision"] == node["revision"] + 1
            located = await request(client, "GET", project_path + "?view=node&path=/Calibrated&sort=unused", 200)
            assert located["node"]["id"] == node["id"] and located["node"]["name"] == "Calibrated"
            tree = await request(client, "GET", "/catalog/projects?name=M42&after=unused", 200)
            assert [row["id"] for row in tree["items"]] == [node["id"]]

            for path in ("/catalog/projects?limit=0", project_path + "?path=/&view=children&limit=bad",
                         project_path + "?path=/&view=descendants&after=invalid"):
                assert (await request(client, "GET", path, 422))["error"]["code"] == "INVALID_REQUEST"

            source = tmp_path / "result.fit"
            source.write_bytes(b"image")
            await import_items(client, sources=[str(source)], catalog={"kind": "image_result", "name": "Result"})
            result, = (await request(client, "GET", "/catalog/image_result", 200))["items"]
            await request(client, "POST", project_path + "/nodes", 201,
                          {"kind": "image_result", "resource_id": result["id"]})
            detail = await request(client, "GET", project_path + "?path=/Result&view=children&limit=bad", 200)
            assert detail["resource"]["id"] == result["id"]
    asyncio.run(exercise())


def test_project_update_route_keeps_revisions_and_error_stages(tmp_path):
    """The project update route stays covered on its own now that MCP writes through the service."""
    async def exercise():
        async with library_client(tmp_path) as (client, _):
            project = await request(client, "POST", "/catalog/projects", 201, {"name": "M31", "notes": "original"})
            path = "/catalog/projects/" + project["id"]
            updated = await request(client, "PATCH", path, 200, {"revision": project["revision"], "notes": "changed"})
            assert updated["id"] == project["id"] and updated["revision"] == project["revision"] + 1
            assert updated["notes"] == "changed"
            cleared = await request(client, "PATCH", path, 200, {"revision": updated["revision"], "notes": None})
            assert cleared["notes"] is None and cleared["revision"] == updated["revision"] + 1
            stale = await request(client, "PATCH", path, 409, {"revision": project["revision"], "notes": "stale"})
            assert stale["error"]["code"] == "REVISION_CONFLICT"
            assert (stale["error"]["stage"], stale["error"]["reason_code"]) == ("update_project", "revision_mismatch")
            unrevisioned = await request(client, "PATCH", path, 200, {"name": "M31 Renamed"})
            assert unrevisioned["name"] == "M31 Renamed" and unrevisioned["revision"] == cleared["revision"] + 1
            renamed = unrevisioned
            assert (await request(client, "GET", path + "?view=summary", 200))["project"]["name"] == "M31 Renamed"
            assert renamed["name"] == "M31 Renamed"
    asyncio.run(exercise())
