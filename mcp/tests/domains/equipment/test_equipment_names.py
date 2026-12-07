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
                'POST', 'equipment/resolve', 'equipment', {'name': 'Camera', 'include_archived': False}, 'instance-1')
            return self.item
    assert asyncio.run(resolve(TrackingAPI(), 'equipment', 'Camera', expected_instance='instance-1'))['name'] == 'Camera'


def test_equipment_update_pins_backend_write():
    class SwitchedAPI(FakeAPI):
        async def request(self, method, path, kind, **kwargs):
            assert path == 'equipment/by-name/update' and kwargs['expected_instance'] == 'instance-1'
            raise ToolError('TARGET_INSTANCE_MISMATCH: changed')
    async def exercise():
        server = FastMCP('test')
        api = SwitchedAPI()
        register_equipment(server, api)
        register_equipment_groups(server, api)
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


def test_schema_and_optional_update():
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


def test_technical_fields_and_presets_use_pinned_camera():
    class PresetAPI(FakeAPI):
        def __init__(self):
            super().__init__()
            self.calls = []
        async def request(self, method, path, kind, *, body=None, **kwargs):
            self.calls.append((method, path, kind, body, kwargs.get('expected_instance')))
            if kind == 'presets':
                return {'items': []}
            if kind == 'preset_result':
                return {'preset': {'id': '22222222-2222-4222-8222-222222222222'}, 'created': False}
            if kind == 'preset':
                return {'deleted': True}
            return await super().request(method, path, kind, body=body, **kwargs)
    async def exercise():
        api = PresetAPI()
        server = FastMCP('test')
        register_equipment(server, api)
        register_equipment_groups(server, api)
        register_equipment(server, api)
        register_equipment_groups(server, api)
        async with Client(server) as client:
            updated = await client.call_tool('equipment_update', {'name': 'Camera',
                'technical_fields': {'pixel_size_um': 3.76, 'sensor_model': None}})
            assert updated.data['pixel_size_um'] == 3.76
            assert api.last_body == {'pixel_size_um': 3.76, 'sensor_model': None}
            await client.call_tool('equipment_preset_list', {'camera': 'Camera'})
            created = await client.call_tool('equipment_preset_create', {'camera': 'Camera',
                'parameters': {'temperature_c': -10, 'gain': 100}})
            assert created.data['created'] is False
            deleted = await client.call_tool('equipment_preset_delete', {'camera': 'Camera',
                'preset_id': '22222222-2222-4222-8222-222222222222'}, raise_on_error=False)
            assert deleted.is_error and 'CONFIRMATION_REQUIRED' in deleted.content[0].text
        preset_calls = [call for call in api.calls if call[2] in ('presets', 'preset_result', 'preset')]
        assert [call[0] for call in preset_calls] == ['GET', 'POST']
        assert all(call[4] == 'instance-1' for call in preset_calls)
        assert preset_calls[1][3] == {'gain': 100.0, 'temperature_c': -10.0}
    asyncio.run(exercise())


@pytest.mark.parametrize(('kind', 'impact_tool', 'delete_tool', 'args'), [
    ('equipment', 'equipment_deletion_impact', 'equipment_delete', {'name': 'Camera'}),
    ('train', 'optical_train_deletion_impact', 'optical_train_delete', {'name': 'Group'}),
    ('preset', 'equipment_preset_deletion_impact', 'equipment_preset_delete',
     {'camera': 'Camera', 'preset_id': '22222222-2222-4222-8222-222222222222'}),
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
