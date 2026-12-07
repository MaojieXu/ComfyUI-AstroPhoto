import asyncio

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from astrophoto_mcp.api.errors import HostResponseError
from astrophoto_mcp.tools.projects import register_projects


PROJECT_ID = '12345678-1234-4123-8123-123456789abc'


NODE_ID = '87654321-1234-4123-8123-123456789abc'


ASSET_ID = 'abcdef01-1234-4123-8123-123456789abc'


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'TIMEOUT', 'INVALID_RESPONSE', 'HTTP_500', 'bad_receipt', 'wrong_name'])
def test_project_create_reports_unconfirmed_result(failure):
    from astrophoto_mcp.api.errors import HostResponseError
    class Catalog:
        async def call(self, *_args, **_kwargs):
            if failure in ('NETWORK_ERROR', 'TIMEOUT', 'INVALID_RESPONSE'):
                raise ToolError(failure + ': injected')
            if failure == 'HTTP_500':
                raise HostResponseError('INTERNAL_STORAGE_ERROR: HTTP 500', 500)
            if failure == 'bad_receipt':
                return {'name': 'M31'}
            return {'id': PROJECT_ID, 'name': 'Other', 'revision': 1}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_create', {'name': 'M31'}, raise_on_error=False)
            assert result.is_error and 'PROJECT_CREATE_UNCONFIRMED' in result.content[0].text
    asyncio.run(exercise())


def test_project_create_preserves_explicit_rejection():
    class Catalog:
        async def call(self, *_args, **_kwargs):
            raise ToolError('ASSET_NAME_CONFLICT: rejected')
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_create', {'name': 'M31'}, raise_on_error=False)
            assert result.is_error and 'ASSET_NAME_CONFLICT' in result.content[0].text
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'TIMEOUT', 'INVALID_RESPONSE', 'HTTP_500', 'bad_items', 'bad_node'])
def test_project_create_folders_reports_unconfirmed_result(monkeypatch, failure):
    from astrophoto_mcp.api.errors import HostResponseError
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    class Catalog:
        api = object()
        async def call(self, method, route, **kwargs):
            assert kwargs['expected_instance'] == 'instance'
            if method == 'GET':
                return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
            if failure in ('NETWORK_ERROR', 'TIMEOUT', 'INVALID_RESPONSE'):
                raise ToolError(failure + ': injected')
            if failure == 'HTTP_500':
                raise HostResponseError('INTERNAL_STORAGE_ERROR: HTTP 500', 500)
            return {'items': {} if failure == 'bad_items' else [{'kind': 'image_result', 'name': 'Raw'}]}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_create_folders', {'project_name': 'M31', 'paths': ['/Raw/L']}, raise_on_error=False)
            assert result.is_error and 'PROJECT_FOLDERS_UNCONFIRMED' in result.content[0].text
    asyncio.run(exercise())


def test_project_create_folders_counts_created_parents_and_preserves_rejection(monkeypatch):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    class Catalog:
        api = object()
        async def call(self, method, route, **_kwargs):
            if method == 'GET':
                return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
            if route.endswith('/folders') and self.rejected:
                raise ToolError('REVISION_CONFLICT: rejected')
            return {'items': [{'kind': 'folder', 'name': 'Raw'}, {'kind': 'folder', 'name': 'L'}]}
    async def exercise():
        catalog = Catalog()
        catalog.rejected = False
        server = FastMCP('test')
        register_projects(server, catalog)
        async with Client(server) as client:
            args = {'project_name': 'M31', 'paths': ['/Raw/L']}
            result = await client.call_tool('project_create_folders', args)
            assert result.data['created'] == 2
            catalog.rejected = True
            result = await client.call_tool('project_create_folders', args, raise_on_error=False)
            assert result.is_error and 'REVISION_CONFLICT' in result.content[0].text
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'HTTP_500', 'empty', 'wrong_id', 'wrong_alias', 'wrong_name', 'rejected'])
def test_project_add_assets_checks_write_receipt(monkeypatch, failure):
    from astrophoto_mcp.api.errors import HostResponseError
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    class Catalog:
        api = object()
        async def page(self, *_args, **_kwargs):
            return {'items': [{'id': ASSET_ID, 'name': 'Asset', 'revision': 1, 'asset_type': 'image_result'}], 'next_cursor': None}
        async def call(self, method, route, **_kwargs):
            if method == 'GET':
                return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
            if failure == 'NETWORK_ERROR':
                raise ToolError('NETWORK_ERROR: injected')
            if failure == 'HTTP_500':
                raise HostResponseError('INTERNAL_STORAGE_ERROR: HTTP 500', 500)
            if failure == 'rejected':
                raise ToolError('REVISION_CONFLICT: rejected')
            row = {'kind': 'image_result', 'resource_id': 'bad' if failure == 'wrong_id' else ASSET_ID,
                   'name': 'Other' if failure == 'wrong_alias' else 'Alias',
                   'resource_name': 'Other' if failure == 'wrong_name' else 'Asset',
                   'asset_type': 'master_frame' if failure == 'wrong_type' else 'image_result'}
            return {'items': [] if failure == 'empty' else [row]}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_add_assets', {
                'project_name': 'M31', 'folder_path': '/', 'assets': [{'name': 'Asset', 'alias': 'Alias'}],
            }, raise_on_error=False)
            assert result.is_error
            assert ('REVISION_CONFLICT' if failure == 'rejected' else 'PROJECT_REFERENCES_UNCONFIRMED') in result.content[0].text
    asyncio.run(exercise())


def test_project_update_reports_only_actual_changes_and_clears(monkeypatch):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    class Catalog:
        def __init__(self):
            self.api = object()
            self.row = {'id': PROJECT_ID, 'name': 'M31', 'revision': 1, 'notes': 'old'}
        async def call(self, method, route, *, params=None, body=None, expected_instance=None):
            assert expected_instance == 'instance'
            assert method == 'GET' and route == 'projects'
            return {'project': dict(self.row)}
        async def update(self, route, row, changes, *, expected_instance=None):
            assert expected_instance == 'instance'
            self.row.update(changes)
            self.row['revision'] += 1
            return dict(self.row)
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_update', {'project_name': 'M31', 'notes': None})
            assert result.data['changed'] == ['notes']
            assert result.data['cleared'] == ['notes']
            result = await client.call_tool('project_update', {'project_name': 'M31', 'notes': None})
            assert result.data['changed'] == [] and result.data['cleared'] == []
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'HTTP_500', 'wrong_id', 'wrong_revision', 'wrong_notes', 'rejected'])
def test_project_update_does_not_claim_invalid_receipt(monkeypatch, failure):
    from astrophoto_mcp.api.errors import HostResponseError
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    class Catalog:
        api = object()
        async def call(self, *_args, **_kwargs):
            return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1, 'notes': 'old'}}
        async def update(self, *_args, **_kwargs):
            if failure == 'NETWORK_ERROR':
                raise ToolError('NETWORK_ERROR: injected')
            if failure == 'HTTP_500':
                raise HostResponseError('INTERNAL_STORAGE_ERROR: HTTP 500', 500)
            if failure == 'rejected':
                raise ToolError('REVISION_CONFLICT: rejected')
            return {'id': NODE_ID if failure == 'wrong_id' else PROJECT_ID, 'name': 'M31',
                    'revision': 1 if failure == 'wrong_revision' else 2,
                    'notes': 'old' if failure == 'wrong_notes' else 'new'}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_update', {'project_name': 'M31', 'notes': 'new'}, raise_on_error=False)
            assert result.is_error
            assert ('REVISION_CONFLICT' if failure == 'rejected' else 'PROJECT_UPDATE_UNCONFIRMED') in result.content[0].text
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'HTTP_500', 'wrong_id', 'wrong_parent', 'wrong_name', 'missing_parent', 'missing_resource', 'rejected'])
def test_project_node_update_checks_receipt(monkeypatch, failure):
    from astrophoto_mcp.api.errors import HostResponseError
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    class Catalog:
        api = object()
        async def call(self, _method, route, **_kwargs):
            if route == 'projects':
                return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
            return {'node': {'id': NODE_ID, 'name': 'Folder', 'revision': 1, 'kind': 'folder',
                             'resource_id': None, 'parent_id': None}}
        async def update(self, *_args, **_kwargs):
            if failure == 'NETWORK_ERROR':
                raise ToolError('NETWORK_ERROR: injected')
            if failure == 'HTTP_500':
                raise HostResponseError('INTERNAL_STORAGE_ERROR: HTTP 500', 500)
            if failure == 'rejected':
                raise ToolError('REVISION_CONFLICT: rejected')
            result = {'id': PROJECT_ID if failure == 'wrong_id' else NODE_ID, 'name': 'Other' if failure == 'wrong_name' else 'New',
                      'revision': 2, 'kind': 'folder', 'resource_id': None,
                      'parent_id': PROJECT_ID if failure == 'wrong_parent' else None}
            if failure == 'missing_parent':
                result.pop('parent_id')
            if failure == 'missing_resource':
                result.pop('resource_id')
            return result
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_update_node', {
                'project_name': 'M31', 'path': '/Folder', 'new_name': 'New',
            }, raise_on_error=False)
            assert result.is_error
            assert ('REVISION_CONFLICT' if failure == 'rejected' else 'PROJECT_NODE_UPDATE_UNCONFIRMED') in result.content[0].text
    asyncio.run(exercise())


def test_project_move_binds_verified_destination_folder(monkeypatch):
    parent_id = '11111111-1234-4123-8123-123456789abc'
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    nodes = {'/Folder': {'id': NODE_ID, 'name': 'Folder', 'revision': 1, 'kind': 'folder',
                         'resource_id': None, 'parent_id': None},
             '/Destination': {'id': parent_id, 'name': 'Destination', 'revision': 1, 'kind': 'folder',
                              'resource_id': None, 'parent_id': None}}
    class Catalog:
        api = object()
        def __init__(self):
            self.changes = None
        async def call(self, _method, route, *, params=None, **_kwargs):
            if route == 'projects':
                return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
            return {'node': dict(nodes[params['path']])}
        async def update(self, route, row, changes, *, expected_instance=None):
            assert route.endswith('/nodes/' + NODE_ID) and expected_instance == 'instance'
            self.changes = changes
            return {'id': NODE_ID, 'name': 'Folder', 'revision': 2, 'kind': 'folder',
                    'resource_id': None, 'parent_id': parent_id}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_update_node', {
                'project_name': 'M31', 'path': '/Folder', 'new_parent_path': '/Destination',
            })
            assert result.data['path'] == '/Destination/Folder'
            assert catalog.changes == {'parent_id': parent_id}
    asyncio.run(exercise())


def test_project_move_reports_rejected_replacement_folder(monkeypatch):
    parent_id = '11111111-1234-4123-8123-123456789abc'
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    nodes = {'/Folder': {'id': NODE_ID, 'name': 'Folder', 'revision': 1, 'kind': 'folder',
                         'resource_id': None, 'parent_id': None},
             '/Destination': {'id': parent_id, 'name': 'Destination', 'revision': 1, 'kind': 'folder',
                              'resource_id': None, 'parent_id': None}}
    class Catalog:
        api = object()
        async def call(self, _method, route, *, params=None, **_kwargs):
            if route == 'projects':
                return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
            return {'node': dict(nodes[params['path']])}
        async def update(self, *_args, **_kwargs):
            raise HostResponseError('INVALID_LIBRARY_REFERENCE: AstroPhoto HTTP 409', 409)
    async def exercise():
        server = FastMCP('test')
        register_projects(server, Catalog())
        async with Client(server) as client:
            result = await client.call_tool('project_update_node', {
                'project_name': 'M31', 'path': '/Folder', 'new_parent_path': '/Destination',
            }, raise_on_error=False)
            assert result.is_error and 'INVALID_LIBRARY_REFERENCE' in result.content[0].text
    asyncio.run(exercise())


def test_project_move_accepts_destination_path_with_spaces(monkeypatch):
    parent_id = '11111111-1234-4123-8123-123456789abc'
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    class Catalog:
        api = object()
        def __init__(self):
            self.resolved = None
        async def call(self, _method, route, *, params=None, **_kwargs):
            if route == 'projects':
                return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
            if params['path'] == '/Folder':
                return {'node': {'id': NODE_ID, 'name': 'Folder', 'revision': 1, 'kind': 'folder',
                                 'resource_id': None, 'parent_id': None}}
            self.resolved = params['path']
            return {'node': {'id': parent_id, 'name': 'Destination', 'revision': 1, 'kind': 'folder',
                             'resource_id': None, 'parent_id': None}}
        async def update(self, _route, _row, changes, *, expected_instance=None):
            assert changes == {'parent_id': parent_id}
            return {'id': NODE_ID, 'name': 'Folder', 'revision': 2, 'kind': 'folder',
                    'resource_id': None, 'parent_id': parent_id}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_update_node', {
                'project_name': 'M31', 'path': '/Folder', 'new_parent_path': '/ Destination ',
            })
            assert catalog.resolved == '/Destination'
            assert result.data['path'] == '/Destination/Folder'
    asyncio.run(exercise())


def test_project_add_assets_accepts_folder_path_with_spaces(monkeypatch):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    class Catalog:
        api = object()
        async def call(self, method, route, *, params=None, body=None, expected_instance=None):
            if route == 'projects':
                return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
            assert method == 'POST' and route.endswith('/references') and expected_instance == 'instance'
            assert body == {'parent_path': '/Session',
                            'assets': [{'resource_name': 'Asset', 'name': 'Alias'}]}
            return {'items': [{'kind': 'image_result', 'resource_id': ASSET_ID, 'name': 'Alias',
                               'resource_name': 'Asset', 'asset_type': 'image_result'}]}
    async def exercise():
        server = FastMCP('test')
        register_projects(server, Catalog())
        async with Client(server) as client:
            result = await client.call_tool('project_add_assets', {
                'project_name': 'M31', 'folder_path': '/ Session ', 'assets': [{'name': 'Asset', 'alias': 'Alias'}],
            })
            assert result.data['items'][0]['path'] == '/Session/Alias'
    asyncio.run(exercise())
