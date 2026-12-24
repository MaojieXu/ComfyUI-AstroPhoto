"""Production HTTP and Streamable HTTP tools share one binding and event sink."""

import asyncio
import json
from threading import Barrier

import psycopg
import pytest
from tests.support.application import INSTANCE, RUNTIME
from tests.support.equipment import CAMERA, call
from tests.support.http import request
from tests.support.mcp import failure
from tests.support.postgres import open_postgres_connection
from tests.support.runtime_http import opened

from astrophoto.api.router import BASE
from astrophoto.host.events import RESOURCE_CHANGED
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.setups import EquipmentSetupService


def test_bidirectional_visibility_scopes_and_confirmations(tmp_path, monkeypatch):
    events = []

    async def exercise():
        async with opened(tmp_path, monkeypatch, lambda name, data: events.append(data) if name == RESOURCE_CHANGED else None) as (
            http,
            mcp,
            h,
        ):
            expected = {"scope": "equipment", "runtime_id": h[RUNTIME], "instance_id": h[INSTANCE]}
            item = await request(http, h, "POST", "/equipment", 201, json=CAMERA)
            key = item["id"]
            assert await call(mcp, "get", id=key) == item
            updated = await call(mcp, "update", id=key, expected_version=1, name="Updated")
            assert await request(http, h, "GET", "/equipment/" + str(key)) == updated
            assert events == [expected] * 2
            await call(mcp, "create", name="Backup", product_name="Model", equipment_type="camera")
            page = await request(http, h, "GET", "/equipment?limit=1&sort=name&direction=asc")
            first = await call(mcp, "list", limit=1, sort="name", direction="asc")
            assert first["items"] == page["items"]
            assert isinstance(page["next_cursor"], str) and type(first["next_cursor"]) is int
            last = await call(mcp, "list", after=first["next_cursor"], sort="name", direction="asc")
            assert last["items"][0]["id"] == key and last["next_cursor"] is None
            group = await call(mcp, "setup_create", name="Night", camera_id=key)
            path = "/equipment-setups/" + str(group["id"])
            assert await request(http, h, "GET", path) == group
            await call(mcp, "update", id=key, expected_version=2, status="inactive")
            assert not (await request(http, h, "GET", path))["availability"]["available"]
            await request(http, h, "PATCH", "/equipment/" + str(key), json={"expected_version": 3, "status": "active"})
            assert (await call(mcp, "setup_get", id=group["id"]))["availability"]["available"]
            impact = await request(http, h, "GET", path + "/deletion-impact")
            assert isinstance(impact["confirmation"], str)
            await request(http, h, "DELETE", path, 204, json={"expected_version": 1, "confirmation": impact["confirmation"]})
            impact = await call(mcp, "deletion_impact", id=key)
            assert type(impact["confirmation"]) is int
            assert await call(mcp, "delete", id=key, expected_version=4, confirmation=impact["confirmation"]) == {"id": key}
            assert events == [expected] * 8

    asyncio.run(exercise())


@pytest.mark.parametrize("resource", ["device", "setup", "delete"])
def test_cross_protocol_competition(tmp_path, monkeypatch, resource):
    events = []

    async def exercise():
        async with opened(tmp_path, monkeypatch, lambda name, data: events.append(data) if name == RESOURCE_CHANGED else None) as (
            http,
            mcp,
            h,
        ):
            camera = await call(mcp, "create", **CAMERA)
            data = {"expected_version": 1, "notes": "HTTP"}
            method = "PATCH"
            if resource == "setup":
                item = await call(mcp, "setup_create", camera_id=camera["id"], name="Night")
                accessory = await call(mcp, "create", name="Reducer", equipment_type="optical_accessory", product_name="Model")
                path = "/equipment-setups/" + str(item["id"])
                name = "equipment_setup_update"
                args = {"id": item["id"], "expected_version": 1, "optical_accessory_ids": [accessory["id"]]}
            else:
                path = "/equipment/" + str(camera["id"])
                name = "equipment_update"
                args = {"id": camera["id"], "expected_version": 1, "notes": "MCP"}
            if resource == "delete":
                impact = await request(http, h, "GET", path + "/deletion-impact")
                method = "DELETE"
                data = {"expected_version": 1, "confirmation": impact["confirmation"]}
                name = "equipment_setup_create"
                args = {"name": "Night", "camera_id": camera["id"]}

            barrier = Barrier(2, timeout=5)

            def synchronize(cls, operation):
                original = getattr(cls, operation)

                def race(self, *args, **kwargs):
                    barrier.wait()
                    return original(self, *args, **kwargs)

                monkeypatch.setattr(cls, operation, race)

            if resource == "delete":
                synchronize(EquipmentProfileService, "delete_equipment_profile")
                synchronize(EquipmentSetupService, "create_setup_profile")
            else:
                synchronize(
                    EquipmentSetupService if resource == "setup" else EquipmentProfileService,
                    "update_setup_profile" if resource == "setup" else "update_equipment_profile",
                )
            events.clear()
            response, result = await asyncio.gather(
                http.request(method, BASE + path, headers=h, json=data),
                mcp.call_tool("call_tool", {"name": name, "arguments": args}, raise_on_error=False),
            )
            assert len(events) == 1
            if resource == "delete":
                if response.status == 204:
                    assert result.is_error and json.loads(result.content[0].text)["error"]["details"]["fields"] == {
                        "camera_id": "missing_equipment"
                    }
                    assert (await call(mcp, "setup_list"))["total"] == 0
                else:
                    assert response.status == 409 and (await response.json())["error"]["details"] == {"reason": "in_use"}
                    assert not result.is_error
                    assert (await call(mcp, "get", id=camera["id"]))["usage_summary"][0]["id"] == result.structured_content["id"]
            else:
                assert response.status in (200, 409) and result.is_error == (response.status == 200)
                conflict = json.loads(result.content[0].text) if result.is_error else await response.json()
                assert conflict["error"]["code"] == "REVISION_CONFLICT" and conflict["request_id"]
                winner = await response.json() if result.is_error else result.structured_content
                winner.pop("request_id", None)
                assert winner["row_version"] == 2 and await request(http, h, "GET", path) == winner

    asyncio.run(exercise())


def test_history_conflict_matches_both_protocols(tmp_path, monkeypatch):
    async def exercise():
        """Exercise the same conflict through HTTP and MCP."""
        async with opened(tmp_path, monkeypatch, lambda *_: None) as (http, mcp, h):
            camera = await call(mcp, "create", **CAMERA)
            other = await call(mcp, "create", **{**CAMERA, "name": "Backup"})
            group = await call(mcp, "setup_create", camera_id=camera["id"], name="Night")
            with open_postgres_connection(tmp_path, is_write_enabled=True) as db:
                db.execute("UPDATE equipment_setups SET first_used_at_utc=created_at_utc WHERE equipment_profile_id=%s", (group["id"],))
                db.commit()
            patch = {"expected_version": 1, "camera_id": other["id"]}
            http_error = await request(http, h, "PATCH", "/equipment-setups/" + str(group["id"]), 409, json=patch)
            mcp_error = await failure(
                mcp, "call_tool", {"name": "equipment_setup_update", "arguments": {**patch, "id": group["id"]}}, "REVISION_CONFLICT"
            )
            assert http_error["code"] == mcp_error["code"]
            assert http_error["details"] == mcp_error["details"] == {"reason": "save_as_required"}
            assert "equipment_setup_create" in mcp_error["message"]

    asyncio.run(exercise())


def test_mcp_receipt_loss_keeps_http_lookup_id(tmp_path, monkeypatch):
    original = EquipmentProfileService.create_equipment_profile

    def create(self, data):
        def lost(connection):
            """Simulate a missing commit receipt."""
            connection.commit()
            raise psycopg.OperationalError("lost receipt")

        with monkeypatch.context() as patch:
            patch.setattr(self.database_transaction_manager._database_write_engine.dialect, "do_commit", lost)
            return original(self, data)

    monkeypatch.setattr(EquipmentProfileService, "create_equipment_profile", create)

    async def exercise():
        async with opened(tmp_path, monkeypatch, lambda *_: None) as (http, mcp, h):
            error = await failure(mcp, "call_tool", {"name": "equipment_create", "arguments": CAMERA}, "WRITE_UNCONFIRMED")
            assert "original instance" in error["message"] and "Do not replay" in error["message"]
            item = await request(http, h, "GET", "/equipment/" + str(error["details"]["resource_id"]))
            assert item["name"] == CAMERA["name"] and (await call(mcp, "list"))["total"] == 1

    asyncio.run(exercise())
