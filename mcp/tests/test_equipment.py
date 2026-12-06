import asyncio
import json

import httpx
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from astrophoto_mcp.api.equipment.client import EquipmentAPI
from astrophoto_mcp.server import create_server
from mcp.types import Tool


async def business_tools(client):
    categories = (await client.call_tool('list_tool_categories', {})).data['categories']
    pages = [await client.call_tool('list_category_tools', {'category': c['name']}) for c in categories]
    return [Tool.model_validate(item) for page in pages for item in page.data['tools']]

URL = "http://127.0.0.1:8188"
ID = "11111111-1111-4111-8111-111111111111"
FILTER_ID = "22222222-2222-4222-8222-222222222222"
EQUIPMENT = {"id": ID, "equipment_type": "camera", "name": "Camera", "product_name": "Canon",
             "notes": None, "archived_at_utc": None, "row_version": 1, "usage_summary": []}
EXPECTED = {"equipment_list", "equipment_get", "optical_train_list", "optical_train_get",
            }


def test_invalid_json_request_is_rejected_before_transport():
    def unexpected(_request):
        pytest.fail("invalid JSON must not reach the transport")

    api = EquipmentAPI(URL, httpx.MockTransport(unexpected))
    for body in ({"value": object()}, {"value": float("nan")}):
        with pytest.raises(ToolError, match="INVALID_REQUEST"):
            asyncio.run(api.request("POST", "equipment", "equipment", body=body))


@pytest.mark.parametrize('usage', [None, {}, [{'train_id': ID}], [{'train_id': 'bad', 'name': 'Group'}]])
def test_equipment_detail_requires_valid_usage(usage):
    row = {**EQUIPMENT, 'usage_summary': usage}
    api = EquipmentAPI(URL, httpx.MockTransport(lambda _request: httpx.Response(200, json=row)))
    with pytest.raises(ToolError, match='INVALID_RESPONSE'):
        asyncio.run(api.get('equipment/' + ID, 'equipment'))


@pytest.mark.parametrize("failure", [ValueError, TypeError])
def test_internal_transport_errors_are_not_reported_as_invalid_input(failure):
    def broken(_request):
        raise failure("internal transport defect")

    api = EquipmentAPI(URL, httpx.MockTransport(broken))
    with pytest.raises(failure, match="internal transport defect"):
        asyncio.run(api.request("GET", "equipment", "equipment", collection=True))


@pytest.mark.parametrize("summary", [
    {}, {"camera": None, "primary_optics": None, "accessories": [], "filters": [], "others": None},
    {"camera": [], "primary_optics": None, "accessories": [], "filters": [], "others": []},
    {"camera": None, "primary_optics": None, "accessories": ["one", "two"], "filters": [], "others": []},
    {"camera": None, "primary_optics": None, "accessories": [], "filters": [None], "others": []},
])
def test_malformed_train_summary_is_not_treated_as_empty(summary):
    row = {"id": ID, "name": "Group", "status": "draft", "row_version": 1, "summary": summary,
           "camera_id": None, "primary_optics_id": None, "accessory_id": None, "filter_ids": [], "other_ids": []}
    api = EquipmentAPI(URL, httpx.MockTransport(lambda _request: httpx.Response(200, json=row)))
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        asyncio.run(api.get("optical-trains/" + ID, "train"))


def test_train_summary_accepts_real_empty_and_populated_values():
    summary = {"camera": "Camera", "primary_optics": None, "accessories": [], "filters": ["H-alpha"], "others": []}
    row = {"id": ID, "name": "Group", "status": "draft", "row_version": 1, "summary": summary,
           "camera_id": ID, "primary_optics_id": None, "accessory_id": None, "filter_ids": [FILTER_ID], "other_ids": []}
    api = EquipmentAPI(URL, httpx.MockTransport(lambda _request: httpx.Response(200, json=row)))
    assert asyncio.run(api.get("optical-trains/" + ID, "train"))["summary"] == summary


@pytest.mark.parametrize("changes", [
    {"camera_id": "not-uuid"}, {"camera_id": None}, {"filter_ids": None}, {"filter_ids": [FILTER_ID, FILTER_ID]},
    {"filter_ids": []}, {"other_ids": ["not-uuid"]}, {"accessory_id": ID},
])
def test_invalid_train_member_references_do_not_reach_tools(changes):
    summary = {"camera": "Camera", "primary_optics": None, "accessories": [], "filters": ["H-alpha"], "others": []}
    row = {"id": ID, "name": "Group", "status": "draft", "row_version": 1, "summary": summary,
           "camera_id": ID, "primary_optics_id": None, "accessory_id": None, "filter_ids": [FILTER_ID], "other_ids": []}
    row.update(changes)
    api = EquipmentAPI(URL, httpx.MockTransport(lambda _request: httpx.Response(200, json=row)))
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        asyncio.run(api.get("optical-trains/" + ID, "train"))


def test_missing_train_member_field_is_not_interpreted_as_empty():
    row = {"id": ID, "name": "Group", "status": "draft", "row_version": 1,
           "summary": {"camera": None, "primary_optics": None, "accessories": [], "filters": [], "others": []},
           "camera_id": None, "primary_optics_id": None, "accessory_id": None, "filter_ids": []}
    api = EquipmentAPI(URL, httpx.MockTransport(lambda _request: httpx.Response(200, json=row)))
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        asyncio.run(api.get("optical-trains/" + ID, "train"))


@pytest.mark.parametrize("page", [
    {"items": [], "next": None}, {"items": [], "next": None, "total": True},
    {"items": [], "next": None, "total": -1}, {"items": [EQUIPMENT], "next": None, "total": 0},
    {"items": [], "next": "", "total": 0},
])
def test_invalid_equipment_pagination_is_not_treated_as_complete(page):
    api = EquipmentAPI(URL, httpx.MockTransport(lambda _request: httpx.Response(200, json=page)))
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        asyncio.run(api.get("equipment", "equipment", collection=True, paged=True))


def test_equipment_deletion_rechecks_original_target_after_server_error(tmp_path):
    requests_seen = []
    impact = {'target': EQUIPMENT, 'references': {'trains': [], 'assets': [], 'attributes': [], 'presets': []},
              'token': 'a' * 64}

    def respond(request):
        requests_seen.append((request.method, request.url.path))
        if request.url.path == '/astrophoto/v1/status':
            return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
                'runtime': {'routes_registered': True}, 'data_home': str(tmp_path),
                'storage_instance_id': 'instance', 'storage': {'status': 'ready'}})
        if request.url.path == '/astrophoto/v1/equipment/resolve':
            return httpx.Response(200, json=EQUIPMENT)
        if request.method == 'DELETE':
            return httpx.Response(500, json={'error': {'code': 'STORAGE_UNAVAILABLE'}})
        return httpx.Response(200, json=impact)

    async def exercise():
        async with Client(create_server(URL, transport=httpx.MockTransport(respond))) as client:
            preview = (await client.call_tool('equipment_deletion_impact', {'name': 'Camera'})).data
            result = await client.call_tool('equipment_delete', {
                'name': 'Camera', 'confirmation': preview['confirmation'], 'confirmed': True,
            }, raise_on_error=False)
            assert result.is_error and 'DELETION_UNCONFIRMED' in result.content[0].text
            assert 'the original target still exists' in result.content[0].text

    asyncio.run(exercise())
    assert requests_seen[-2:] == [('DELETE', '/astrophoto/v1/equipment/' + ID),
                                  ('GET', '/astrophoto/v1/equipment/' + ID + '/deletion-impact')]


def test_read_tools_schema_permissions_and_adapter(monkeypatch):

    def mock(request):
        if request.url.path == '/astrophoto/v1/status':
            return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
                'runtime': {'routes_registered': True}, 'data_home': '/test', 'storage_instance_id': 'test-instance',
                'capabilities': {'assets': {'available': True}, 'equipment': {'available': True}}})
        assert request.headers["X-AstroPhoto-Agent"] == "1"
        assert "X-AstroPhoto-Local" not in request.headers and request.method == "GET"
        assert request.url.path == "/astrophoto/v1/equipment"
        assert request.url.params["type"] == "camera" and request.url.params["archived"] == "all"
        return httpx.Response(200, json={"items": [EQUIPMENT], "next": None, "total": 1})

    async def exercise():
        async with Client(create_server(URL, transport=httpx.MockTransport(mock))) as client:
            tools = {tool.name: tool for tool in await business_tools(client)}
            assert EXPECTED | {"version", "connection_status", "equipment_create", "equipment_delete"} <= set(tools)
            assert tools["equipment_get"].input_schema["required"] == ["name"]
            assert tools["equipment_get"].annotations.read_only_hint
            result = await client.call_tool("equipment_list", {"equipment_type": "camera", "archive_filter": "all"})
            assert not result.is_error
            assert json.loads(result.content[0].text)["items"][0]["name"] == "Camera"

    asyncio.run(exercise())


@pytest.mark.parametrize("url", ["http://localhost:8188", "http://192.0.2.1", URL + "/proxy", URL])
def test_nondirect_host_keeps_base_tools(url):

    async def exercise():
        async with Client(create_server(url)) as client:
            names = {tool.name for tool in await business_tools(client)}
            if url in (URL, "http://localhost:8188"):
                assert EXPECTED <= names
            else:
                assert names == {"version", "connection_status"}

    asyncio.run(exercise())


@pytest.mark.parametrize("failure", ["403", "404", "500", "503", "timeout", "bad-json", "bad-shape", "redirect"])
def test_invalid_or_denied_backend_is_mcp_error(monkeypatch, failure):

    def mock(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("timeout", request=request)
        if failure == "bad-json":
            return httpx.Response(200, text="bad")
        if failure == "bad-shape":
            return httpx.Response(200, json={"items": []})
        if failure == "redirect":
            return httpx.Response(302, headers={"Location": "https://example.invalid"})
        return httpx.Response(int(failure), json={"error": {"code": "TEST_ERROR"}})

    async def exercise():
        async with Client(create_server(URL, transport=httpx.MockTransport(mock))) as client:
            result = await client.call_tool("equipment_get", {"name": "Camera"}, raise_on_error=False)
            assert result.is_error

    asyncio.run(exercise())




def test_validation_reasons_filter_untrusted_fields(monkeypatch):
    unsafe_detail = "untrusted message with spaces"

    def mock(request):
        assert request.headers["X-AstroPhoto-Agent"] == "1"
        assert request.url.path == "/astrophoto/v1/equipment"
        return httpx.Response(422, json={"error": {
            "code": "EQUIPMENT_VALIDATION_FAILED",
            "details": {"fields": {"name": "duplicate", "notes": unsafe_detail}},
        }})

    async def exercise():
        async with Client(create_server(URL, transport=httpx.MockTransport(mock))) as client:
            result = await client.call_tool("equipment_create", {
                "equipment_type": "camera", "name": "Camera", "product_name": "Canon",
            }, raise_on_error=False)
            assert result.is_error
            text = result.content[0].text
            assert "NAME_ALREADY_EXISTS" in text and "name=duplicate" in text
            assert unsafe_detail not in text

    asyncio.run(exercise())


def test_preset_response_rejects_wrong_camera_identity():
    preset = {'id': FILTER_ID, 'camera_id': FILTER_ID, 'exposure_seconds': 30.0, 'iso': None,
              'gain': None, 'offset': None, 'binning': None, 'readout_mode': None,
              'temperature_c': None, 'created_at_utc': '2026-01-01T00:00:00Z'}
    api = EquipmentAPI(URL, httpx.MockTransport(lambda _request: httpx.Response(200, json={'items': [preset]})))
    with pytest.raises(ToolError, match='INVALID_RESPONSE'):
        asyncio.run(api.request('GET', f'equipment/{ID}/presets', 'presets'))
