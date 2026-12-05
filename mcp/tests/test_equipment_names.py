import asyncio
import json
import warnings
import pytest

from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from pydantic.json_schema import PydanticJsonSchemaWarning

from astrophoto_mcp.clients.equipment import resolve
from astrophoto_mcp.tools.equipment import register_equipment_tools, register_equipment_write_tools


@pytest.fixture(autouse=True)
def bind_fake_target(monkeypatch):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance-1']
    monkeypatch.setattr('astrophoto_mcp.tools.equipment.target_binding', target)


class FakeAPI:
    def __init__(self):
        self.item = {'id': '11111111-1111-4111-8111-111111111111', 'name': 'Camera',
                     'equipment_type': 'camera', 'product_name': 'Canon', 'notes': 'old',
                     'archived_at_utc': None, 'row_version': 1}
        self.last_body = None
        self.train = {'id': '22222222-2222-4222-8222-222222222222', 'name': 'Group', 'notes': 'note',
                      'camera_id': self.item['id'], 'primary_optics_id': None, 'accessory_id': None,
                      'filter_ids': [], 'other_ids': [], 'archived_at_utc': None, 'row_version': 1,
                      'status': 'draft', 'summary': {'camera': 'Camera', 'primary_optics': None,
                                                    'accessories': [], 'filters': [], 'others': []}}

    async def get(self, path, kind, **kwargs):
        if path == 'optical-trains':
            return {'items': [self.train], 'total': 1, 'next': None}
        if path.startswith('optical-trains/'):
            return self.train
        if path == 'equipment':
            return {'items': [self.item], 'total': 1, 'next': None}
        return self.item

    async def request(self, method, path, kind, *, body=None, **kwargs):
        self.last_body = body
        if kind == 'train':
            if self.last_body.get('filter_names') == ['Camera']:
                raise ToolError('EQUIPMENT_TYPE_MISMATCH: backend rejected a camera in the filter role')
            self.train = {**self.train, **body}
            return self.train
        self.item = {**self.item, **body}
        return self.item


def test_equipment_resolution_pins_list_and_detail_to_instance():
    class TrackingAPI(FakeAPI):
        def __init__(self):
            super().__init__()
            self.seen = []
        async def get(self, path, kind, **kwargs):
            self.seen.append((path, kwargs.get('expected_instance'), kwargs.get('params')))
            return await super().get(path, kind, **kwargs)

    async def exercise():
        api = TrackingAPI()
        assert (await resolve(api, 'equipment', 'Camera', expected_instance='instance-1'))['id'] == api.item['id']
        assert api.seen == [('equipment', 'instance-1', {'q': '', 'archived': 'false', 'sort': 'name_asc',
                                                     'limit': '2', 'exact_name': 'Camera'}),
                            ('equipment/' + api.item['id'], 'instance-1', None)]
    asyncio.run(exercise())


def test_equipment_update_stops_if_instance_changes_before_detail():
    class SwitchedAPI(FakeAPI):
        async def get(self, path, kind, **kwargs):
            assert kwargs['expected_instance'] == 'instance-1'
            if path.startswith('equipment/'):
                raise ToolError('TARGET_INSTANCE_MISMATCH: changed')
            return await super().get(path, kind, **kwargs)
        async def request(self, *_args, **_kwargs):
            pytest.fail('must not write after target change')
    async def exercise():
        server = FastMCP('test')
        register_equipment_write_tools(server, SwitchedAPI())
        async with Client(server) as client:
            result = await client.call_tool('equipment_update', {'name': 'Camera', 'new_name': 'New'}, raise_on_error=False)
            assert result.is_error and 'TARGET_INSTANCE_MISMATCH' in result.content[0].text
    asyncio.run(exercise())


def test_train_creation_submits_member_names_to_the_pinned_host():
    class TrackingAPI(FakeAPI):
        def __init__(self):
            super().__init__()
            self.seen = []
        async def get(self, path, kind, **kwargs):
            self.seen.append((path, kwargs.get('expected_instance')))
            return await super().get(path, kind, **kwargs)
        async def request(self, method, path, kind, *, body=None, **kwargs):
            self.seen.append((path, kwargs.get('expected_instance')))
            return await super().request(method, path, kind, body=body, **kwargs)
    async def exercise():
        api = TrackingAPI()
        server = FastMCP('test')
        register_equipment_write_tools(server, api)
        async with Client(server) as client:
            await client.call_tool('optical_train_create', {'name': 'New', 'camera': 'Camera'})
        assert api.seen == [('optical-trains', 'instance-1')]
        assert api.last_body['camera_name'] == 'Camera' and 'camera_id' not in api.last_body
    asyncio.run(exercise())


@pytest.mark.parametrize(('change', 'expected'), [
    ({'id': '22222222-2222-4222-8222-222222222222'}, 'INVALID_RESPONSE'),
    ({'equipment_type': 'filter'}, 'INVALID_RESPONSE'),
    ({'name': 'Renamed'}, 'VERSION_CONFLICT'),
])
def test_equipment_resolution_rejects_changed_detail(change, expected):
    class ChangedAPI(FakeAPI):
        async def get(self, path, kind, **kwargs):
            result = await super().get(path, kind, **kwargs)
            return {**result, **change} if path.startswith('equipment/') else result
    with pytest.raises(ToolError, match=expected):
        asyncio.run(resolve(ChangedAPI(), 'equipment', 'Camera'))


def test_equipment_resolution_rejects_paginated_exact_match():
    class PaginatedAPI(FakeAPI):
        async def get(self, _path, _kind, **kwargs):
            assert kwargs["params"]["exact_name"] == "Camera"
            return {"items": [self.item], "next": "backend-cursor", "total": 2}

    with pytest.raises(ToolError, match="INVALID_RESPONSE: equipment exact-name search is not unique"):
        asyncio.run(resolve(PaginatedAPI(), "equipment", "Camera"))


def test_schema_and_optional_update():
    async def exercise():
        api = FakeAPI()
        with warnings.catch_warnings():
            warnings.simplefilter('error', PydanticJsonSchemaWarning)
            server = FastMCP('test')
            register_equipment_tools(server, api)
            register_equipment_write_tools(server, api)
            async with Client(server) as client:
                tools = {tool.name: tool for tool in await client.list_tools()}
                schema = tools['equipment_create'].input_schema
                assert set(schema['required']) == {'equipment_type', 'name', 'product_name'}
                assert schema['properties']['equipment_type']['enum'] == [
                    'camera', 'primary_optics', 'optical_accessory', 'filter', 'other']
                assert 'notes' not in schema['required']
                list_schema = tools['equipment_list'].input_schema['properties']
                assert list_schema['archive_filter']['enum'] == ['active', 'archived', 'all']
                assert list_schema['sort_by']['enum'] == ['name_asc', 'name_desc', 'created_desc', 'updated_desc']
                assert {tool for tool in tools if tool.startswith('optical_train_revision')} == set()
                equipment_schema = tools['equipment_update'].input_schema
                assert equipment_schema['required'] == ['name']
                assert {'type': 'null'} in equipment_schema['properties']['notes']['anyOf']
                assert 'null' not in str(equipment_schema['properties']['new_name'])
                train_schema = tools['optical_train_update'].input_schema
                assert train_schema['required'] == ['name']
                assert {'type': 'null'} in train_schema['properties']['camera']['anyOf']
                assert 'null' not in str(train_schema['properties']['filters'])
                result = await client.call_tool('equipment_get', {'name': ' CAMERA '})
                assert json.loads(result.content[0].text)['name'] == 'Camera'
                result = await client.call_tool('equipment_update', {'name': 'Camera', 'product_name': 'New'})
                assert 'notes' not in api.last_body
                assert result.data['changed'] == ['product_name'] and result.data['cleared'] == []
                await client.call_tool('equipment_update', {'name': 'Camera', 'notes': 'new note'})
                assert api.last_body['notes'] == 'new note'
                result = await client.call_tool('equipment_update', {'name': 'Camera', 'notes': None})
                assert api.last_body['notes'] is None
                assert result.data['changed'] == ['notes'] and result.data['cleared'] == ['notes']
                invalid = await client.call_tool('equipment_update', {'name': 'Camera', 'new_name': None}, raise_on_error=False)
                assert invalid.is_error
                api.train['filter_ids'] = ['33333333-3333-4333-8333-333333333333']
                await client.call_tool('optical_train_update', {'name': 'Group', 'notes': 'changed'})
                assert api.last_body['notes'] == 'changed' and 'camera_name' not in api.last_body
                assert 'filter_names' not in api.last_body
                await client.call_tool('optical_train_update', {'name': 'Group', 'notes': None})
                assert api.last_body['notes'] is None
                await client.call_tool('optical_train_update', {'name': 'Group', 'camera': None})
                assert api.last_body['camera_name'] is None
                assert 'notes' not in api.last_body
                invalid = await client.call_tool('optical_train_update', {'name': 'Group', 'filters': None}, raise_on_error=False)
                assert invalid.is_error
                await client.call_tool('optical_train_update', {'name': 'Group', 'filters': []})
                assert api.last_body['filter_names'] == []
                await client.call_tool('optical_train_create', {'name': 'New', 'camera': 'Camera'})
                assert api.last_body['camera_name'] == 'Camera'
                result = await client.call_tool('optical_train_create', {'name': 'Bad', 'filters': ['Camera']},
                                                raise_on_error=False)
                assert result.is_error and 'EQUIPMENT_TYPE_MISMATCH' in result.content[0].text
    asyncio.run(exercise())
