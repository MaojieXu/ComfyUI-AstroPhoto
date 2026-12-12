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
            params = {"limit": "100"}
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
            impact = await client.get(f"{path}/deletion-impact", headers=BROWSER)
            assert impact.status == 200, await impact.text()
            receipt = await client.delete(path, headers=BROWSER, json={"token": (await impact.json())["token"]})
            if receipt.status != 204 or not receipt.headers.get("X-Request-ID"):
                failures.append(f"DELETE {path}: {receipt.status} {await receipt.text()}")
            removed = await client.get(path, headers=BROWSER)
            if removed.status != 404:
                failures.append(f"GET {path} after DELETE: {removed.status}")
        remaining = await client.get(collection, headers=BROWSER)
        if remaining.status != 200 or (await remaining.json())["items"]:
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
        runtime.lifecycle.close()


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
            ambiguous = await client.post(TRAINS, headers=agent, json={
                "name": "Ambiguous", "camera_name": "Café", "camera_id": camera_id,
            })
            assert ambiguous.status == 422
            assert (await ambiguous.json())["error"]["details"]["fields"] == {"camera_name": "duplicate_selector"}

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
            member_id = str(uuid4())
            for method, url, body, fields in (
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
            for query, field in (("?limit=1.0", "limit"), ("?after=bad-id", "after")):
                response = await client.get(TRAINS + query, headers=BROWSER)
                error = (await response.json())["error"]
                assert (response.status, error["details"]["fields"]) == (422, {field: "invalid_value"})

    asyncio.run(exercise())


def test_equipment_create_read_delete_without_edit(tmp_path):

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
            assert (await client.patch(path, headers=write, json={"name": "New"})).status == 405
            assert (await client.get(f"{path}/presets", headers=read)).status == 404
            assert (await (await client.get(path, headers=read)).json())["name"] == "Camera"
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
            assert (await client.patch(route, headers=write, json={"name": "Updated group"})).status == 405
            impact = await client.get(f"{route}/deletion-impact", headers=write)
            assert impact.status == 200, await impact.text()
            removed = await client.delete(route, headers=write, json={"token": (await impact.json())["token"]})
            assert removed.status == 204, await removed.text()
            assert (await client.get(route, headers=read)).status == 404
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

    from astrophoto.host.services import HostServices
    from astrophoto.mcp.server import create_server


    async def exercise():
        confirmed = []

        async def elicit(message, *_):
            confirmed.append(message)
            raise AssertionError("deletion must not request chat approval")

        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            assert browser.server.port
            url = f"http://127.0.0.1:{browser.server.port}"
            async with Client(create_server(url, services=HostServices(runtime, url)), mode="legacy",
                              elicitation_handler=elicit) as agent:
                added = await agent.call_tool("equipment_create", {
                    "equipment_type": "camera", "name": "Camera", "product_name": "Test camera", "notes": "North",
                })
                assert added.data["name"] == "Camera"
                viewed = await agent.call_tool("equipment_get", {"name": "Camera"})
                assert viewed.data["notes"] == "North"
                preview = (await agent.call_tool("equipment_deletion_impact", {"name": "Camera"})).data
                assert (await agent.call_tool("equipment_delete", {
                    "name": "Camera", "confirmation": preview["confirmation"], "confirmed": True,
                })).data["deleted"]

                await agent.call_tool("equipment_group_create", {"name": "Group"})
                read = await agent.call_tool("equipment_group_get", {"name": "Group"})
                assert read.data["name"] == "Group"
                preview = (await agent.call_tool("equipment_group_deletion_impact", {"name": "Group"})).data
                assert (await agent.call_tool("equipment_group_delete", {
                    "name": "Group", "confirmation": preview["confirmation"], "confirmed": True,
                })).data["deleted"]
                assert (await agent.call_tool("equipment_group_list", {"query": "Group"})).data["items"] == []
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
                raise RuntimeError("simulated case failure")

        # A fresh HTTP client pointed at the same root detects leftovers independently of teardown.
        async with equipment_client(tmp_path) as (client, runtime):
            runtime.trusted_local = True
            for collection in (TRAINS, EQUIPMENT):
                response = await client.get(collection, headers=BROWSER)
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


def test_equipment_get_matches_the_http_resolve_projection_on_the_bound_host(tmp_path):
    """The in-process read returns exactly the projection the HTTP resolve route produces."""
    import httpx
    from fastmcp import Client
    from fastmcp.exceptions import ToolError

    from astrophoto.host.services import HostServices
    from astrophoto.mcp.api.equipment.client import equipment_error_code
    from astrophoto.mcp.api.equipment.views import device_view
    from astrophoto.mcp.server import create_server

    async def exercise():
        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            url = f"http://127.0.0.1:{browser.server.port}"
            created = await browser.post(EQUIPMENT, headers=BROWSER, json={
                "equipment_type": "camera", "name": "Camera", "product_name": "Model camera",
                "notes": "North", "pixel_size_um": 3.76})
            assert created.status == 201, await created.text()
            assert (await browser.post(TRAINS, headers=BROWSER, json={
                "name": "Group", "camera_name": "Camera"})).status == 201
            before = {item["id"]: item["updated_at_utc"]
                      for item in (await (await browser.get(EQUIPMENT, headers=BROWSER)).json())["items"]}

            over_http = await (await browser.post(EQUIPMENT + "/resolve", headers=BROWSER,
                                                  json={"name": "Camera"})).json()

            def unexpected(request):
                pytest.fail(f"equipment_get must not reach the host HTTP API: {request.method} {request.url}")

            events = []
            server = create_server(url, transport=httpx.MockTransport(unexpected),
                                   services=HostServices(runtime, url), event_sink=events.append)
            async with Client(server, mode="legacy") as agent:
                local = (await agent.call_tool("equipment_get", {"name": "  Camera  "})).data
                assert local == device_view(over_http)
                assert local["equipment_groups"] == ["Group"]

                for name, reason in (("Missing", None), ("   ", "required"), ("Camera\0", "invalid_value")):
                    response = await browser.post(EQUIPMENT + "/resolve", headers=BROWSER, json={"name": name})
                    error = (await response.json())["error"]
                    expected = equipment_error_code(error["code"], (error.get("details") or {}).get("fields", {}),
                                                    "equipment")
                    with pytest.raises(ToolError) as failure:
                        await agent.call_tool("equipment_get", {"name": name})
                    assert str(failure.value).startswith(expected + ":")
                    if reason:
                        assert str(failure.value).startswith("INVALID_ARGUMENT:")
                        assert f"name={reason}" in str(failure.value)
                with pytest.raises(ToolError, match="string_too_short"):
                    await agent.call_tool("equipment_get", {"name": ""})

            invalid_names = [event for event in events
                             if event["attrs"].get("tool_name") == "equipment_get"
                             and event["error_code"] == "INVALID_ARGUMENT"]
            assert len(invalid_names) == 2
            for event in invalid_names:
                assert event["outcome"] == "rejected"
                assert event["stage"] == event["reason_code"] == "validate_input"
                assert event["ids"]["mcp_call_id"]

            after = {item["id"]: item["updated_at_utc"]
                     for item in (await (await browser.get(EQUIPMENT, headers=BROWSER)).json())["items"]}
            assert after == before, "reading a device by name must not write anything"

    asyncio.run(exercise())
