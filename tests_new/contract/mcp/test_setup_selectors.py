"""Equipment name selectors are opt-in per role and limited to MCP writes."""

import asyncio

import pytest
from fastmcp import Client
from pydantic import ValidationError
from tests_new.support.equipment import CAMERA, application, call, http_app, request
from tests_new.support.mcp import failure

from astrophoto_new.mcp.operations.equipment_inputs import SetupUpdateArguments
from astrophoto_new.mcp.registry import build_catalog
from astrophoto_new.mcp.server import create_server
from astrophoto_new.schemas.equipment_setup import SetupCreateSelection

ID = 1


@pytest.mark.parametrize(
    "pair",
    [
        {"camera": "Main", "camera_id": ID},
        {"primary_optics": None, "primary_optics_id": None},
        {"optical_accessories": [], "optical_accessory_ids": []},
        {"filters": ["Ha"], "filter_ids": [ID]},
        {"others": [], "other_ids": [ID]},
    ],
)
def test_exclusive_roles_even_when_empty(pair):
    with pytest.raises(ValidationError):
        SetupCreateSelection.model_validate({"name": "Night", "camera": "Main", **pair})
    with pytest.raises(ValidationError):
        SetupUpdateArguments.model_validate({"id": ID, "expected_version": 1, **pair})


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"camera": " "},
        {"camera": None},
        {"camera": "A", "filters": [None]},
        {"camera": "A", "filter_ids": ["Ha"]},
        {"camera": "A", "others": "X"},
    ],
)
def test_missing_camera_and_invalid_values(data):
    with pytest.raises(ValidationError):
        SetupCreateSelection.model_validate({"name": "Night", **data})


def test_progressive_discovery_and_real_mcp_writes(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            tools = (await client.call_tool("list_category_tools", {"category": "equipment"})).structured_content["tools"]
            schemas = {op["name"]: op["inputSchema"] for op in tools}
            assert len(tools) == 14
            for action in ("equipment_setup_create", "equipment_setup_update"):
                schema = schemas[action]
                assert {"camera", "primary_optics", "optical_accessories", "filters", "others"} <= schema["properties"].keys()
                assert len(schema["allOf"]) == 5
            assert schemas["equipment_setup_create"]["anyOf"] == [{"required": ["camera"]}, {"required": ["camera_id"]}]
            first = await call(client, "create", **CAMERA)
            second = await call(client, "create", **{**CAMERA, "name": "Straße"})
            lens = await call(client, "create", name="Main optic", product_name="Lens", equipment_type="primary_optics")
            group = await call(client, "setup_create", name="Night", camera=" STRASSE ", primary_optics_id=lens["id"])
            assert [row["equipment"]["id"] for row in group["components"]] == [second["id"], lens["id"]]
            assert group["row_version"] == 1
            edited = await call(client, "setup_update", id=group["id"], expected_version=1, camera="main", primary_optics=None)
            assert [row["equipment"]["id"] for row in edited["components"]] == [first["id"]]
            assert edited["row_version"] == 2
            for fields, code, details in [
                ({"camera": "ASI2600"}, "EQUIPMENT_VALIDATION_FAILED", {"camera": "missing_equipment"}),
                ({"camera": "Mai"}, "EQUIPMENT_VALIDATION_FAILED", {"camera": "missing_equipment"}),
                ({"camera": "Main optic"}, "EQUIPMENT_VALIDATION_FAILED", {"camera": "invalid_value"}),
                ({"camera": "Main", "camera_id": first["id"]}, "INVALID_REQUEST", None),
            ]:
                error = await failure(
                    client,
                    "call_tool",
                    {
                        "name": "equipment_setup_update",
                        "arguments": {"id": group["id"], "expected_version": 2, "notes": "must roll back", **fields},
                    },
                    code,
                )
                if details:
                    assert error["details"]["fields"] == details
            assert await call(client, "setup_get", id=group["id"]) == edited

    asyncio.run(exercise())


def test_http_does_not_accept_member_names(tmp_path):
    async def exercise():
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
