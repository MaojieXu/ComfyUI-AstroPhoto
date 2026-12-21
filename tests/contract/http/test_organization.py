import asyncio
from contextlib import asynccontextmanager
from functools import partial

import pytest
from tests.integration.services.media.helpers import create_asset_file
from tests.support.equipment import CAMERA, INSTANCE, LOCAL, RUNTIME, application, request
from tests.support.http import client_for

from astrophoto.api.registry import build_routes
from astrophoto.database.models import Asset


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


def test_project_routes_are_retired(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, client_for(*build_routes(app), runtime=app.runtime) as http:
            async with http.get("/astrophoto/v1/projects") as response:
                assert response.status == 404

    asyncio.run(exercise())


def test_library_reopens_with_legacy_project_tables_and_asset_references(tmp_path):
    async def exercise():
        async with application(tmp_path) as app:
            with app.storage.acquire() as binding:
                media = binding.services.media
                asset_id, _, _ = create_asset_file(media.database, media.files)
                with media.database.write() as tx:
                    connection = tx.session.connection()
                    connection.exec_driver_sql("CREATE TABLE projects (id INTEGER PRIMARY KEY)")
                    connection.exec_driver_sql(
                        "CREATE TABLE project_folders (id INTEGER PRIMARY KEY, project_id INTEGER REFERENCES projects(id))"
                    )
                    connection.exec_driver_sql(
                        "CREATE TABLE project_assets (folder_id INTEGER REFERENCES project_folders(id), "
                        "asset_id INTEGER REFERENCES assets(id) ON DELETE CASCADE)"
                    )
                    connection.exec_driver_sql("INSERT INTO projects (id) VALUES (1)")
                    connection.exec_driver_sql("INSERT INTO project_folders (id, project_id) VALUES (1, 1)")
                    connection.exec_driver_sql("INSERT INTO project_assets (folder_id, asset_id) VALUES (1, ?)", (asset_id,))
        async with library(tmp_path) as (app, send):
            asset = await send("GET", f"/assets/{asset_id}")
            assert asset["id"] == asset_id
            assert (await send("GET", f"/assets/{asset_id}/references"))["items"] == []
            with app.storage.acquire() as binding, binding.services.assets.database.read() as session:
                assert session.connection().exec_driver_sql("SELECT asset_id FROM project_assets").scalar_one() == asset_id

    asyncio.run(exercise())


@pytest.mark.parametrize("path", ["/assets?capture_session_id=1&unassigned=true", "/assets/statistics?unassigned=null", "/assets?project_id=1"])
def test_invalid_organization_filters_are_client_errors(tmp_path, path):
    async def exercise():
        async with library(tmp_path) as (_, send):
            error = await send("GET", path, 422)
            assert error["code"] == "INVALID_REQUEST"

    asyncio.run(exercise())
