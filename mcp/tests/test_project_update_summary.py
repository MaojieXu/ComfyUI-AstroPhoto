import asyncio

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from astrophoto_mcp.clients.projects import node_record, node_view, project_record, project_view, remove
from astrophoto_mcp.tools.projects import register_projects

PROJECT_ID = '12345678-1234-4123-8123-123456789abc'
NODE_ID = '87654321-1234-4123-8123-123456789abc'
ASSET_ID = 'abcdef01-1234-4123-8123-123456789abc'


@pytest.mark.parametrize("row", [None, {}, {"name": ""}, {"name": []}])
def test_project_view_rejects_invalid_required_name(row):
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        project_view(row)


@pytest.mark.parametrize("row", [None, {}, {"name": "item", "kind": "unknown"}, {"name": [], "kind": "folder"},
                                  {"name": "../other", "kind": "folder"}, {"name": "..", "kind": "folder"},
                                  {"name": " leading", "kind": "folder"},
                                  {"name": "item", "kind": "video", "asset_type": "video"},
                                  {"name": "item", "kind": "video", "asset_type": "image_result", "resource_name": "Asset"}])
def test_node_view_rejects_invalid_required_fields(row):
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        node_view(row, "/")


@pytest.mark.parametrize("parent", [None, [], "relative", "/a//b", "/a/../b", "/a\\b"])
def test_node_view_rejects_invalid_parent_path(parent):
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        node_view({"name": "item", "kind": "folder"}, parent)


@pytest.mark.parametrize("project", [None, {}, {"name": "M31"}, {"id": "id"},
                                     {"id": PROJECT_ID, "name": "M31", "revision": True},
                                     {"id": PROJECT_ID, "name": "Other", "revision": 1},
                                     {"id": "../other", "name": "M31", "revision": 1}])
def test_project_record_rejects_invalid_reference(project):
    class Catalog:
        async def call(self, *_args, **_kwargs):
            return {"project": project}
    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await project_record(Catalog(), "M31")
    asyncio.run(exercise())


@pytest.mark.parametrize("node", [None, {}, {"id": NODE_ID, "name": "item", "revision": 1, "kind": "video"},
                                  {"id": NODE_ID, "name": "item", "revision": 1, "kind": "image_result",
                                   "resource_id": PROJECT_ID, "resource_name": "Asset", "asset_type": "unknown"},
                                  {"id": NODE_ID, "name": "item", "revision": 0, "kind": "folder", "resource_id": None},
                                  {"id": NODE_ID, "name": "item", "revision": 1, "kind": "folder"},
                                  {"id": "../bad", "name": "item", "revision": 1, "kind": "folder", "resource_id": None},
                                  {"id": NODE_ID, "name": "item", "revision": 1, "kind": "folder", "resource_id": PROJECT_ID},
                                  {"id": NODE_ID, "name": "item", "revision": 1, "kind": "video",
                                   "resource_id": PROJECT_ID, "resource_name": "Asset", "asset_type": "image_result"},
                                  {"id": NODE_ID, "name": "item", "revision": 1, "kind": "video",
                                   "resource_id": "../bad", "resource_name": "Asset", "asset_type": "video"}])
def test_node_record_rejects_invalid_reference(node):
    class Catalog:
        async def call(self, *_args, **_kwargs):
            return {"node": node}
    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await node_record(Catalog(), {"id": "project"}, "/item")
    asyncio.run(exercise())


@pytest.mark.parametrize('change,code', [
    ({'id': NODE_ID}, 'INVALID_RESPONSE'),
    ({'name': 'Renamed'}, 'REVISION_CONFLICT'),
    ({'asset_type': 'master_frame', 'master_type': 'unknown'}, 'REVISION_CONFLICT'),
])
def test_project_asset_detail_rejects_changed_identity_or_type(monkeypatch, change, code):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.tools.projects.target_binding', target)
    class Catalog:
        api = object()
        async def call(self, method, route, *, params=None, expected_instance=None):
            assert method == 'GET' and expected_instance == 'instance'
            if route == 'projects':
                return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
            if route == 'projects/' + PROJECT_ID:
                return {'node': {'id': NODE_ID, 'name': 'Alias', 'revision': 1, 'kind': 'image_result',
                                 'resource_id': ASSET_ID, 'resource_name': 'Asset', 'asset_type': 'image_result'}}
            assert route == 'image_result/' + ASSET_ID
            return {'id': ASSET_ID, 'name': 'Asset', 'revision': 1, 'asset_type': 'image_result',
                    'filter_state': 'unknown', 'filter_id': None, 'equipment_train_id': None, **change}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_get', {'project_name': 'M31', 'path': '/Alias'}, raise_on_error=False)
            assert result.is_error and code in result.content[0].text
    asyncio.run(exercise())


@pytest.mark.parametrize('change,code', [
    ({'id': NODE_ID}, 'INVALID_RESPONSE'),
    ({'name': 'Renamed'}, 'REVISION_CONFLICT'),
])
def test_project_page_rejects_changed_identity_or_name(monkeypatch, change, code):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.tools.projects.target_binding', target)
    class Catalog:
        api = object()
        async def call(self, _method, _route, **_kwargs):
            return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
        async def page(self, _route, _params, _cursor, _limit, **_kwargs):
            return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1, **change},
                    'items': [], 'next_cursor': None}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_get', {'project_name': 'M31'}, raise_on_error=False)
            assert result.is_error and code in result.content[0].text
    asyncio.run(exercise())


@pytest.mark.parametrize('changes', [
    {'id': NODE_ID}, {'deleted': False}, {'affected_folders': True},
    {'affected_references': -1}, {'affected_folders': None},
])
def test_project_remove_does_not_claim_success_for_invalid_receipt(changes):
    class Catalog:
        async def call(self, method, route, *, expected_instance=None):
            assert method == 'DELETE' and expected_instance == 'instance'
            return {'id': PROJECT_ID, 'deleted': True, 'affected_folders': 0, 'affected_references': 0, **changes}
    async def exercise():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/', 'instance')
    asyncio.run(exercise())


def test_project_node_remove_checks_deleted_node_identity():
    class Catalog:
        async def call(self, method, route, *, params=None, expected_instance=None):
            assert expected_instance == 'instance'
            if method == 'GET':
                return {'node': {'id': NODE_ID, 'name': 'Folder', 'revision': 1,
                                 'kind': 'folder', 'resource_id': None}}
            assert method == 'DELETE' and route.endswith('/nodes/' + NODE_ID)
            return {'id': PROJECT_ID, 'deleted': True, 'affected_folders': 0, 'affected_references': 0}
    async def exercise():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/Folder', 'instance')
    asyncio.run(exercise())


def test_project_remove_invalid_json_is_unconfirmed():
    class Catalog:
        async def call(self, *_args, **_kwargs):
            raise ToolError('INVALID_RESPONSE: invalid JSON')
    async def exercise():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/', 'instance')
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'TIMEOUT', 'HTTP_500'])
def test_project_remove_transport_or_server_failure_is_unconfirmed(failure):
    from astrophoto_mcp.clients.errors import HostResponseError
    class Catalog:
        async def call(self, *_args, **_kwargs):
            if failure == 'HTTP_500':
                raise HostResponseError('INTERNAL_STORAGE_ERROR: HTTP 500', 500)
            raise ToolError(failure + ': injected')
    async def exercise():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/', 'instance')
    asyncio.run(exercise())


def test_project_remove_preserves_target_mismatch():
    class Catalog:
        async def call(self, *_args, **_kwargs):
            raise ToolError('TARGET_INSTANCE_MISMATCH: changed')
    async def exercise():
        with pytest.raises(ToolError, match='TARGET_INSTANCE_MISMATCH'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/', 'instance')
    asyncio.run(exercise())


def test_project_remove_preserves_http_rejection_even_when_error_code_matches_transport():
    from astrophoto_mcp.clients.errors import HostResponseError
    class Catalog:
        async def call(self, *_args, **_kwargs):
            raise HostResponseError('TIMEOUT: explicit rejection', 409)
    async def exercise():
        with pytest.raises(HostResponseError, match='explicit rejection'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/', 'instance')
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'TIMEOUT', 'INVALID_RESPONSE', 'HTTP_500', 'bad_receipt', 'wrong_name'])
def test_project_create_reports_unconfirmed_result(failure):
    from astrophoto_mcp.clients.errors import HostResponseError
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
        register_projects(server, catalog, catalog)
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
        register_projects(server, catalog, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_create', {'name': 'M31'}, raise_on_error=False)
            assert result.is_error and 'ASSET_NAME_CONFLICT' in result.content[0].text
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'TIMEOUT', 'INVALID_RESPONSE', 'HTTP_500', 'bad_items', 'bad_node'])
def test_project_create_folders_reports_unconfirmed_result(monkeypatch, failure):
    from astrophoto_mcp.clients.errors import HostResponseError
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.tools.projects.target_binding', target)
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
        register_projects(server, catalog, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_create_folders', {'project_name': 'M31', 'paths': ['/Raw/L']}, raise_on_error=False)
            assert result.is_error and 'PROJECT_FOLDERS_UNCONFIRMED' in result.content[0].text
    asyncio.run(exercise())


def test_project_create_folders_counts_created_parents_and_preserves_rejection(monkeypatch):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.tools.projects.target_binding', target)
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
        register_projects(server, catalog, catalog)
        async with Client(server) as client:
            args = {'project_name': 'M31', 'paths': ['/Raw/L']}
            result = await client.call_tool('project_create_folders', args)
            assert result.data['created'] == 2
            catalog.rejected = True
            result = await client.call_tool('project_create_folders', args, raise_on_error=False)
            assert result.is_error and 'REVISION_CONFLICT' in result.content[0].text
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'HTTP_500', 'empty', 'wrong_id', 'wrong_alias', 'wrong_type', 'wrong_name', 'rejected'])
def test_project_add_assets_checks_write_receipt(monkeypatch, failure):
    from astrophoto_mcp.clients.errors import HostResponseError
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.tools.projects.target_binding', target)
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
            row = {'kind': 'image_result', 'resource_id': NODE_ID if failure == 'wrong_id' else ASSET_ID,
                   'name': 'Other' if failure == 'wrong_alias' else 'Alias',
                   'resource_name': 'Other' if failure == 'wrong_name' else 'Asset',
                   'asset_type': 'master_frame' if failure == 'wrong_type' else 'image_result'}
            return {'items': [] if failure == 'empty' else [row]}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_add_assets', {
                'project_name': 'M31', 'folder_path': '/', 'assets': [{'name': 'Asset', 'alias': 'Alias'}],
            }, raise_on_error=False)
            assert result.is_error
            assert ('REVISION_CONFLICT' if failure == 'rejected' else 'PROJECT_REFERENCES_UNCONFIRMED') in result.content[0].text
    asyncio.run(exercise())


def test_project_add_assets_rejects_mismatched_search_before_write(monkeypatch):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.tools.projects.target_binding', target)
    class Catalog:
        api = object()
        async def page(self, *_args, **_kwargs):
            return {'items': [{'id': ASSET_ID, 'name': 'Other', 'revision': 1, 'asset_type': 'image_result'}], 'next_cursor': None}
        async def call(self, method, _route, **_kwargs):
            assert method == 'GET', 'must not submit a mismatched asset'
            return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_add_assets', {
                'project_name': 'M31', 'folder_path': '/', 'assets': [{'name': 'Asset'}],
            }, raise_on_error=False)
            assert result.is_error and 'INVALID_RESPONSE' in result.content[0].text
    asyncio.run(exercise())


def test_project_update_reports_only_actual_changes_and_clears(monkeypatch):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.tools.projects.target_binding', target)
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
        register_projects(server, catalog, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_update', {'project_name': 'M31', 'notes': None})
            assert result.data['changed'] == ['notes']
            assert result.data['cleared'] == ['notes']
            result = await client.call_tool('project_update', {'project_name': 'M31', 'notes': None})
            assert result.data['changed'] == [] and result.data['cleared'] == []
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'HTTP_500', 'wrong_id', 'wrong_revision', 'wrong_notes', 'rejected'])
def test_project_update_does_not_claim_invalid_receipt(monkeypatch, failure):
    from astrophoto_mcp.clients.errors import HostResponseError
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.tools.projects.target_binding', target)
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
        register_projects(server, catalog, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_update', {'project_name': 'M31', 'notes': 'new'}, raise_on_error=False)
            assert result.is_error
            assert ('REVISION_CONFLICT' if failure == 'rejected' else 'PROJECT_UPDATE_UNCONFIRMED') in result.content[0].text
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'HTTP_500', 'wrong_id', 'wrong_parent', 'wrong_name', 'missing_parent', 'missing_resource', 'rejected'])
def test_project_node_update_checks_receipt(monkeypatch, failure):
    from astrophoto_mcp.clients.errors import HostResponseError
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto_mcp.tools.projects.target_binding', target)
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
        register_projects(server, catalog, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_update_node', {
                'project_name': 'M31', 'path': '/Folder', 'new_name': 'New',
            }, raise_on_error=False)
            assert result.is_error
            assert ('REVISION_CONFLICT' if failure == 'rejected' else 'PROJECT_NODE_UPDATE_UNCONFIRMED') in result.content[0].text
    asyncio.run(exercise())
