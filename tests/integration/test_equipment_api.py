import asyncio
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.routes import BASE, register_routes
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.core.config import AppConfig

BROWSER = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}
EQUIPMENT = BASE + "/equipment"
TRAINS = BASE + "/optical-trains"


async def remove_test_records(client):
    failures = []
    for collection in (TRAINS, EQUIPMENT):
        cursor = None
        records = []
        while True:
            params = {"archived": "all", "limit": "100"}
            if cursor is not None:
                params["after"] = cursor
            response = await client.get(collection, params=params, headers=BROWSER)
            assert response.status == 200, await response.text()
            page = await response.json()
            records.extend(page["items"])
            cursor = page["next"]
            if cursor is None:
                break
        for record in records:
            path = f"{collection}/{record['id']}"
            if collection == TRAINS and record["status"] != "archived":
                receipt = await client.patch(path, headers=BROWSER, json={
                    "name": record["name"],
                })
                assert receipt.status == 200, await receipt.text()
                record["row_version"] = (await receipt.json())["row_version"]
            impact = await client.get(f"{path}/deletion-impact", headers=BROWSER)
            assert impact.status == 200, await impact.text()
            receipt = await client.delete(path, headers=BROWSER, json={"token": (await impact.json())["token"]})
            if receipt.status != 204 or not receipt.headers.get("X-Request-ID"):
                failures.append(f"DELETE {path}: {receipt.status} {await receipt.text()}")
            removed = await client.get(path, headers=BROWSER)
            if collection == TRAINS:
                assert removed.status == 200 and (await removed.json())["status"] == "deleted"
            elif removed.status != 404:
                failures.append(f"GET {path} after DELETE: {removed.status}")
        remaining = await client.get(collection, params={"archived": "all"}, headers=BROWSER)
        if remaining.status != 200 or collection == TRAINS and (await remaining.json())["items"]:
            failures.append(f"{collection} still contains test records or cannot be read")
    assert not failures, "\n".join(failures)


@asynccontextmanager
async def equipment_client(tmp_path):
    runtime = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime)
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    assert register_routes(routes, runtime) is runtime
    app = web.Application()
    app.add_routes(routes)

    try:
        async with TestClient(TestServer(app)) as client:
            try:
                yield client, runtime
            finally:
                runtime.trusted_local = True
                await remove_test_records(client)
    finally:
        runtime.storage.operations.pool.shutdown(wait=True)
        runtime.storage.db.engine.dispose()


def test_train_dangling_member_is_recovery_error_not_empty_summary(tmp_path):
    from uuid import uuid4
    from astrophoto.database.equipment_models import OpticalTrain

    async def exercise():
        async with equipment_client(tmp_path) as (client, runtime):
            runtime.trusted_local = True
            response = await client.post(TRAINS, headers=BROWSER, json={"name": "Group"})
            assert response.status == 201
            train_id = (await response.json())["id"]
            with runtime.storage.db.session(transaction="write") as session:
                session.get(OpticalTrain, train_id).filter_ids = [str(uuid4())]
            try:
                for path in (TRAINS, TRAINS + "/" + train_id):
                    response = await client.get(path, headers=BROWSER)
                    assert response.status == 409
                    assert (await response.json())["error"]["code"] == "RECOVERY_REQUIRED"
            finally:
                with runtime.storage.db.session(transaction="write") as session:
                    session.get(OpticalTrain, train_id).filter_ids = []

    asyncio.run(exercise())


def test_equipment_sort_cursor_rejects_deep_json(tmp_path):
    import base64

    cursor = base64.urlsafe_b64encode(("[" * 1100 + "]" * 1100).encode()).decode()
    async def exercise():
        async with equipment_client(tmp_path) as (client, runtime):
            runtime.trusted_local = True
            for path in (EQUIPMENT, TRAINS):
                response = await client.get(path, headers=BROWSER, params={"sort": "name_asc", "after": cursor})
                assert response.status == 422
                error = (await response.json())["error"]
                assert error["code"] == "EQUIPMENT_VALIDATION_FAILED"
                assert error["details"]["fields"]["after"] == "invalid_cursor"
    asyncio.run(exercise())


def test_named_train_members_use_the_same_role_and_name_checks_as_ids(tmp_path):
    async def exercise():
        async with equipment_client(tmp_path) as (client, runtime):
            runtime.trusted_local = True
            agent = {"X-AstroPhoto-Agent": "1"}
            camera = await client.post(EQUIPMENT, headers=BROWSER, json={
                "equipment_type": "camera", "name": "Café", "product_name": "Camera",
            })
            assert camera.status == 201, await camera.text()
            camera_id = (await camera.json())["id"]
            duplicate = await client.post(EQUIPMENT, headers=BROWSER, json={
                "equipment_type": "camera", "name": "CAFÉ", "product_name": "Other",
            })
            assert duplicate.status == 422
            assert (await duplicate.json())["error"]["details"]["fields"] == {"name": "duplicate"}
            listing = await client.get(EQUIPMENT, headers=agent,
                                       params={"exact_name": "CAFÉ", "sort": "name_asc"})
            assert listing.status == 200, await listing.text()
            assert [item["id"] for item in (await listing.json())["items"]] == [camera_id]
            missing = await client.get(EQUIPMENT, headers=agent, params={"exact_name": "Caf"})
            assert missing.status == 200 and (await missing.json())["items"] == []

            wrong_role = await client.post(TRAINS, headers=agent, json={
                "name": "Camera is not a filter", "filter_names": ["Café"],
            })
            assert wrong_role.status == 422
            assert (await wrong_role.json())["error"]["code"] == "EQUIPMENT_TYPE_MISMATCH"
            duplicate_members = await client.post(TRAINS, headers=agent, json={
                "name": "Duplicate", "filter_names": ["Café", "CAFÉ"],
            })
            assert duplicate_members.status == 422
            assert (await duplicate_members.json())["error"]["details"]["fields"] == {"filter_names": "duplicate"}
            made = await client.post(TRAINS, headers=agent, json={
                "name": "Main train", "camera_name": "CAFÉ",
            })
            assert made.status == 201, await made.text()
            train = await made.json()
            assert train["camera_id"] == camera_id
            listing = await client.get(TRAINS, headers=BROWSER, params={"exact_name": " MAIN TRAIN "})
            assert listing.status == 200, await listing.text()
            assert [item["id"] for item in (await listing.json())["items"]] == [train["id"]]
            ambiguous = await client.patch(f"{TRAINS}/{train['id']}", headers=agent, json={
                "camera_name": "Café", "camera_id": camera_id,
            })
            assert ambiguous.status == 422
            assert (await ambiguous.json())["error"]["details"]["fields"] == {"camera_name": "duplicate_selector"}
            released = await client.patch(f"{TRAINS}/{train['id']}", headers=agent, json={"camera_name": None})
            assert released.status == 200 and (await released.json())["camera_id"] is None

    asyncio.run(exercise())


def test_equipment_and_train_api_permissions_receipts_and_errors(tmp_path):
    async def exercise():
        async with equipment_client(tmp_path) as (client, runtime):
            agent = {"X-AstroPhoto-Agent": "1"}
            assert (await client.get(EQUIPMENT, headers=agent)).status == 403
            runtime.trusted_local = True
            for headers in ({**BROWSER, "Origin": "https://example.invalid"},
                            {**BROWSER, "X-Forwarded-For": "127.0.0.1"},
                            {**BROWSER, "Host": "example.invalid"},
                            {**BROWSER, "Sec-Fetch-Site": "cross-site"}):
                denied = await client.get(EQUIPMENT, headers=headers)
                assert denied.status == 403
            assert (await client.get(EQUIPMENT, headers=agent)).status == 200
            assert (await client.post(EQUIPMENT, headers=agent, json={"name": "No", "equipment_type": "camera"})).status == 422
            assert (await client.post(EQUIPMENT, headers=BROWSER, data="not JSON")).status == 400
            invalid = await client.post(EQUIPMENT, headers=BROWSER,
                                        json={"equipment_type": "camera", "name": "A", "product_name": ""})
            assert invalid.status == 422
            assert (await invalid.json())["error"]["details"]["fields"] == {"product_name": "required"}
    asyncio.run(exercise())


def test_equipment_validation_preserves_field_reasons_and_query_errors(tmp_path):
    from uuid import uuid4

    async def exercise():
        async with equipment_client(tmp_path) as (client, runtime):
            runtime.trusted_local = True
            device = await client.post(EQUIPMENT, headers=BROWSER, json={
                "equipment_type": "camera", "name": "Camera", "product_name": "Product",
            })
            assert device.status == 201
            path = f"{EQUIPMENT}/{(await device.json())['id']}"
            member_id = str(uuid4())
            for method, url, body, fields in (
                ("PATCH", path, {"name": None}, {"name": "invalid_value"}),
                ("PATCH", path, {}, {"body": "invalid_value"}),
                ("PATCH", path, {"product_name": "  "}, {"product_name": "required"}),
                ("POST", TRAINS, {"name": "Group", "filter_ids": [member_id, member_id]}, {"filter_ids": "duplicate"}),
                ("POST", TRAINS, {"name": "Group", "other_ids": [None]}, {"other_ids": "invalid_value"}),
            ):
                response = await client.request(method, url, headers=BROWSER, json=body)
                error = (await response.json())["error"]
                assert (response.status, error["code"], error["details"]["fields"]) == (
                    422, "EQUIPMENT_VALIDATION_FAILED", fields,
                )
            for query in ("?limit=1&limit=2", "?unexpected=1"):
                response = await client.get(EQUIPMENT + query, headers=BROWSER)
                assert (response.status, (await response.json())["error"]["code"]) == (400, "INVALID_REQUEST")
            for query, field in (("?limit=1.0", "limit"), ("?after=bad-id", "after"), ("?status=invalid", "status")):
                response = await client.get(TRAINS + query, headers=BROWSER)
                error = (await response.json())["error"]
                assert (response.status, error["details"]["fields"]) == (422, {field: "invalid_value"})

    asyncio.run(exercise())


def test_equipment_crud_without_credentials_or_delete_approval(tmp_path):

    async def exercise():
        async with equipment_client(tmp_path) as (client, runtime):
            runtime.trusted_local = True
            read = write = {"X-AstroPhoto-Agent": "1"}
            attrs = {"equipment_type": "camera", "name": "Camera", "product_name": "Camera"}
            assert (await client.get(EQUIPMENT, headers=write)).status == 200
            created = await client.post(EQUIPMENT, headers=write, json=attrs)
            assert created.status == 201, await created.text()
            device = await created.json()
            path = f"{EQUIPMENT}/{device['id']}"
            assert (await client.get(path, headers=read)).status == 200
            updated = await client.patch(path, headers=write, json={"name": "New"})
            assert updated.status == 200, await updated.text()
            rejected = await client.patch(path, headers=write, json={"name": "Retired", "expected_version": 1})
            assert rejected.status == 422
            assert (await rejected.json())["error"]["details"]["fields"] == {"expected_version": "unknown_field"}
            assert (await (await client.get(path, headers=read)).json())["name"] == "New"
            assert (await client.delete(path, headers={**write, "Origin": "http://other.invalid"})).status == 403
            created_train = await client.post(TRAINS, headers=write, json={"name": "Group", "camera_id": device["id"]})
            assert created_train.status == 201, await created_train.text()
            train = await created_train.json()
            route = f"{TRAINS}/{train['id']}"
            assert train["camera_id"] == device["id"]
            impact = await client.get(f"{path}/deletion-impact", headers=write)
            assert impact.status == 200, await impact.text()
            deleted = await client.delete(path, headers=write, json={"token": (await impact.json())["token"]})
            assert deleted.status == 204, await deleted.text()
            assert (await client.get(path, headers=read)).status == 404
            assert (await (await client.get(route, headers=read)).json())["camera_id"] is None
            draft = await client.patch(route, headers=write, json={
                "name": "Updated group",
            })
            assert draft.status == 200, await draft.text()
            impact = await client.get(f"{route}/deletion-impact", headers=write)
            assert impact.status == 200, await impact.text()
            removed = await client.delete(route, headers=write, json={"token": (await impact.json())["token"]})
            assert removed.status == 204, await removed.text()
            assert (await (await client.get(route, headers=read)).json())["status"] == "deleted"
            replacement = await client.post(TRAINS, headers=write, json={"name": "Updated group"})
            assert replacement.status == 201, await replacement.text()


    asyncio.run(exercise())


def test_equipment_errors_state_the_stage_and_reason_that_observed_them(tmp_path):
    async def exercise():
        async with equipment_client(tmp_path) as (client, runtime):
            runtime.trusted_local = True
            write = {"X-AstroPhoto-Agent": "1"}
            attrs = {"equipment_type": "camera", "name": "Evidence camera", "product_name": "Camera"}
            created = await client.post(EQUIPMENT, headers=write, json=attrs)
            assert created.status == 201, await created.text()
            device = await created.json()
            missing = await client.get(f"{EQUIPMENT}/{uuid4()}", headers=write)
            error = (await missing.json())["error"]
            assert missing.status == 404
            assert (error["stage"], error["reason_code"]) == ("resolve_device", "lookup_missing")
            duplicate = await client.post(EQUIPMENT, headers=write, json=attrs)
            error = (await duplicate.json())["error"]
            assert duplicate.status == 422
            assert error["details"]["fields"] == {"name": "duplicate"}
            assert (error["stage"], error["reason_code"]) == ("create_equipment", "duplicate_resource")
            unknown_name = await client.post(f"{EQUIPMENT}/resolve", headers=write,
                                             json={"name": "Absent camera"})
            error = (await unknown_name.json())["error"]
            assert unknown_name.status == 404
            assert (error["stage"], error["reason_code"]) == ("resolve_device_name", "lookup_missing")
            assert (await client.delete(f"{EQUIPMENT}/{device['id']}", headers=write,
                                        json={"token": (await (await client.get(
                                            f"{EQUIPMENT}/{device['id']}/deletion-impact", headers=write)).json())["token"]})).status == 204

    asyncio.run(exercise())


def test_equipment_mcp_crud_and_chat_deletion_against_public_http(tmp_path, monkeypatch):
    from fastmcp import Client

    from astrophoto_mcp.server import create_server


    async def exercise():
        confirmed = []

        async def elicit(message, *_):
            confirmed.append(message)
            raise AssertionError("deletion must not request chat approval")

        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            assert browser.server.port
            url = f"http://127.0.0.1:{browser.server.port}"
            async with Client(create_server(url), mode="legacy", elicitation_handler=elicit) as agent:
                added = await agent.call_tool("equipment_create", {
                    "equipment_type": "camera", "name": "Camera", "product_name": "Test camera",
                })
                assert added.data["name"] == "Camera"
                await agent.call_tool("equipment_update", {"name": "Camera", "notes": "North"})
                viewed = await agent.call_tool("equipment_get", {"name": "Camera"})
                assert viewed.data["notes"] == "North"
                preview = (await agent.call_tool("equipment_deletion_impact", {"name": "Camera"})).data
                assert (await agent.call_tool("equipment_delete", {
                    "name": "Camera", "confirmation": preview["confirmation"], "confirmed": True,
                })).data["deleted"]

                await agent.call_tool("optical_train_create", {"name": "Group"})
                await agent.call_tool("optical_train_update", {"name": "Group", "new_name": "Group updated"})
                read = await agent.call_tool("optical_train_get", {"name": "Group updated"})
                assert read.data["name"] == "Group updated"
                preview = (await agent.call_tool("optical_train_deletion_impact", {"name": "Group updated"})).data
                assert (await agent.call_tool("optical_train_delete", {
                    "name": "Group updated", "confirmation": preview["confirmation"], "confirmed": True,
                })).data["deleted"]
                assert (await agent.call_tool("optical_train_list", {"query": "Group updated"})).data["items"] == []
                assert not confirmed

    asyncio.run(exercise())


def test_equipment_catalog_create_and_combination(tmp_path):
    async def exercise():
        async with equipment_client(tmp_path) as (client, runtime):
            runtime.trusted_local = True
            ids = {}
            for kind in ("camera", "primary_optics", "optical_accessory", "filter", "other"):
                payload = {"equipment_type": kind, "name": kind, "product_name": "Example product"}
                response = await client.post(EQUIPMENT, headers=BROWSER, json=payload)
                assert response.status == 201, await response.text()
                device = await response.json()
                ids[kind] = device["id"]
                detail = await client.get(f"{EQUIPMENT}/{device['id']}", headers=BROWSER)
                assert detail.status == 200
                assert (await detail.json())["product_name"] == payload["product_name"]

            draft = {
                "name": "Example combination", "camera_id": ids["camera"],
                "primary_optics_id": ids["primary_optics"], "accessory_id": ids["optical_accessory"],
                "filter_ids": [ids["filter"]], "other_ids": [ids["other"]],
            }
            response = await client.post(TRAINS, headers=BROWSER, json=draft)
            assert response.status == 201, await response.text()
            train = await response.json()
            detail = await client.get(f"{TRAINS}/{train['id']}", headers=BROWSER)
            assert detail.status == 200
            saved = await detail.json()
            assert {key: saved[key] for key in draft} == draft

    asyncio.run(exercise())


def test_equipment_api_cleanup_runs_after_case_error(tmp_path):
    async def exercise():
        with pytest.raises(RuntimeError, match="simulated case failure"):
            async with equipment_client(tmp_path) as (client, runtime):
                runtime.trusted_local = True
                created = await client.post(EQUIPMENT, headers=BROWSER, json={"equipment_type": "camera", "name": "Camera", "product_name": "Camera"})
                assert created.status == 201, await created.text()
                camera = await created.json()
                train = await client.post(TRAINS, headers=BROWSER,
                                          json={"name": "Partial", "camera_id": camera["id"]})
                assert train.status == 201, await train.text()
                archived = await client.post(f"{EQUIPMENT}/{camera['id']}/archive", headers=BROWSER)
                assert archived.status == 200, await archived.text()
                raise RuntimeError("simulated case failure")

        # A fresh HTTP client pointed at the same root detects leftovers independently of teardown.
        async with equipment_client(tmp_path) as (client, runtime):
            runtime.trusted_local = True
            for collection in (TRAINS, EQUIPMENT):
                response = await client.get(collection, params={"archived": "all"}, headers=BROWSER)
                assert response.status == 200, await response.text()
                assert (await response.json())["items"] == []

    asyncio.run(exercise())


def test_equipment_route_conflict_has_no_partial_registration(tmp_path):
    routes = web.RouteTableDef()
    routes.get(BASE + "/equipment")(lambda request: None)
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "unused"))
    with pytest.raises(RuntimeError, match="/equipment"):
        register_routes(routes, runtime)
    assert len(routes) == 1
