import asyncio
from types import SimpleNamespace

import pytest
import httpx
from fastmcp.exceptions import ToolError
from fastmcp import Client

from astrophoto_mcp.api.status import target_binding
from astrophoto_mcp.protocol.pagination import load_page, save_page
from astrophoto_mcp.server import create_server


class Context:
    def __init__(self, server, *, protocol='2026-07-28', transport='stdio'):
        self.fastmcp = server
        self.transport = transport
        self.request_context = SimpleNamespace(protocol_version=protocol)
        self.state = {}

    async def get_state(self, key):
        return self.state.get(key)

    async def set_state(self, key, value):
        self.state[key] = value


def test_handles_bind_to_tool_instance_and_object():
    async def run():
        ctx = Context(SimpleNamespace())
        page = await save_page(ctx, 'library_list', ['host', 'instance'], {}, {'limit': 1},
                               {'items': ['first'], 'next_cursor': 'long-internal-cursor'})
        handle = page['continue_with']
        assert page['returned'] == 1 and page['has_more'] and 'next_cursor' not in page
        args, cursor = await load_page(ctx, handle, 'library_list', ['host', 'instance'], {})
        assert args == {'limit': 1} and cursor == 'long-internal-cursor'
        for tool, target, identity in [('other', ['host', 'instance'], {}),
                                       ('library_list', ['host', 'other'], {}),
                                       ('library_list', ['host', 'instance'], {'collection': 'other'})]:
            with pytest.raises(ToolError, match='CONTINUATION_EXPIRED'):
                await load_page(ctx, handle, tool, target, identity)
        from astrophoto_mcp.protocol.pagination import page_arguments
        with pytest.raises(ToolError, match='CONTINUATION_MISMATCH'):
            page_arguments({'limit': 2, 'continue_with': handle}, {'limit': 50})
        args2, cursor2 = await load_page(Context(ctx.fastmcp, transport='streamable-http'), handle, 'library_list', ['host', 'instance'], {})
        assert args2 == args and cursor2 == cursor
    asyncio.run(run())


def test_all_eight_tool_schemas_use_short_continuation():
    async def run():
        async with Client(create_server('http://127.0.0.1:8188'), mode='legacy') as client:
            found = {}
            for category in ('equipment', 'equipment_groups', 'library', 'projects'):
                response = await client.call_tool('list_category_tools', {'category': category})
                found.update({t['name']: t['inputSchema'] for t in response.data['tools']})
            for name in ('equipment_list', 'optical_train_list', 'library_list',
                         'library_list_subframes', 'library_inspect_folder', 'library_find_calibration',
                         'project_list', 'project_get'):
                assert 'continue_with' in found[name]['properties'], name
                assert 'cursor' not in found[name]['properties'], name
    asyncio.run(run())


@pytest.mark.parametrize('tool,first,repeat', [
    ('equipment_list', {'limit': 1}, {}),
    ('optical_train_list', {'limit': 1}, {}),
    ('library_list', {'limit': 1}, {}),
    ('library_list_subframes', {'collection_name': 'Lights', 'limit': 1}, {'collection_name': 'Lights'}),
    ('library_inspect_folder', {'folder_path': '/data', 'limit': 1}, {'folder_path': '/data'}),
    ('library_find_calibration', {'collection_name': 'Lights', 'limit': 1}, {'collection_name': 'Lights'}),
    ('project_list', {'limit': 1}, {}),
    ('project_get', {'project_name': 'M31', 'limit': 1}, {'project_name': 'M31'}),
])
def test_each_listing_uses_short_continuation(monkeypatch, tool, first, repeat):
    from astrophoto_mcp.operations.equipment import groups as equipment_groups, records as equipment_records
    from astrophoto_mcp.operations.projects import tree as project_tree
    from astrophoto_mcp.api.library.client import LibraryClient, LibraryAPI
    from astrophoto_mcp.api.projects.client import ProjectAPI

    async def listing(api, kind, query='', archive='active', sort='name_asc', cursor=None, limit=50, equipment_type=None, expected_instance=None):
        assert expected_instance == 'instance-1'
        row = {'name': 'first' if cursor is None else 'second', 'equipment_type': 'camera', 'product_name': 'camera',
               'summary': {'camera': None, 'primary_optics': None, 'accessories': [], 'filters': [], 'others': []}}
        return {'items': [row], 'total': 2, 'next': 'backend-cursor' if cursor is None else None}

    async def page(self, route, params, cursor, limit, *, body=None, expected_instance=None):
        assert expected_instance == 'instance-1'
        name = 'first' if cursor is None else 'second'
        resource_id = '12345678-1234-4123-8123-123456789abc' if cursor is None else '87654321-1234-4123-8123-123456789abc'
        if route == 'source-folder':
            items = [name]
        elif route.endswith('/files'):
            items = [{'id': resource_id, 'collection_id': 'abcdef01-1234-4123-8123-123456789abc',
                      'file_name': name, 'file_path': '/data/' + name, 'size_bytes': 1}]
        elif route == 'calibration_master':
            items = [{'name': name, 'id': resource_id, 'revision': 1, 'asset_type': 'master_frame', 'master_type': 'dark', 'filter_state': 'unknown', 'filter_id': None, 'equipment_train_id': None, 'status': 'unknown', 'comparison': {
                'iso': {'status': 'unknown', 'actual': None, 'expected': None},
            }}]
        elif route.startswith('projects/'):
            items = [{'name': name, 'kind': 'folder'}]
        elif route == 'projects':
            items = [{'name': name, 'id': resource_id, 'revision': 1}]
        else:
            items = [{'name': name, 'id': resource_id, 'revision': 1, 'asset_type': 'image_result', 'filter_state': 'unknown', 'filter_id': None, 'equipment_train_id': None}]
        result = {'items': items, 'next_cursor': 'backend-cursor' if cursor is None else None}
        if route.startswith('projects/'):
            result['project'] = {'id': project_id[0], 'name': 'M31', 'revision': 1}
        return result

    async def project_call(self, method, route, *, params=None, body=None, expected_instance=None):
        assert method == 'GET' and route == 'projects' and expected_instance == 'instance-1'
        if 'expected_project_id' in params and params['expected_project_id'] != project_id[0]:
            raise ToolError('REVISION_CONFLICT: replaced project')
        after = params.get('after')
        return {'project': {'id': project_id[0], 'name': 'M31', 'revision': 1},
                'target': None, 'items': [{'name': 'second' if after else 'first', 'kind': 'folder'}],
                'next': None if after else '87654321-1234-4123-8123-123456789abc'}

    async def find_name(client, name, kind=None, **kwargs):
        return {'id': 'abcdef01-1234-4123-8123-123456789abc', 'name': name, 'revision': 1, 'asset_type': 'subframe_collection', 'frame_type': 'light', 'calibration_state': 'unknown', 'count': 0, 'filter_state': 'unknown', 'filter_id': None, 'equipment_train_id': None}

    async def catalog_request(self, method, route, *, params=None, **kwargs):
        assert route == 'calibration_master'
        after = params.get('after')
        name = 'second' if after else 'first'
        ident = '87654321-1234-4123-8123-123456789abc' if after else '12345678-1234-4123-8123-123456789abc'
        return {'items': [{'name': name, 'id': ident, 'revision': 1, 'asset_type': 'master_frame',
                           'master_type': 'dark', 'filter_state': 'unknown', 'filter_id': None,
                           'equipment_train_id': None, 'status': 'unknown', 'warnings': [],
                           'comparison': {'iso': {'status': 'unknown', 'actual': None, 'expected': None}}}],
                'collection_id': 'abcdef01-1234-4123-8123-123456789abc',
                'next': None if after else '87654321-1234-4123-8123-123456789abc'}

    async def library_request(self, method, route, *, body=None, params=None, expected_instance=None, import_receipt=False):
        assert route == 'named/subframes'
        after = body.get('after')
        name = 'second' if after else 'first'
        ident = '87654321-1234-4123-8123-123456789abc' if after else '12345678-1234-4123-8123-123456789abc'
        return 200, {'items': [{'id': ident, 'collection_id': 'abcdef01-1234-4123-8123-123456789abc',
                                'file_name': name, 'file_path': '/data/' + name, 'size_bytes': 1}],
                     'collection_id': 'abcdef01-1234-4123-8123-123456789abc',
                     'next': None if after else '87654321-1234-4123-8123-123456789abc'}

    monkeypatch.setattr(LibraryAPI, 'catalog_request', catalog_request)
    monkeypatch.setattr(LibraryAPI, 'library_request', library_request)
    project_id = ['abcdef01-1234-4123-8123-123456789abc']
    async def project_record(client, name, expected_instance=None):
        assert expected_instance == 'instance-1'
        return {'id': project_id[0], 'name': name, 'revision': 1}

    async def probe(url, transport=None, *, session=None):
        return True, SimpleNamespace(has_library=True, storage_instance_id='instance-1')

    monkeypatch.setattr(equipment_records, 'listing', listing)
    monkeypatch.setattr(equipment_groups, 'listing', listing)
    monkeypatch.setattr(LibraryClient, 'page', page)
    monkeypatch.setattr(ProjectAPI, 'page', page)
    monkeypatch.setattr(ProjectAPI, 'call', project_call)
    monkeypatch.setattr(project_tree, 'project_record', project_record)
    monkeypatch.setattr('astrophoto_mcp.api.status.inspect_host', probe)

    async def run():
        def unexpected_request(request):
            pytest.fail(f"unexpected HTTP call in isolated test: {request.method} {request.url.path}")

        async with Client(create_server('http://127.0.0.1:8188', transport=httpx.MockTransport(unexpected_request)),
                          mode='legacy') as client:
            first_page = (await client.call_tool(tool, first)).data
            assert first_page['has_more'] and first_page['returned'] == 1
            if tool == 'project_get':
                project_id[0] = 'abcdef02-1234-4123-8123-123456789abc'
                replaced = await client.call_tool(tool, {**repeat, 'continue_with': first_page['continue_with']}, raise_on_error=False)
                assert replaced.is_error
                project_id[0] = 'abcdef01-1234-4123-8123-123456789abc'
            next_page = (await client.call_tool(tool, {**repeat, 'continue_with': first_page['continue_with']})).data
            assert not next_page['has_more'] and next_page['returned'] == 1
            assert first_page['items'] != next_page['items']
            wrong = await client.call_tool(tool, {**repeat, 'continue_with': first_page['continue_with'], 'limit': 50}, raise_on_error=False)
            assert wrong.is_error
    asyncio.run(run())


def test_same_address_new_instance_cannot_resume():
    instance = ['one']
    def respond(request):
        return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
            'runtime': {'routes_registered': True}, 'data_home': '/data',
            'storage_instance_id': instance[0], 'capabilities': {'assets': {'available': True},
                                                                'equipment': {'available': True}}})
    async def run():
        ctx = Context(SimpleNamespace())
        api = SimpleNamespace(base_url='http://127.0.0.1:8188', transport=httpx.MockTransport(respond))
        target = await target_binding(api)
        page = await save_page(ctx, 'library_list', target, {}, {'limit': 1}, {'items': [1], 'next_cursor': 'cursor'})
        instance[0] = 'two'
        with pytest.raises(ToolError, match='CONTINUATION_EXPIRED'):
            await load_page(ctx, page['continue_with'], 'library_list', await target_binding(api), {})
    asyncio.run(run())


def test_instance_identity_is_forwarded_to_paged_requests():
    from astrophoto_mcp.api.library.client import LibraryClient
    from astrophoto_mcp.api.equipment.client import listing

    class API:
        async def catalog_request(self, method, route, **kwargs):
            assert kwargs['expected_instance'] == 'instance-1'
            return {'items': [], 'next': None}

        async def get(self, path, kind, **kwargs):
            assert kwargs['expected_instance'] == 'instance-1'
            return {'items': [], 'next': None}

    async def run():
        api = API()
        await LibraryClient(api).page('assets', {}, None, 10, expected_instance='instance-1')
        await listing(api, 'equipment', expected_instance='instance-1')
    asyncio.run(run())
