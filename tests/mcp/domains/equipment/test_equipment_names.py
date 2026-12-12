"""The equipment tool faces stay stable while their source moves to the shared service."""

import asyncio
import warnings

import pytest

from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from pydantic.json_schema import PydanticJsonSchemaWarning

from astrophoto.mcp.tools.equipment import register_equipment


def test_schema_offers_creation_without_edit_or_presets(host_services):
    item = {"id": "11111111-1111-4111-8111-111111111111", "name": "Camera",
            "equipment_type": "camera", "product_name": "Canon", "notes": "old",
            "row_version": 1, "usage_summary": []}
    services = host_services(item)

    async def exercise():
        with warnings.catch_warnings():
            warnings.simplefilter('error', PydanticJsonSchemaWarning)
            server = FastMCP('test')
            register_equipment(server, services)
        async with Client(server) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            schema = tools['equipment_create'].input_schema
            assert set(schema['required']) == {'equipment_type', 'name', 'product_name'}
            assert schema['properties']['equipment_type']['enum'] == [
                'camera', 'primary_optics', 'optical_accessory', 'filter', 'other']
            assert 'notes' not in schema['required']
            list_schema = tools['equipment_list'].input_schema['properties']
            assert list_schema['sort_by']['enum'] == ['name_asc', 'name_desc', 'created_desc', 'updated_desc']
            assert {tool for tool in tools if tool.startswith('equipment_group_revision')} == set()
            assert not any(name in tools for name in ('equipment_update', 'equipment_group_update'))
            assert not any(name.startswith('equipment_preset_') for name in tools)
            result = await client.call_tool('equipment_get', {'name': ' CAMERA '})
            assert result.data['name'] == 'Camera'

    asyncio.run(exercise())
    assert services.calls == [('resolve', '11111111-1111-4111-8111-111111111111', 'equipment', ' CAMERA ')]


def test_resolution_rejects_a_different_name(host_services):
    """A record whose name differs from the request is refused instead of silently projected."""
    services = host_services({"id": "11111111-1111-4111-8111-111111111111", "name": "Renamed",
                              "equipment_type": "camera", "product_name": "Canon", "usage_summary": []})

    async def exercise():
        server = FastMCP('test')
        register_equipment(server, services)
        async with Client(server) as client:
            await client.call_tool('equipment_get', {'name': 'Camera'})

    with pytest.raises(ToolError, match='INVALID_RESPONSE'):
        asyncio.run(exercise())
