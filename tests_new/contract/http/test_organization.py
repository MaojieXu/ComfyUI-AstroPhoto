import asyncio
from contextlib import asynccontextmanager
from functools import partial

import pytest
from tests_new.integration.services.media.helpers import create_asset_file
from tests_new.support.equipment import CAMERA, INSTANCE, LOCAL, RUNTIME, application, request
from tests_new.support.http import client_for

from astrophoto_new.api.registry import build_routes
from astrophoto_new.database.models import Asset


@asynccontextmanager
async def library(root):
    async with application(root) as app, client_for(*build_routes(app), runtime=app.runtime) as http:
        headers = {**LOCAL, "Sec-Fetch-Site": "same-origin", RUNTIME: app.runtime.runtime_id, INSTANCE: app.storage.instance_id}
        yield app, partial(request, http, headers)


def test_calibration_group_totals_match_filtered_inventory_across_pages(tmp_path):
    async def exercise():
        async with library(tmp_path) as (app, send):
            camera = await send("POST", "/equipment", 201, json=CAMERA)
            frames = [
                ("dark", "master"),
                ("dark", "master"),
                ("dark", "capture"),
                ("flat", "capture"),
                ("bias", "master"),
                ("dark_flat", "capture"),
                ("dark", "unknown"),
                (None, "capture"),
                ("light", "capture"),
                ("dark", "capture"),
            ]
            with app.storage.acquire() as binding:
                media = binding.services.media
                for index, (frame, role) in enumerate(frames):
                    key, _, _ = create_asset_file(media.database, media.files, name=f"Frame {index}")
                    with media.database.write() as tx:
                        row = tx.session.get(Asset, key)
                        row.frame_type, row.role = frame, role
                        if index < len(frames) - 1:
                            row.camera_id = camera["id"]
            filters = {"camera_id": camera["id"], "frame_type": "dark,flat,bias,dark_flat", "role": "master,capture"}
            stats = await send("GET", "/assets/statistics", params={**filters, "group_by": "frame_type_role"})
            assert {(g["frame_type"], g["role"]): g["asset_count"] for g in stats["groups"]} == {
                ("dark", "master"): 2,
                ("dark", "capture"): 1,
                ("flat", "capture"): 1,
                ("bias", "master"): 1,
                ("dark_flat", "capture"): 1,
            }
            assert stats["totals"]["total_exposure_s"] == 1800
            params = {**filters, "limit": 3}
            first = await send("GET", "/assets", params=params)
            last = await send("GET", "/assets", params={**params, "after": first["next_cursor"]})
            assert first["total"] == last["total"] == stats["totals"]["asset_count"] == 6
            assert len({a["id"] for a in first["items"] + last["items"]}) == 6 and last["next_cursor"] is None
            groups = (await send("GET", "/assets/statistics?group_by=frame_type_role"))["groups"]
            assert {(None, "capture"), ("dark", "unknown")} <= {(g["frame_type"], g["role"]) for g in groups}
            await send("GET", "/assets/statistics?limit=1", 422)

    asyncio.run(exercise())


def test_project_writes_round_trip_through_registered_routes(tmp_path):
    async def exercise():
        async with library(tmp_path) as (app, send):
            with app.storage.acquire() as binding:
                media = binding.services.media
                key, _, _ = create_asset_file(media.database, media.files)
            batch = await send("GET", f"/assets?asset_ids={key},9999")

            assert batch["total"] == 1 and "capture_session" not in batch["items"][0]
            project = await send("POST", "/projects", json={"name": "First", "notes": "keep"})
            pid = project["id"]
            assert (await send("GET", "/projects?has_assets=false&sort=asset_count&direction=asc"))["total"] == 1
            base = f"/projects/{pid}"
            updated = await send("PATCH", base, json={"name": "Second", "expected_version": 1})
            assert updated["name"] == "Second" and updated["notes"] == "keep"
            folder = await send(
                "POST", base + "/folders", json={"name": "Ha", "parent_id": project["root_folder_id"], "expected_version": 2}
            )
            directory = f"{base}/folders/{folder['folder_id']}"
            await send("PATCH", directory, json={"expected_version": 3, "name": "Raw"})
            positions = directory + "/assets"
            source = {"expected_version": 4, "asset_ids": [key]}
            await send("POST", positions, 422, json={**source, "capture_session_id": 1})
            await send("POST", positions, 422, json={"expected_version": 4, "asset_ids": [key, key]})
            added = await send("POST", positions, json=source)
            assert added == {"added_count": 1, "skipped_count": 0, "row_version": 5}
            scope = {"project_id": pid, "project_folder_id": folder["folder_id"]}
            assert (await send("GET", "/assets/statistics", params=scope))["totals"]["asset_count"] == 1
            assert [a["id"] for a in (await send("GET", "/assets", params=scope))["items"]] == [key]
            refs = await send("GET", f"/assets/{key}/references?relation=project")
            assert refs["items"][0]["relation"] == "project"
            impact = await send("GET", f"/assets/{key}/deletion-impact")
            assert impact["references"] == refs["items"] and "capture_session" not in impact
            assert refs["items"][0]["folder_path"] == ["Raw"] and refs["items"][0]["project_id"] == pid
            await send("DELETE", directory, 422, json={"expected_version": 5, "confirmed": False})
            assert (await send("GET", base))["asset_count"] == 1
            await send("DELETE", f"{positions}/{key}", json={"expected_version": 5})
            await send("DELETE", directory, json={"expected_version": 6, "confirmed": True})
            await send("DELETE", base, json={"expected_version": 7, "confirmed": True})
            await send("GET", base, 404)

    asyncio.run(exercise())


def test_organization_paging_binds_scope_and_search(tmp_path):
    path = "/projects"

    async def exercise():
        async with library(tmp_path) as (_, send):
            for name in ("Night 1", "Day", "Night 2"):
                await send("POST", path, json={"name": name})
            page = await send("GET", path, params={"limit": 1, "q": "night"})
            assert page["total"] == 2 and len(page["items"]) == 1
            params = {"limit": 1, "q": "night", "after": page["next_cursor"]}
            tail = await send("GET", path, params=params)
            assert tail["next_cursor"] is None and tail["total"] == 2
            assert {row["name"] for row in page["items"] + tail["items"]} == {"Night 1", "Night 2"}
            await send("GET", path, 422, params={**params, "q": "Day"})

    asyncio.run(exercise())


@pytest.mark.parametrize("path", ["/assets?capture_session_id=1&unassigned=true", "/assets/statistics?unassigned=null"])
def test_invalid_organization_filters_are_client_errors(tmp_path, path):
    async def exercise():
        async with library(tmp_path) as (_, send):
            error = await send("GET", path, 422)
            assert error["code"] == "INVALID_REQUEST"

    asyncio.run(exercise())
