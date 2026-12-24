import asyncio

from tests.support.equipment import CAMERA
from tests.support.http import http_app, request


def test_setup_and_device_constraints(tmp_path):
    async def exercise():
        async with http_app(tmp_path) as (http, h):
            camera = await request(http, h, "POST", "/equipment", 201, json=CAMERA)
            device = "/equipment/" + str(camera["id"])
            prefix = "/equipment-setups"
            data = {"camera_id": camera["id"], "name": "Night"}
            for extra, field, reason in [
                ({"camera_id": 99999}, "camera_id", "missing_equipment"),
                ({"filter_ids": [camera["id"]]}, "filter_ids", "duplicate"),
                ({"primary_optics_id": camera["id"], "camera_id": 99999}, "primary_optics_id", "invalid_value"),
            ]:
                error = await request(http, h, "POST", prefix, 422, json={**data, **extra})
                assert error["code"] == "EQUIPMENT_VALIDATION_FAILED" and error["details"]["fields"][field] == reason
            setup = await request(http, h, "POST", prefix, 201, json=data)
            path = prefix + "/" + str(setup["id"])
            assert setup["components"][0]["equipment"]["id"] == camera["id"]
            assert await request(http, h, "GET", path) == setup
            assert (await request(http, h, "GET", prefix + "?q=ASI2600"))["total"] == 1
            assert (await request(http, h, "GET", path + "/usage")) == {"counts": {}, "items": [], "next_cursor": None}
            assert (await request(http, h, "GET", path + "/usage?relation=equipment_setup", 422))["code"] == "INVALID_REQUEST"
            duplicate = await request(http, h, "POST", prefix, 409, json=data)
            assert duplicate["details"] == {"reason": "name_taken"}
            locked = await request(http, h, "PATCH", device, 409, json={"expected_version": 1, "equipment_type": "other"})
            assert locked["details"] == {"reason": "type_locked"}
            blocked = await request(http, h, "GET", device + "/deletion-impact")
            assert blocked["blockers"] == ["equipment_setup"] and "confirmation" not in blocked
            for patch in ({"expected_version": True, "name": "Bad"}, {"expected_version": 1}, {"expected_version": 1, "filter_ids": None}):
                assert (await request(http, h, "PATCH", path, 422, json=patch))["code"] == "INVALID_REQUEST"
            saved = await request(
                http, h, "PATCH", path, json={"expected_version": 1, "notes": "Edited", "primary_optics_id": None, "other_ids": []}
            )
            assert saved["row_version"] == 2
            conflict = await request(http, h, "PATCH", path, 409, json={"expected_version": 1, "notes": "Stale"})
            assert conflict["code"] == "REVISION_CONFLICT" and "details" not in conflict
            impact = await request(http, h, "GET", path + "/deletion-impact")
            bad = await request(http, h, "DELETE", path, 409, json={"expected_version": 2, "confirmation": "private-value"})
            assert bad["details"] == {"reason": "confirmation_invalid"} and "private-value" not in str(bad)
            await request(http, h, "DELETE", path, 204, json={"expected_version": 2, "confirmation": impact["confirmation"]})
            assert (await request(http, h, "GET", device))["type_change_allowed"]

    asyncio.run(exercise())


def test_http_does_not_accept_member_names(tmp_path):
    async def exercise():
        """Reject a name where the HTTP contract requires an ID."""
        async with http_app(tmp_path) as (http, headers):
            item = await request(http, headers, "POST", "/equipment", 201, json=CAMERA)
            data = {"name": "Night", "camera_id": item["id"]}
            await request(http, headers, "POST", "/equipment-setups", 422, json={**data, "filters": []})
            group = await request(http, headers, "POST", "/equipment-setups", 201, json=data)
            await request(
                http,
                headers,
                "PATCH",
                "/equipment-setups/" + str(group["id"]),
                422,
                json={"expected_version": 1, "camera": "Main", "notes": "must not change"},
            )

    asyncio.run(exercise())
