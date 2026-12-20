"""The equipment tools call the bound business service and keep their projection."""

import asyncio
import json

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError

from astrophoto.core.errors import WriteUnconfirmed
from astrophoto.mcp.server import create_server
from astrophoto.mcp.tools.equipment import register_equipment
from tests.mcp.support import HOST_INSTANCE, HOST_URL

ID = HOST_INSTANCE
FILTER_ID = "22222222-2222-4222-8222-222222222222"
EQUIPMENT = {"id": ID, "equipment_type": "camera", "name": "Camera", "product_name": "Canon",
             "notes": None, "row_version": 1, "usage_summary": []}
TRAIN = {"id": FILTER_ID, "name": "Group", "notes": None, "row_version": 1,
         "summary": {"camera": "Camera", "primary_optics": None, "accessories": [], "filters": [], "others": []}}
EXPECTED = {"equipment_list", "equipment_get", "equipment_group_list", "equipment_group_get",
            "equipment_deletion_impact", "equipment_update", "equipment_group_update", "equipment_create", "equipment_delete",
            "equipment_group_create", "equipment_group_delete", "equipment_group_deletion_impact"}
IMPACT = {"target": EQUIPMENT, "references": {"trains": [], "assets": [], "attributes": []}, "token": "b" * 64}


@pytest.mark.parametrize("tool,kind", [("equipment_update", "equipment"), ("equipment_group_update", "train")])
@pytest.mark.parametrize("damaged", [True, False])
def test_update_checks_both_names_without_replaying_the_write(host_services, tool, kind, damaged):
    services = host_services()
    calls = []

    async def update(target, body):
        calls.append((target, body))
        if damaged:
            return {"after": {}}
        raise WriteUnconfirmed("WRITE_UNCONFIRMED")

    services.equipment.update = update

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            result = await client.call_tool(tool, {"name": "Before", "new_name": "After"}, raise_on_error=False)
            assert result.is_error and "UPDATE_UNCONFIRMED" in result.content[0].text
            assert "Before" in result.content[0].text and "After" in result.content[0].text

    asyncio.run(exercise())
    assert calls == [(kind, {"name": "Before", "changes": {"name": "After"}})]


def test_equipment_list_projects_the_bound_page(host_services):
    services = host_services(EQUIPMENT)

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            assert tools["equipment_list"].input_schema["properties"]["sort_by"]["enum"] == [
                "name_asc", "name_desc", "created_desc", "updated_desc"]
            assert tools["equipment_get"].input_schema["required"] == ["name"]
            assert tools["equipment_get"].annotations.read_only_hint
            result = await client.call_tool("equipment_list", {"equipment_type": "camera"})
            assert not result.is_error
            assert json.loads(result.content[0].text)["items"][0]["name"] == "Camera"

    asyncio.run(exercise())
    assert services.calls == [("page", "equipment",
                               {"q": "", "sort": "name_asc", "limit": 50, "after": None, "type": "camera"})]


def test_group_tools_project_members_and_names(host_services):
    services = host_services(TRAIN)

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            created = await client.call_tool("equipment_group_create", {
                "name": "Group", "camera": "Camera", "filters": ["Ha"]})
            assert created.data["camera"] == "Camera"
            read = await client.call_tool("equipment_group_get", {"name": "Group"})
            assert read.data["name"] == "Group"
            page = await client.call_tool("equipment_group_list", {})
            assert page.data["items"][0]["name"] == "Group"

    asyncio.run(exercise())
    kinds = [call[0] + ":" + call[1] for call in services.calls]
    assert kinds == ["create:train", "resolve:train", "page:train"]
    assert services.calls[0][2] == {"name": "Group", "notes": None, "camera_name": "Camera",
                                    "primary_optics_name": None, "accessory_name": None,
                                    "filter_names": ["Ha"], "other_names": []}


def test_equipment_create_sends_the_technical_fields(host_services):
    services = host_services(EQUIPMENT)

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            result = await client.call_tool("equipment_create", {
                "equipment_type": "camera", "name": "Camera", "product_name": "Canon",
                "technical_fields": {"pixel_size_um": 3.76}})
            assert result.data["name"] == "Camera"

    asyncio.run(exercise())
    assert services.calls == [("create", "equipment", {
        "equipment_type": "camera", "name": "Camera", "product_name": "Canon", "notes": None,
        "pixel_size_um": 3.76})]


@pytest.mark.parametrize("wrong_target", [False, True])
def test_equipment_deletion_rechecks_the_original_target_after_an_unconfirmed_write(host_services, wrong_target):
    from astrophoto.core.errors import FailureEvidence, WriteUnconfirmed

    services = host_services(EQUIPMENT, impact=IMPACT,
                             failures={"delete": WriteUnconfirmed(
                                 "DATABASE_INVALID",
                                 diagnostic=FailureEvidence("execute_database_query", "read_failed"))})

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            preview = (await client.call_tool("equipment_deletion_impact", {"name": "Camera"})).data
            assert preview["confirmation"]
            if wrong_target:
                services.impact_result = {**IMPACT, "target": {**EQUIPMENT, "id": FILTER_ID}}
            result = await client.call_tool("equipment_delete", {
                "name": "Camera", "confirmation": preview["confirmation"], "confirmed": True,
            }, raise_on_error=False)
            assert result.is_error and "DELETION_UNCONFIRMED" in result.content[0].text
            expected = "could not be verified" if wrong_target else "the original target still exists"
            assert expected in result.content[0].text

    asyncio.run(exercise())
    assert services.calls == [("resolve", "equipment", "Camera"),
                              ("impact", "equipment", ID),
                              ("delete", "equipment", ID, "b" * 64),
                              ("impact", "equipment", ID)]


def test_equipment_delete_stops_on_a_rejected_write(host_services):
    from astrophoto.core.errors import StorageError

    services = host_services(EQUIPMENT, impact=IMPACT,
                             failures={"delete": StorageError("EQUIPMENT_NOT_FOUND")})

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            preview = (await client.call_tool("equipment_deletion_impact", {"name": "Camera"})).data
            result = await client.call_tool("equipment_delete", {
                "name": "Camera", "confirmation": preview["confirmation"], "confirmed": True,
            }, raise_on_error=False)
            assert result.is_error and result.content[0].text.startswith("EQUIPMENT_NOT_FOUND:")

    asyncio.run(exercise())
    assert services.calls == [("resolve", "equipment", "Camera"),
                              ("impact", "equipment", ID),
                              ("delete", "equipment", ID, "b" * 64)]


def test_equipment_deletion_requires_impact_and_explicit_confirmation(host_services):

    services = host_services(EQUIPMENT, impact=IMPACT)

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            with pytest.raises(ToolError, match="CONFIRMATION_REQUIRED"):
                await client.call_tool("equipment_delete", {"name": "Camera", "confirmed": True})
            preview = (await client.call_tool("equipment_deletion_impact", {"name": "Camera"})).data
            with pytest.raises(ToolError, match="USER_CONFIRMATION_REQUIRED"):
                await client.call_tool("equipment_delete", {"name": "Camera",
                                                            "confirmation": preview["confirmation"]})
            with pytest.raises(ToolError, match="CONFIRMATION_EXPIRED"):
                await client.call_tool("equipment_delete", {"name": "Other",
                                                            "confirmation": preview["confirmation"],
                                                            "confirmed": True})

    asyncio.run(exercise())


def test_validation_reasons_filter_untrusted_fields(host_services):
    from astrophoto.core.errors import StorageError

    unsafe = "untrusted message with spaces"
    services = host_services(failure=StorageError(
        "EQUIPMENT_VALIDATION_FAILED", details={"fields": {"name": "duplicate", "notes": unsafe}}))

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            result = await client.call_tool("equipment_create", {
                "equipment_type": "camera", "name": "Camera", "product_name": "Canon",
            }, raise_on_error=False)
            text = result.content[0].text
            assert "NAME_ALREADY_EXISTS" in text and "name=duplicate" in text
            assert unsafe not in text

    asyncio.run(exercise())


def test_equipment_get_refuses_a_host_without_the_shared_service():
    async def exercise():
        server = create_server(HOST_URL)
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool("equipment_get", {"name": "Camera"}, raise_on_error=False)
            assert result.is_error and "HOST_NOT_BOUND" in result.content[0].text

    asyncio.run(exercise())


def test_nondirect_host_keeps_the_offline_tool_faces(business_tools):
    async def exercise():
        async with Client(create_server(HOST_URL)) as client:
            assert EXPECTED <= {tool.name for tool in await business_tools(client)}
        async with Client(create_server("http://localhost:8188")) as client:
            assert EXPECTED <= {tool.name for tool in await business_tools(client)}
        async with Client(create_server("http://192.0.2.1")) as client:
            assert not await business_tools(client)
        async with Client(create_server(HOST_URL + "/proxy")) as client:
            assert {tool.name for tool in await business_tools(client)} == set()

    asyncio.run(exercise())


def test_equipment_get_reads_through_the_injected_host_service(host_services):
    """A same-instance read goes through the bound service and never calls the HTTP resolve route."""
    services = host_services({**EQUIPMENT, "pixel_size_um": 3.76})

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            return (await client.call_tool("equipment_get", {"name": "camera"})).data

    item = asyncio.run(exercise())
    assert item["name"] == "Camera" and item["pixel_size_um"] == 3.76
    assert item["equipment_groups"] == []
    assert services.calls == [("resolve", "equipment", "camera")]


def test_equipment_get_does_not_retry_over_http_after_a_domain_failure(host_services):
    from astrophoto.core.errors import StorageError

    services = host_services(failures={"resolve": StorageError("EQUIPMENT_NOT_FOUND")})

    async def exercise():
        server = create_server(HOST_URL, services=services)
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool("equipment_get", {"name": "Camera"}, raise_on_error=False)
            assert result.is_error and result.content[0].text.startswith("EQUIPMENT_NOT_FOUND:")

    asyncio.run(exercise())
    assert services.calls == [("resolve", "equipment", "Camera")]


def test_equipment_get_reports_storage_evidence(host_services):
    """A library closed during the request keeps its evidence in the tool error and the run log."""
    from astrophoto.core.errors import FailureEvidence, StorageError

    services = host_services(failure=StorageError(
        "STORAGE_NOT_OPEN",
        diagnostic=FailureEvidence("require_storage", "storage_not_open")))
    events = []

    async def exercise():
        server = create_server(HOST_URL, services=services, event_sink=events.append)
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool("equipment_get", {"name": "Camera"}, raise_on_error=False)
            return result.content[0].text

    text = asyncio.run(exercise())
    assert text.startswith("STORAGE_NOT_OPEN:")
    assert "stage=require_storage" in text and "reason_code=storage_not_open" in text
    recorded = [event for event in events if event["attrs"].get("tool_name") == "equipment_get"]
    assert recorded[-1]["error_code"] == "STORAGE_NOT_OPEN"
    assert recorded[-1]["stage"] == "require_storage"


def test_a_committed_create_with_a_bad_receipt_is_reported_as_unconfirmed(host_services):
    from pydantic import ValidationError

    services = host_services(EQUIPMENT)

    async def bad_create(kind, body):
        services.calls.append(("create", kind, body))
        raise ValidationError.from_exception_data("DeviceDetail", [])

    services.equipment = services
    services.create = bad_create

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            result = await client.call_tool("equipment_create", {
                "equipment_type": "camera", "name": "Camera", "product_name": "Canon",
            }, raise_on_error=False)
            assert result.is_error and result.content[0].text.startswith("CREATE_UNCONFIRMED:")
            assert "equipment_get(name='Camera')" in result.content[0].text

    asyncio.run(exercise())
    assert services.calls[0][0] == "create"


@pytest.mark.parametrize("tool,args", [
    ("equipment_list", {}),
    ("equipment_group_list", {}),
    ("equipment_deletion_impact", {"name": "Camera"}),
    ("equipment_create", {"equipment_type": "camera", "name": "Camera", "product_name": "P"}),
    ("equipment_update", {"name": "Camera", "notes": "Edited"}),
    ("equipment_group_update", {"name": "Group", "notes": "Edited"}),
    ("equipment_delete", {"name": "Camera", "confirmation": "X", "confirmed": True}),
    ("equipment_group_get", {"name": "Group"}),
    ("equipment_group_deletion_impact", {"name": "Group"}),
    ("equipment_group_create", {"name": "Group"}),
    ("equipment_group_delete", {"name": "Group", "confirmation": "X", "confirmed": True}),
])
def test_every_migrated_tool_refuses_an_unbound_host(tool, args):
    async def exercise():
        server = create_server(HOST_URL)
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool(tool, args, raise_on_error=False)
            assert result.is_error and "HOST_NOT_BOUND" in result.content[0].text

    asyncio.run(exercise())


def test_a_committed_group_create_with_a_bad_receipt_is_reported_as_unconfirmed(host_services):
    from pydantic import ValidationError

    services = host_services(TRAIN)

    async def bad_create(kind, body):
        services.calls.append(("create", kind, body))
        raise ValidationError.from_exception_data("TrainDetail", [])

    services.create = bad_create

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            result = await client.call_tool("equipment_group_create", {"name": "Group"}, raise_on_error=False)
            assert result.is_error and result.content[0].text.startswith("CREATE_UNCONFIRMED:")
            assert "equipment_group_get(name='Group')" in result.content[0].text

    asyncio.run(exercise())


def test_a_closed_library_is_not_reported_as_an_unconfirmed_delete(host_services):
    from astrophoto.core.errors import StorageError

    services = host_services(EQUIPMENT, impact=IMPACT,
                             failures={"delete": StorageError("STORAGE_NOT_OPEN")})

    async def exercise():
        server = FastMCP("test")
        register_equipment(server, services)
        async with Client(server) as client:
            preview = (await client.call_tool("equipment_deletion_impact", {"name": "Camera"})).data
            result = await client.call_tool("equipment_delete", {
                "name": "Camera", "confirmation": preview["confirmation"], "confirmed": True,
            }, raise_on_error=False)
            assert result.is_error and result.content[0].text.startswith("STORAGE_NOT_OPEN:")
            assert "DELETION_UNCONFIRMED" not in result.content[0].text

    asyncio.run(exercise())
    assert [call[0] for call in services.calls] == ["resolve", "impact", "delete"]
