import asyncio
import json

from fastmcp import Client
from tests.support.application import application
from tests.support.equipment import CAMERA, call
from tests.support.mcp import category_definitions, failure

from astrophoto.mcp.discovery import Catalog
from astrophoto.mcp.operations import equipment
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server


async def reject(client, name, arguments, expected):
    return await failure(client, "call_tool", {"name": "equipment_" + name, "arguments": arguments}, expected)


def test_official_discovery_and_strict_arguments(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            assert {t.name for t in await client.list_tools()} == {
                "usage_guide",
                "list_tool_categories",
                "list_category_tools",
                "call_tool",
            }
            categories = (await client.call_tool("list_tool_categories", {})).structured_content["categories"]
            assert {item["name"] for item in categories} == {"equipment", "assets"}
            assert all(set(item) == {"name", "description"} for item in categories)
            tools = await category_definitions(client, "equipment")
            assert len(tools) == 14 and "MISSING" not in json.dumps(tools)
            by_name = {t["name"]: t for t in tools}
            for prefix in ("equipment_", "equipment_setup_"):
                for suffix in ("list", "get", "create", "update", "usage", "deletion_impact", "delete"):
                    tool = by_name[prefix + suffix]
                    assert tool["annotations"] == {
                        "readOnlyHint": suffix in {"list", "get", "usage", "deletion_impact"},
                        "openWorldHint": False,
                    }
                    assert tool["outputSchema"]["type"] == "object"
                    schema = tool["inputSchema"]
                    if suffix in {"get", "usage", "deletion_impact"}:
                        assert schema["oneOf"] == [{"required": ["id"]}, {"required": ["name"]}]
                    if suffix not in {"create", "list"}:
                        assert schema["properties"]["id"]["type"] == "integer"
                    await failure(client, prefix + suffix, {}, "UNKNOWN_TOOL")
                patch = by_name[prefix + "update"]["inputSchema"]
                assert set(patch["required"]) == {"id", "expected_version"}
                assert patch["properties"]["name"]["type"] == "string"
                assert {"type": "null"} in patch["properties"]["notes"]["anyOf"]
                assert ("relation" in by_name[prefix + "usage"]["inputSchema"]["properties"]) == (prefix == "equipment_")
                for extra in ({}, {"name": None}, {"body": {"name": "New"}}):
                    await failure(
                        client,
                        "call_tool",
                        {"name": prefix + "update", "arguments": {"id": 99999, "expected_version": 1, **extra}},
                        "INVALID_REQUEST",
                    )
            await reject(client, "list", {"limit": "50"}, "INVALID_REQUEST")
            await reject(client, "create", {**CAMERA, "private-value": "private-value"}, "INVALID_REQUEST")
            assert (await call(client, "list")) == {"items": [], "total": 0, "next_cursor": None}

    asyncio.run(exercise())


def test_crud_error_details_and_no_sensitive_logging(tmp_path, caplog):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            item = await call(client, "create", **CAMERA)
            key = item["id"]
            assert await call(client, "get", id=key) == item
            duplicate = await reject(client, "create", CAMERA, "EQUIPMENT_CONFLICT")
            assert duplicate["details"] == {"reason": "name_taken"}
            assert all(term in duplicate["message"] for term in ("equipment_list", "status=all", "exact_name"))
            bad = await reject(client, "setup_create", {"camera_id": 99999, "name": "private-value"}, "EQUIPMENT_VALIDATION_FAILED")
            assert bad["details"] == {"fields": {"camera_id": "missing_equipment"}}
            group = await call(client, "setup_create", name="Night", camera_id=key)
            group_id = group["id"]
            duplicate = await reject(client, "setup_create", {"name": "Night", "camera_id": key}, "EQUIPMENT_CONFLICT")
            assert "equipment_setup_list" in duplicate["message"]
            assert (await call(client, "setup_list", exact_name="NIGHT"))["items"][0]["id"] == group_id
            assert (await call(client, "setup_list", exact_name=CAMERA["name"]))["total"] == 0
            assert (await call(client, "setup_list", q="ASI2600"))["items"][0]["id"] == group_id
            assert (await call(client, "setup_usage", id=group_id))["counts"] == {}
            await reject(client, "setup_usage", {"id": group_id, "relation": "equipment_setup"}, "INVALID_REQUEST")
            assert (await call(client, "usage", id=key, relation="equipment_setup"))["items"][0]["id"] == group_id
            assert "confirmation" not in await call(client, "deletion_impact", id=key)
            edited = await call(client, "setup_update", id=group_id, expected_version=1, notes="Note")
            assert edited == await call(client, "setup_get", id=group_id)
            await call(client, "update", id=key, expected_version=1, status="inactive")
            inactive = await reject(client, "setup_create", {"camera_id": key, "name": "Copy"}, "EQUIPMENT_CONFLICT")
            assert inactive["details"] == {"reason": "inactive_member"}
            spare = await call(client, "create", **{**CAMERA, "name": "Spare"})
            other = await call(client, "deletion_impact", id=spare["id"])
            for prefix, target in (("setup_", group_id), ("", key)):
                impact = await call(client, prefix + "deletion_impact", id=target)
                args = {"id": target, "expected_version": impact["row_version"]}
                assert type(impact["confirmation"]) is int
                await reject(client, prefix + "delete", {**args, "confirmation": "private-value"}, "INVALID_REQUEST")
                error = await reject(client, prefix + "delete", {**args, "confirmation": other["confirmation"]}, "EQUIPMENT_CONFLICT")
                assert error["details"] == {"reason": "confirmation_invalid"}
                assert f"equipment_{prefix}deletion_impact" in error["message"]
                assert await call(client, prefix + "delete", confirmation=impact["confirmation"], **args) == {"id": target}
                await reject(client, prefix + "get", {"id": target}, "RESOURCE_NOT_FOUND")

    asyncio.run(exercise())
    assert "private-value" not in caplog.text + "".join(path.read_text(encoding="utf8") for path in (tmp_path / "logs").glob("*.jsonl"))


def test_model_error_recovery_uses_only_declared_fields(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            patch = {"id": 1, "expected_version": 1}
            for prefix in ("", "setup_"):
                for action, args, reason, pair in [
                    ("get", {}, "target_required", ["id", "name"]),
                    ("usage", {"id": 1, "name": "private-value"}, "target_exclusive", ["id", "name"]),
                    ("list", {"q": "private-value", "exact_name": "A"}, "search_exclusive", ["q", "exact_name"]),
                    ("update", patch, "empty_patch", None),
                ]:
                    error = await reject(client, prefix + action, args, "INVALID_REQUEST")
                    assert error["details"]["validation_type"] == reason
                    assert error["details"].get("related_fields") == pair
                    assert error["message"] != error["code"]
            non_camera = {**CAMERA, "equipment_type": "filter", "specifications": {}}
            for action, args, reason, pair in [
                ("setup_create", {"name": "A"}, "camera_required", ["camera_id", "camera"]),
                ("setup_update", {**patch, "filters": [], "filter_ids": []}, "selector_exclusive", ["filter_ids", "filters"]),
                ("create", non_camera, "camera_only", ["equipment_type", "specifications"]),
            ]:
                error = await reject(client, action, args, "INVALID_REQUEST")
                assert error["details"] == {"validation_type": reason, "related_fields": pair}
            unknown = await reject(client, "list", {"private-value": "private-value"}, "INVALID_REQUEST")
            assert unknown["details"] == {"validation_type": "extra_forbidden"}

    asyncio.run(exercise())


def test_permissions_rechecked_after_discovery(tmp_path):
    async def exercise():
        async with application(tmp_path) as app:
            rights = {"visible": True, "read": True, "write": False}
            operations = equipment.operations(
                app, visible=lambda: rights["visible"], can_read=lambda: rights["read"], can_write=lambda: rights["write"]
            )
            async with Client(create_server(Catalog({"equipment": "Equipment"}, operations))) as client:
                assert (await client.call_tool("list_tool_categories", {})).structured_content["categories"]
                await reject(client, "create", CAMERA, "UNAUTHORIZED_STORAGE_OPERATION")
                assert (await call(client, "list"))["total"] == 0
                rights["read"] = False
                await reject(client, "list", {}, "UNAUTHORIZED_STORAGE_OPERATION")
                rights["visible"] = False
                assert (await client.call_tool("list_tool_categories", {})).structured_content == {"categories": []}
                await failure(client, "list_category_tools", {"category": "equipment"}, "UNKNOWN_CATEGORY")
                await reject(client, "create", CAMERA, "UNKNOWN_TOOL")

    asyncio.run(exercise())


def test_unavailable_storage_is_not_a_permission_error(tmp_path):
    (tmp_path / "foreign").touch()

    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            await reject(client, "list", {}, "STORAGE_NOT_OPEN")

    asyncio.run(exercise())


def test_natural_names_only_select_read_targets(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            device = await call(client, "create", **{**CAMERA, "name": "Straße"})
            group = await call(client, "setup_create", name="Straße", camera="STRASSE")
            await call(client, "update", id=device["id"], expected_version=1, status="inactive")
            numbered = await call(client, "create", **{**CAMERA, "name": str(device["id"])})
            assert (await call(client, "get", name=numbered["name"]))["id"] == numbered["id"] != device["id"]
            for prefix, record in (("", device), ("setup_", group)):
                key = record["id"]
                assert type(key) is int and key > 0
                for action in ("get", "usage", "deletion_impact"):
                    operation = prefix + action
                    by_name = await call(client, operation, name=" STRASSE ")
                    by_id = await call(client, operation, id=key)
                    if by_name.get("allowed"):
                        assert by_name.pop("confirmation") and by_id.pop("confirmation")
                    assert by_name == by_id
                for invalid in ({}, {"id": key, "name": "Straße"}, {"id": True}, {"id": 0}, {"id": str(key)}, {"id": 2**53}, {"name": " "}):
                    await reject(client, prefix + "get", invalid, "INVALID_REQUEST")
                await reject(client, prefix + "get", {"name": "Stra"}, "RESOURCE_NOT_FOUND")
                await reject(client, prefix + "update", {"name": "Straße", "expected_version": 1}, "INVALID_REQUEST")
                await reject(client, prefix + "delete", {"name": "Straße", "expected_version": 1, "confirmation": "x"}, "INVALID_REQUEST")

    asyncio.run(exercise())
