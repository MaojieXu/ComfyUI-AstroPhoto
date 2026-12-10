import asyncio
import json
import warnings
import pytest

from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from pydantic.json_schema import PydanticJsonSchemaWarning

from astrophoto_mcp.api.equipment.client import resolve
from astrophoto_mcp.tools.equipment import register_equipment
from astrophoto_mcp.tools.equipment_groups import register_equipment_groups


@pytest.fixture(autouse=True)
def bind_fake_target(monkeypatch):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance-1']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)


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
        if path.endswith('/resolve'):
            return self.train if kind == 'train' else self.item
        if kind in ('equipment_update', 'train_update'):
            changes = body['changes']
            self.last_body = changes
            if kind == 'equipment_update':
                before = dict(self.item)
                self.item = {**self.item, **changes}
                return {'before': before, 'after': self.item,
                        'changed': [k for k in changes if before.get(k) != self.item.get(k)],
                        'cleared': [k for k in changes if before.get(k) != self.item.get(k) and self.item.get(k) is None]}
            before = dict(self.train)
            self.train = {**self.train, **changes}
            return {'before': before, 'after': self.train,
                    'changed': [k for k in changes if before.get(k) != self.train.get(k)],
                    'cleared': [k for k in changes if before.get(k) != self.train.get(k) and self.train.get(k) in (None, [])]}
        if kind == 'train':
            if self.last_body.get('filter_names') == ['Camera']:
                raise ToolError('EQUIPMENT_TYPE_MISMATCH: backend rejected a camera in the filter role')
            self.train = {**self.train, **body}
            return self.train
        self.item = {**self.item, **body}
        return self.item


def test_equipment_resolution_uses_one_pinned_backend_request():
    class TrackingAPI(FakeAPI):
        async def request(self, method, path, kind, *, body=None, **kwargs):
            assert (method, path, kind, body, kwargs['expected_instance']) == (
                'POST', 'equipment/resolve', 'equipment', {'name': 'Camera'}, 'instance-1')
            return self.item
    assert asyncio.run(resolve(TrackingAPI(), 'equipment', 'Camera', expected_instance='instance-1'))['name'] == 'Camera'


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
        register_equipment(server, api)
        register_equipment_groups(server, api)
        async with Client(server) as client:
            await client.call_tool('optical_train_create', {'name': 'New', 'camera': 'Camera'})
        assert api.seen == [('optical-trains', 'instance-1')]
        assert api.last_body['camera_name'] == 'Camera' and 'camera_id' not in api.last_body
    asyncio.run(exercise())


def test_equipment_resolution_rejects_wrong_name():
    class ChangedAPI(FakeAPI):
        async def request(self, *_args, **_kwargs):
            return {**self.item, 'name': 'Renamed'}
    with pytest.raises(ToolError, match='INVALID_RESPONSE'):
        asyncio.run(resolve(ChangedAPI(), 'equipment', 'Camera'))


def test_schema_offers_creation_without_edit_or_presets():
    async def exercise():
        api = FakeAPI()
        with warnings.catch_warnings():
            warnings.simplefilter('error', PydanticJsonSchemaWarning)
            server = FastMCP('test')
            register_equipment(server, api)
            register_equipment_groups(server, api)
        async with Client(server) as client:
                tools = {tool.name: tool for tool in await client.list_tools()}
                schema = tools['equipment_create'].input_schema
                assert set(schema['required']) == {'equipment_type', 'name', 'product_name'}
                assert schema['properties']['equipment_type']['enum'] == [
                    'camera', 'primary_optics', 'optical_accessory', 'filter', 'other']
                assert 'notes' not in schema['required']
                list_schema = tools['equipment_list'].input_schema['properties']
                assert list_schema['sort_by']['enum'] == ['name_asc', 'name_desc', 'created_desc', 'updated_desc']
                assert {tool for tool in tools if tool.startswith('optical_train_revision')} == set()
                assert not any(name in tools for name in ('equipment_update', 'optical_train_update'))
                assert not any(name.startswith('equipment_preset_') for name in tools)
                result = await client.call_tool('equipment_get', {'name': ' CAMERA '})
                assert json.loads(result.content[0].text)['name'] == 'Camera'
                await client.call_tool('optical_train_create', {'name': 'New', 'camera': 'Camera'})
                assert api.last_body['camera_name'] == 'Camera'
                result = await client.call_tool('optical_train_create', {'name': 'Bad', 'filters': ['Camera']},
                                                raise_on_error=False)
                assert result.is_error and 'EQUIPMENT_TYPE_MISMATCH' in result.content[0].text
    asyncio.run(exercise())


@pytest.mark.parametrize(('kind', 'impact_tool', 'delete_tool', 'args'), [
    ('equipment', 'equipment_deletion_impact', 'equipment_delete', {'name': 'Camera'}),
    ('train', 'optical_train_deletion_impact', 'optical_train_delete', {'name': 'Group'}),
])
def test_deletion_requires_impact_and_explicit_confirmation(kind, impact_tool, delete_tool, args):
    class ImpactAPI(FakeAPI):
        def __init__(self):
            super().__init__()
            self.deletions = []
        async def request(self, method, path, resource, *, body=None, **kwargs):
            assert kwargs.get('expected_instance') == 'instance-1'
            if resource.endswith('_impact'):
                return {'target': {'id': 'target'}, 'references': {}, 'token': 'a' * 64}
            if method == 'DELETE':
                self.deletions.append((path, body))
                return {'deleted': True}
            return await super().request(method, path, resource, body=body, **kwargs)
    async def exercise():
        api = ImpactAPI()
        server = FastMCP('test')
        register_equipment(server, api)
        register_equipment_groups(server, api)
        register_equipment(server, api)
        register_equipment_groups(server, api)
        async with Client(server) as client:
            preview = (await client.call_tool(impact_tool, args)).data
            code = preview['confirmation']
            denied = await client.call_tool(delete_tool, {**args, 'confirmation': code}, raise_on_error=False)
            assert denied.is_error and 'USER_CONFIRMATION_REQUIRED' in denied.content[0].text
            altered = dict(args)
            altered['camera' if kind == 'preset' else 'name'] = 'Different'
            denied = await client.call_tool(delete_tool, {**altered, 'confirmation': code, 'confirmed': True},
                                            raise_on_error=False)
            assert denied.is_error and 'CONFIRMATION_EXPIRED' in denied.content[0].text
            assert not api.deletions
            result = await client.call_tool(delete_tool, {**args, 'confirmation': code, 'confirmed': True})
            assert result.data['deleted'] is True
            assert api.deletions[0][1] == {'token': 'a' * 64}
    asyncio.run(exercise())


def test_unconfirmed_delete_checks_original_identity_before_reporting():
    class UncertainAPI(FakeAPI):
        def __init__(self):
            super().__init__()
            self.impact_paths = []
        async def request(self, method, path, kind, *, body=None, **kwargs):
            if kind == 'equipment_impact':
                self.impact_paths.append(path)
                return {'target': {'id': self.item['id']}, 'references': {}, 'token': 'a' * 64}
            if method == 'DELETE':
                raise ToolError('TIMEOUT: receipt unavailable')
            return await super().request(method, path, kind, body=body, **kwargs)
    async def exercise():
        api = UncertainAPI()
        server = FastMCP('test')
        register_equipment(server, api)
        register_equipment_groups(server, api)
        register_equipment(server, api)
        register_equipment_groups(server, api)
        async with Client(server) as client:
            preview = (await client.call_tool('equipment_deletion_impact', {'name': 'Camera'})).data
            result = await client.call_tool('equipment_delete', {'name': 'Camera',
                'confirmation': preview['confirmation'], 'confirmed': True}, raise_on_error=False)
            assert result.is_error and 'original target still exists' in result.content[0].text
            assert api.impact_paths == [f'equipment/{api.item["id"]}/deletion-impact'] * 2
    asyncio.run(exercise())
