import asyncio
from contextlib import asynccontextmanager, contextmanager
from functools import partial

import pytest
from tests.support.application import INSTANCE, LOCAL, RUNTIME, application
from tests.support.equipment import CAMERA
from tests.support.http import client_for, request
from tests.support.media import create_asset_file

from astrophoto.api.registry import build_routes
from astrophoto.core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.database.models import MediaAssetRecord
from astrophoto.database.postgres.cluster import PostgresServerController
from astrophoto.database.postgres.credentials import PostgresCredentialStore
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.library.postgres import validate_library_postgres_layout


@asynccontextmanager
async def library(root):
    async with application(root) as app, client_for(*build_routes(app), runtime=app.runtime) as http:
        headers = {
            **LOCAL,
            "Sec-Fetch-Site": "same-origin",
            RUNTIME: app.runtime.runtime_id,
            INSTANCE: app.storage.library_instance_identifier,
        }
        yield app, partial(request, http, headers)


@contextmanager
def _legacy_database(root):
    """Connect as administrator without validating a deliberately invalid schema."""
    layout = LibraryStorageLayout(root.resolve())
    store = PostgresCredentialStore()
    identity = validate_library_postgres_layout(layout)
    credentials = store.load_postgres_credentials(identity, layout.postgres_data_directory)
    cluster = PostgresServerController(layout.postgres_data_directory, layout.postgres_logs_directory, RUNTIME_DEFAULT_POSTGRES_SETTINGS)
    cluster.start_postgres_server()
    try:
        with cluster.connect_postgres_database(
            credentials.database_administrator_password, is_administrator_login=True, target_database_name="astrophoto"
        ) as db:
            yield db
    finally:
        cluster.stop_postgres_server()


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
            with app.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.library_media_runtime
                for index, (frame, role) in enumerate(frames):
                    key, _, _ = create_asset_file(media.database_transaction_manager, media.managed_media_paths, name=f"Frame {index}")
                    with media.database_transaction_manager.open_write_transaction() as tx:
                        row = tx.database_write_session.get(MediaAssetRecord, key)
                        row.asset_frame_type, row.media_asset_role = frame, role
                        if index < len(frames) - 1:
                            row.media_asset_camera_id = camera["id"]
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


def test_library_rejects_legacy_project_tables_without_modifying_asset_references(tmp_path):
    async def exercise():
        """Create legacy tables as administrator and verify rejection preserves their rows."""
        async with application(tmp_path) as app:
            with app.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.library_media_runtime
                asset_id, _, _ = create_asset_file(media.database_transaction_manager, media.managed_media_paths)
        with _legacy_database(tmp_path) as db:
            db.execute("CREATE TABLE projects (id INTEGER PRIMARY KEY)")
            db.execute("CREATE TABLE project_folders (id INTEGER PRIMARY KEY, project_id INTEGER REFERENCES projects(id))")
            db.execute(
                "CREATE TABLE project_assets (folder_id INTEGER REFERENCES project_folders(id), "
                "asset_id INTEGER REFERENCES assets(media_asset_id) ON DELETE CASCADE)"
            )
            db.execute("INSERT INTO projects (id) VALUES (1)")
            db.execute("INSERT INTO project_folders (id, project_id) VALUES (1, 1)")
            db.execute("INSERT INTO project_assets (folder_id, asset_id) VALUES (1, %s)", (asset_id,))
        async with application(tmp_path) as app:
            assert app.storage.read_library_storage_snapshot() == ("unavailable", None, ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH.value)
        with _legacy_database(tmp_path) as db:
            assert db.execute("SELECT media_asset_id FROM assets WHERE media_asset_id = %s", (asset_id,)).fetchone() == (asset_id,)
            assert db.execute("SELECT asset_id FROM project_assets").fetchone() == (asset_id,)

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "path", ["/assets?capture_session_id=1&unassigned=true", "/assets/statistics?unassigned=null", "/assets?project_id=1"]
)
def test_invalid_organization_filters_are_client_errors(tmp_path, path):
    async def exercise():
        async with library(tmp_path) as (_, send):
            error = await send("GET", path, 422)
            assert error["code"] == "INVALID_REQUEST"

    asyncio.run(exercise())
