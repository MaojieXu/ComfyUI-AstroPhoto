"""TP-002 TC-018: traverse static catalogs with unique names and tied timestamps."""

import asyncio
from time import perf_counter
from uuid import UUID, uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from fastmcp import Client

from astrophoto.api.routes import register_routes
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.core.config import AppConfig
from astrophoto.database.catalog_models import CalibrationBinding, CalibrationMaster, SubframeCollection
from astrophoto.database.library_models import LibraryRecord
from astrophoto.database.models import Asset, AssetLocation
from astrophoto.host.services import HostServices
from astrophoto.mcp.server import create_server


def date_record(resource_id):
    stamp = "2026-11-23T00:00:00+00:00"
    return LibraryRecord(id="catalog_dates_" + resource_id, kind="catalog_dates",
                         data={"created_at_utc": stamp, "updated_at_utc": stamp})


def test_catalog_pagination_with_unique_names(tmp_path):
    check_catalog_pages(tmp_path, record_count=3, limit=1)


def check_catalog_pages(tmp_path, *, record_count, limit):
    """Traverse every page of a static catalog with tied timestamps."""
    runtime = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime)
    runtime.trusted_local = True
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)
    expected = []
    with runtime.storage.db.session(transaction="write") as session:
        for index in range(record_count):
            reference = str(UUID(int=index + 1))
            name = f"Set {index:04}"
            expected.append(name)
            session.add(date_record(reference))
            session.add(SubframeCollection(
                id=reference, name=name, frame_type="light", calibration_state="unknown",
                created_at_utc="2026-11-23T00:00:00+00:00", updated_at_utc="2026-11-23T00:00:00+00:00",
            ))

    async def exercise():
        async with TestClient(TestServer(app)) as browser:
            url = f"http://127.0.0.1:{browser.server.port}"
            async with Client(create_server(url, services=HostServices(runtime, url)), mode="legacy") as agent:
                cursor = None
                observed = []
                samples = []
                while True:
                    start = perf_counter()
                    args = ({"continue_with": cursor} if cursor else
                            {"asset_type": "subframe_collection", "limit": limit})
                    page = (await agent.call_tool("library_list", args)).data
                    samples.append(round((perf_counter() - start) * 1000, 2))
                    assert page["total"] == len(expected)
                    observed.extend(item["name"] for item in page["items"])
                    cursor = page["continue_with"]
                    if cursor is None:
                        break
                    assert len(samples) < (record_count + limit - 1) // limit
                assert len(samples) == (record_count + limit - 1) // limit
                assert observed == sorted(expected)
                print(f"{record_count} static records, {len(samples)} pages, first/last/max ms: "
                      f"{samples[0]}/{samples[-1]}/{max(samples)}")

    try:
        asyncio.run(exercise())
    finally:
        runtime.storage.close()


def test_catalog_cursor_recovers_after_writes_and_anchor_removal(tmp_path, monkeypatch):
    from fastmcp.exceptions import ToolError
    from tests.integration.test_photography_library import library_host, request


    async def exercise():
        async with library_host(tmp_path) as (browser, host_runtime):
            storage = host_runtime.storage
            url = f"http://127.0.0.1:{browser.server.port}"
            async with Client(create_server(url, services=HostServices(host_runtime, url)),
                              mode="legacy") as agent:
                def insert(*names):
                    with storage.db.session(transaction="write") as session:
                        for name in names:
                            resource_id = str(uuid4())
                            session.add(date_record(resource_id))
                            session.add(SubframeCollection(id=resource_id, name=name, frame_type="light",
                                                           calibration_state="unknown", created_at_utc="now", updated_at_utc="now"))

                insert("B", "D")

                async def fetch(cursor=None):
                    args = ({"continue_with": cursor} if cursor else
                            {"asset_type": "subframe_collection", "limit": 1, "sort_by": "name_asc"})
                    return (await agent.call_tool("library_list", args)).data

                first = await fetch()
                assert [row["name"] for row in first["items"]] == ["B"]
                # Mutate the live catalog while a client still holds its cursor.
                await asyncio.to_thread(insert, "A", "C")
                second = await fetch(first["continue_with"])
                assert [row["name"] for row in second["items"]] == ["C"]
                third = await fetch(second["continue_with"])
                assert [row["name"] for row in third["items"]] == ["D"]
                assert third["continue_with"] is None
                anchor, = (await request(browser, "GET", "/catalog/subframe_collection?exact_name=B", 200))["items"]
                await request(browser, "DELETE", "/catalog/subframe_collection/" + anchor["id"], 200, {"revision": 1})
                with pytest.raises(ToolError, match="REVISION_CONFLICT"):
                    await fetch(first["continue_with"])
                fresh = await fetch()
                assert fresh["total"] == 3 and [row["name"] for row in fresh["items"]] == ["A"]

    asyncio.run(exercise())


def test_calibration_candidate_listing(tmp_path):
    # One mismatched type, one bound master and two candidates with different gains.
    check_calibration_pages(tmp_path, record_count=4, limit=1)


def check_calibration_pages(tmp_path, *, record_count, limit):
    """Verify filtering, gain comparisons and cursor traversal together."""
    from astrophoto.assets.catalog.queries import camera_binding
    from tests.integration.test_photography_library import capture_equipment, library_client, request

    source = tmp_path / "frame.fit"
    source.write_bytes(b"fixture")
    collection_id = str(uuid4())
    samples = []

    async def exercise():
        async with library_client(tmp_path) as (browser, storage):
            camera_id, _ = await capture_equipment(browser)
            with storage.db.session(transaction="write") as session:
                _, snapshot = camera_binding(session, camera_id)
                session.add(date_record(collection_id))
                session.add(SubframeCollection(id=collection_id, name="Lights", frame_type="light",
                                               camera_id=camera_id, camera_snapshot=snapshot,
                                               calibration_state="unknown", created_at_utc="now", updated_at_utc="now", gain=100))
                rows = [(str(uuid4()), index) for index in range(record_count)]
                session.add_all(date_record(key) for key, _ in rows)
                session.add_all(Asset(id=key, name=f"frame-{index}.fit", size_bytes=7, mtime_ns=0) for key, index in rows)
                session.flush()
                session.add_all(AssetLocation(id=key, asset_id=key, workspace_id=storage.initial_workspace_id,
                                              relative_key=f"objects/masters/{key}/frame.fit") for key, _ in rows)
                session.add_all(CalibrationMaster(id=key, name=f"Master {index:04}", type="dark_flat" if index % 5 == 0 else "dark",
                                                  camera_id=camera_id, camera_snapshot=snapshot,
                                                  gain=200 if index % 2 else 100, created_at_utc="now",
                                                  updated_at_utc="now") for key, index in rows)
                session.flush()
                session.add(CalibrationBinding(collection_id=collection_id, master_id=rows[1][0], created_at_utc="now"))
            expected = {f"Master {index:04}" for _, index in rows if index % 5 and index != 1}
            collected = {}
            cursor = None
            for _ in range((len(expected) + limit - 1) // limit):
                route = f"/catalog/calibration_master?collection={collection_id}&limit={limit}"
                start = perf_counter()
                page = await request(browser, "GET", route + (f"&after={cursor}" if cursor else ""), 200)
                samples.append(round((perf_counter() - start) * 1000, 2))
                assert page["total"] == len(expected)
                for row in page["items"]:
                    assert row["name"] not in collected
                    assert row["master_type"] == "dark"
                    collected[row["name"]] = row["comparison"]["gain"]["status"]
                cursor = page["next"]
                if cursor is None:
                    break
            assert cursor is None and set(collected) == expected
            assert collected["Master 0002"] == "match" and collected["Master 0003"] == "difference"
            print(f"{record_count} calibration records, {len(collected)} candidates, first/last/max ms: "
                  f"{samples[0]}/{samples[-1]}/{max(samples)}")

    asyncio.run(exercise())
