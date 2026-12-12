"""The migrated equipment tools keep the HTTP contracts while calling the service directly."""

import asyncio

import httpx
import pytest
from fastmcp import Client, FastMCP

from astrophoto.core.errors import StorageError
from astrophoto.host.services import HostServices
from astrophoto.mcp.api.equipment.views import device_view, page_view, train_view
from astrophoto.mcp.server import create_server
from astrophoto.mcp.tools.equipment import register_equipment
from tests.integration.test_equipment_api import BROWSER, EQUIPMENT, TRAINS, equipment_client


def test_bound_tools_keep_identity_receipts_and_validation(tmp_path, monkeypatch):
    async def exercise():
        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            url = f"http://127.0.0.1:{browser.server.port}"
            services = HostServices(runtime, url)
            devices = runtime.storage.equipment
            groups = runtime.storage.optical_trains
            events, requests = [], []

            def deny(request):
                requests.append(request.url)
                raise AssertionError("Unexpected HTTP request")

            server = create_server(url, services=services, transport=httpx.MockTransport(deny), event_sink=events.append)
            async with Client(server) as client:
                async def call(tool, expected=None, **args):
                    result = await client.call_tool("call_tool", {"name": "equipment_" + tool, "arguments": args},
                                                    raise_on_error=False)
                    if expected is not None:
                        assert result.is_error and expected in result.content[0].text, result
                    else:
                        assert not result.is_error, result
                        return result.data

                camera = {"equipment_type": "camera", "product_name": "Model"}
                for value in (True, "2", 0, -1):
                    args = dict(camera, name="Bad", technical_fields={"pixel_size_um": value})
                    body = dict(camera, name="Bad", pixel_size_um=value)
                    assert (await browser.post(EQUIPMENT, headers=BROWSER, json=body)).status == 422
                    await call("create", "", **args)
                assert (await call("list"))["total"] == 0
                for name in ("A", "B"):
                    await call("create", name=name, **camera)
                first = await call("list", limit=1)
                assert (await call("list", continue_with=first["continue_with"]))["returned"] == 1
                await call("group_create", name="Group", camera="A")
                assert (await call("group_list"))["total"] == 1
                assert (await call("group_get", name="Group"))["camera"] == "A"
                assert (await call("get", name="A"))["equipment_groups"] == ["Group"]
                row = devices.resolve_name("A")
                other = devices.resolve_name("B")
                train = groups.resolve_name("Group")
                for prefix, name in (("", "A"), ("group_", "Group")):
                    preview = await call(prefix + "deletion_impact", name=name)
                    with monkeypatch.context() as patch:
                        snapshot = await services.binding()
                        patch.setattr(services, "_binding", lambda: {**snapshot, "storage_instance_id": "other"})
                        for action, args in (
                            ("list", {}), ("get", {"name": name}), ("deletion_impact", {"name": name}),
                            ("create", {"name": "Unexpected", **({} if prefix else camera)}),
                        ):
                            await call(prefix + action, "TARGET_INSTANCE_MISMATCH", **args)
                        await call(prefix + "delete", "CONFIRMATION_EXPIRED", name=name,
                                   confirmed=True, confirmation=preview["confirmation"])
                assert (await call("list"))["total"] == 2
                assert (await call("group_list"))["total"] == 1
                assert any(event["error_code"] == "TARGET_INSTANCE_MISMATCH" and event["outcome"] == "rejected"
                           and event["stage"] == "check_instance" for event in events)
                with monkeypatch.context() as patch:
                    patch.setattr(devices, "resolve_name", lambda name: other)
                    await call("deletion_impact", "INVALID_RESPONSE", name="A")
                    patch.setattr(devices, "resolve_name", lambda name: row)
                    patch.setattr(devices, "deletion_impact", lambda ident: wrong)
                    wrong = {"target": other, "references": {"trains": [], "assets": [], "attributes": []},
                             "token": "a" * 64}
                    await call("deletion_impact", "INVALID_RESPONSE", name="A")
                    wrong = {**wrong, "target": row, "token": "bad"}
                    await call("deletion_impact", "INVALID_RESPONSE", name="A")
                    wrong = {**wrong, "token": "a" * 64, "debug": "private"}
                    assert "debug" not in await call("deletion_impact", name="A")
                    patch.setattr(devices, "list_equipment", lambda **kw: page)
                    for total, cursor in ((0, None), (-1, None), (1, "")):
                        page = {"items": [row], "total": total, "next": cursor}
                        await call("list", "INVALID_RESPONSE")
                    train["summary"]["camera"] = None
                    patch.setattr(groups, "resolve_name", lambda name: train)
                    await call("group_get", "INVALID_RESPONSE", name="Group")

                def lose_receipt(operation):
                    def run(*args):
                        operation(*args)
                        raise StorageError("DATABASE_INVALID")
                    return run

                with monkeypatch.context() as patch:
                    patch.setattr(devices, "create_equipment", lose_receipt(devices.create_equipment))
                    await call("create", "CREATE_UNCONFIRMED", name="C", **camera)
                assert devices.resolve_name("C")["name"] == "C"
                for prefix, name in (("group_", "Group"), ("", "A")):
                    preview = await call(prefix + "deletion_impact", name=name)
                    await call(prefix + "delete", name=name, confirmed=True, confirmation=preview["confirmation"])
                preview = await call("deletion_impact", name="B")
                with monkeypatch.context() as patch:
                    patch.setattr(devices, "delete_equipment", lose_receipt(devices.delete_equipment))
                    patch.setattr(devices, "deletion_impact", lambda ident: {})
                    await call("delete", "DELETION_UNCONFIRMED", name="B", confirmed=True,
                               confirmation=preview["confirmation"])
                assert (await call("list"))["total"] == 1
                assert not requests
                for code in ("DELETION_UNCONFIRMED", "CREATE_UNCONFIRMED"):
                    assert any(event["error_code"] == code and event["outcome"] == "unconfirmed" for event in events)

    asyncio.run(exercise())


def test_equipment_page_matches_the_http_projection(tmp_path):
    async def exercise():
        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            url = f"http://127.0.0.1:{browser.server.port}"
            for name in ("Camera one", "Camera two"):
                assert (await browser.post(EQUIPMENT, headers=BROWSER, json={
                    "equipment_type": "camera", "name": name, "product_name": "Model"})).status == 201
            services = HostServices(runtime, url)
            instance = runtime.storage.workspaces.instance_id
            direct = await services.equipment.page(instance, "equipment", {
                "q": "", "sort": "name_asc", "limit": 1, "after": None, "type": None})
            over_http = await (await browser.get(
                EQUIPMENT, headers=BROWSER, params={"limit": "1", "sort": "name_asc"})).json()
            assert page_view(direct, "equipment") == page_view(over_http, "equipment")
            assert direct["next"] is not None

    asyncio.run(exercise())


def test_group_page_and_detail_match_the_http_projection(tmp_path):
    async def exercise():
        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            url = f"http://127.0.0.1:{browser.server.port}"
            assert (await browser.post(EQUIPMENT, headers=BROWSER, json={
                "equipment_type": "camera", "name": "Camera", "product_name": "Model"})).status == 201
            assert (await browser.post(TRAINS, headers=BROWSER, json={
                "name": "Group", "camera_name": "Camera"})).status == 201
            services = HostServices(runtime, url)
            instance = runtime.storage.workspaces.instance_id
            direct = await services.equipment.resolve(instance, "train", "Group")
            over_http = await (await browser.post(
                TRAINS + "/resolve", headers=BROWSER, json={"name": "Group"})).json()
            assert train_view(direct) == train_view(over_http)
            page = await services.equipment.page(instance, "train", {
                "q": "", "sort": "name_asc", "limit": 50, "after": None})
            assert page["items"][0]["name"] == "Group"

    asyncio.run(exercise())


def test_direct_create_and_delete_match_the_http_round_trip(tmp_path):
    async def exercise():
        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            url = f"http://127.0.0.1:{browser.server.port}"
            services = HostServices(runtime, url)
            instance = runtime.storage.workspaces.instance_id
            created = await services.equipment.create(instance, "equipment", {
                "equipment_type": "camera", "name": "Direct", "product_name": "Model",
                "pixel_size_um": 3.76})
            over_http = await (await browser.post(
                EQUIPMENT + "/resolve", headers=BROWSER, json={"name": "Direct"})).json()
            assert device_view(created) == device_view(over_http)
            impact = await services.equipment.impact(instance, "equipment", created["id"])
            await services.equipment.delete(instance, "equipment", created["id"], impact["token"])
            assert (await browser.get(f"{EQUIPMENT}/{created['id']}", headers=BROWSER)).status == 404

    asyncio.run(exercise())


def test_invalid_technical_fields_are_rejected_before_any_write(tmp_path):
    async def exercise():
        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            url = f"http://127.0.0.1:{browser.server.port}"
            services = HostServices(runtime, url)
            instance = runtime.storage.workspaces.instance_id
            with pytest.raises(StorageError) as failure:
                await services.equipment.create(instance, "equipment", {
                    "equipment_type": "camera", "name": "Bad", "product_name": "Model",
                    "pixel_size_um": -1})
            assert failure.value.code == "EQUIPMENT_VALIDATION_FAILED"
            listing = await (await browser.get(EQUIPMENT, headers=BROWSER)).json()
            assert listing["items"] == []

    asyncio.run(exercise())


def test_malformed_business_output_is_refused(tmp_path, monkeypatch):
    async def exercise():
        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            url = f"http://127.0.0.1:{browser.server.port}"
            assert (await browser.post(EQUIPMENT, headers=BROWSER, json={
                "equipment_type": "camera", "name": "Camera", "product_name": "Model"})).status == 201
            monkeypatch.setattr(runtime.storage.equipment, "resolve_name", lambda name: {"name": name})
            async with Client(create_server(url, services=HostServices(runtime, url)), mode="legacy") as agent:
                result = await agent.call_tool("equipment_get", {"name": "Camera"}, raise_on_error=False)
                assert result.is_error and "INVALID_RESPONSE" in result.content[0].text

    asyncio.run(exercise())


def test_equipment_list_uses_the_bound_service_without_http(tmp_path):
    async def exercise():
        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            url = f"http://127.0.0.1:{browser.server.port}"
            assert (await browser.post(EQUIPMENT, headers=BROWSER, json={
                "equipment_type": "camera", "name": "Camera", "product_name": "Model"})).status == 201
            server = FastMCP("test")
            register_equipment(server, HostServices(runtime, url))
            async with Client(server) as client:
                page = (await client.call_tool("equipment_list", {"equipment_type": "camera"})).data
                assert page["items"][0]["name"] == "Camera"

    asyncio.run(exercise())


def test_malformed_group_detail_is_refused(tmp_path, monkeypatch):
    async def exercise():
        async with equipment_client(tmp_path) as (browser, runtime):
            runtime.trusted_local = True
            url = f"http://127.0.0.1:{browser.server.port}"
            assert (await browser.post(TRAINS, headers=BROWSER, json={"name": "Group"})).status == 201
            monkeypatch.setattr(runtime.storage.optical_trains, "resolve_name", lambda name: {"name": name})
            async with Client(create_server(url, services=HostServices(runtime, url)), mode="legacy") as agent:
                result = await agent.call_tool("equipment_group_get", {"name": "Group"}, raise_on_error=False)
                assert result.is_error and "INVALID_RESPONSE" in result.content[0].text
                assert "CREATE_UNCONFIRMED" not in result.content[0].text

    asyncio.run(exercise())
