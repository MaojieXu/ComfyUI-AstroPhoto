import asyncio

import pytest
from tests.support.application import INSTANCE, LOCAL, RUNTIME
from tests.support.equipment import CAMERA
from tests.support.http import http_app, request


def test_device_crud_and_usage(tmp_path):
    async def exercise():
        async with http_app(tmp_path) as (http, headers):
            first = await request(http, headers, "POST", "/equipment", 201, json={**CAMERA, "specifications": {"cfa_pattern": "Mono"}})
            path = "/equipment/" + str(first["id"])
            assert first["row_version"] == 1 and first["notes"] is None
            assert await request(http, headers, "GET", path) == first
            await request(http, headers, "POST", "/equipment", 201, json={**CAMERA, "name": "Backup"})
            newest = await request(http, headers, "GET", "/equipment?limit=1")
            assert newest["items"][0]["name"] == "Backup"
            await request(http, headers, "GET", "/equipment?direction=wrong", 422)
            exact = await request(http, headers, "GET", "/equipment?exact_name=BACKUP&status=all")
            assert [row["name"] for row in exact["items"]] == ["Backup"]
            page = await request(http, headers, "GET", "/equipment?type=camera&limit=1&sort=name&direction=asc")
            assert page["total"] == 2 and page["items"][0]["name"] == "Backup" and "notes" not in page["items"][0]
            last = await request(
                http,
                headers,
                "GET",
                "/equipment",
                params={"type": "camera", "sort": "name", "direction": "asc", "after": page["next_cursor"]},
            )
            assert last["next_cursor"] is None and last["items"][0]["id"] == first["id"]
            updated = await request(http, headers, "PATCH", path, json={"expected_version": 1, "specifications": {"cfa_pattern": None}})
            assert updated["specifications"] == {} and updated["row_version"] == 2
            assert await request(http, headers, "PATCH", path, json={"expected_version": 2, "notes": None}) == updated
            usage = await request(http, headers, "GET", path + "/usage?relation=equipment_setup")
            assert usage == {"counts": {"equipment_setup": 0}, "items": [], "next_cursor": None}
            impact = await request(http, headers, "GET", path + "/deletion-impact")
            delete = {"expected_version": 2, "confirmation": impact["confirmation"]}
            await request(http, headers, "DELETE", path, 204, json=delete)
            assert (await request(http, headers, "GET", path, 404))["code"] == "RESOURCE_NOT_FOUND"

    asyncio.run(exercise())


@pytest.mark.parametrize("path", ["/equipment", "/equipment-setups"])
def test_storage_identity_and_input_boundary(tmp_path, path):
    async def exercise():
        async with http_app(tmp_path) as (http, headers):
            for denied in (
                {},
                {"X-AstroPhoto-Agent": "1"},
                {**headers, "Origin": "https://invalid.example"},
                {**headers, "X-AstroPhoto-Agent": "1"},
            ):
                error = await request(http, denied, "POST", path, 403, json={})
                assert error["code"] == "UNAUTHORIZED_EQUIPMENT_OPERATION"
            for key in (INSTANCE, RUNTIME):
                missing = {k: v for k, v in headers.items() if k != key}
                assert (await request(http, missing, "GET", path, 422))["code"] == "INVALID_REQUEST"
                for invalid in ({**headers, key: "wrong"}, {**headers, key: ""}, [*headers.items(), (key, headers[key])]):
                    assert (await request(http, invalid, "GET", path, 409))["code"] == "TARGET_INSTANCE_MISMATCH"
            for suffix in (
                "?limit=1&limit=2",
                "?limit=1.0",
                "/bad",
                "/0",
                "/01",
                "/-1",
                "/1.5",
                "/9007199254740992",
                "/12345678-1234-1234-1234-123456789abc",
                "?private-value=abc",
            ):
                error = await request(http, headers, "GET", path + suffix, 422)
                assert error["code"] == "INVALID_REQUEST" and "private-value" not in str(error)
            assert (await request(http, headers, "POST", path, 422))["code"] == "INVALID_REQUEST"
            assert (await request(http, headers, "GET", path, 422, json={}))["code"] == "INVALID_REQUEST"
            exclusive = await request(http, headers, "GET", path + "?q=private-value&exact_name=Main", 422)
            assert exclusive["details"] == {
                "location": "query",
                "validation_type": "search_exclusive",
                "related_fields": ["q", "exact_name"],
            }
            assert "private-value" not in str(exclusive)
            invalid = await request(http, headers, "GET", path + "?after=bad", 422)
            assert invalid["code"] == "EQUIPMENT_VALIDATION_FAILED" and invalid["details"] == {"fields": {"after": "invalid_cursor"}}
            assert (await request(http, headers, "GET", path))["total"] == 0

    asyncio.run(exercise())


@pytest.mark.parametrize("groups", [(), ("equipment",), ("equipment_setups",), ("equipment", "equipment_setups")])
def test_capabilities_follow_installed_groups(tmp_path, groups):
    async def exercise():
        async with http_app(tmp_path, groups) as (http, headers):
            status = await request(http, LOCAL, "GET", "/status")
            assert status["capabilities"] == {name: {"available": True} for name in groups}
            for key in ("equipment", "equipment_setups"):
                response = await http.get("/astrophoto/v1/" + key.replace("_", "-"), headers=headers)
                assert response.status == (200 if key in groups else 404)

    asyncio.run(exercise())


def test_unavailable_storage_keeps_declared_capabilities(tmp_path):
    (tmp_path / "foreign").touch()

    async def exercise():
        async with http_app(tmp_path) as (http, headers):
            status = await request(http, LOCAL, "GET", "/status")
            capabilities = status["capabilities"]
            assert {
                "equipment",
                "equipment_setups",
                "assets",
                "asset_edit",
                "asset_frame_exclusion",
                "asset_relations",
                "asset_import",
                "tasks",
                "asset_append",
                "asset_library_copy",
            } <= capabilities.keys()
            assert all(value == {"available": False, "reason_code": "storage_unavailable"} for value in capabilities.values())
            for path in ("/equipment", "/equipment-setups"):
                assert (await request(http, headers, "GET", path, 503))["code"] == "STORAGE_NOT_OPEN"
            browser = {**headers, "Sec-Fetch-Site": "same-origin"}
            assert (await request(http, browser, "GET", "/assets", 503))["code"] == "STORAGE_NOT_OPEN"

    asyncio.run(exercise())
