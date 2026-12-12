import asyncio

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from astrophoto.mcp.api.projects.views import node_view, project_view
from astrophoto.mcp.operations.projects.tree import node_record, project_record
from astrophoto.mcp.tools.projects import register_projects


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


def test_project_get_reads_reference_with_one_public_request(monkeypatch):
    async def target(_api):
        return ['http://127.0.0.1:8188', 'instance']
    monkeypatch.setattr('astrophoto.mcp.api.status.target_binding', target)
    class Catalog:
        api = object()
        async def call(self, method, route, *, params=None, expected_instance=None):
            assert method == 'GET' and route == 'projects' and expected_instance == 'instance'
            assert params['name'] == 'M31' and params['path'] == '/Alias'
            return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1},
                    'node': {'id': NODE_ID, 'name': 'Alias', 'revision': 1, 'kind': 'image_result',
                             'resource_id': ASSET_ID, 'resource_name': 'Asset', 'asset_type': 'image_result'},
                    'resource': {'id': ASSET_ID, 'name': 'Asset', 'revision': 1, 'asset_type': 'image_result',
                                 'filter_state': 'unknown', 'filter_id': None, 'equipment_train_id': None}}
    async def exercise():
        server = FastMCP('test')
        catalog = Catalog()
        register_projects(server, catalog)
        async with Client(server) as client:
            result = await client.call_tool('project_get', {'project_name': 'M31', 'path': '/Alias'})
            assert result.data['asset']['name'] == 'Asset' and result.data['node']['path'] == '/Alias'
    asyncio.run(exercise())


def test_project_read_continuation_binds_folder_and_project(monkeypatch):
    from types import SimpleNamespace
    class Server:
        def __init__(self): self.tools = {}
        def tool(self, **_kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register
    class API:
        def __init__(self): self.calls = []
        async def call(self, method, route, *, params=None, expected_instance=None, **_kwargs):
            self.calls.append(params)
            return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1},
                    'target': {'id': NODE_ID, 'name': 'Folder', 'kind': 'folder', 'revision': 2},
                    'items': [{'name': 'One' if len(self.calls) == 1 else 'Two', 'kind': 'folder'}],
                    'next': ASSET_ID if len(self.calls) == 1 else None}
    class Ctx:
        request_context = SimpleNamespace(protocol_version='2026-07-28')
        fastmcp = SimpleNamespace()
    async def target(_api): return ['host', 'instance']
    monkeypatch.setattr('astrophoto.mcp.api.status.target_binding', target)
    async def run():
        api, server, ctx = API(), Server(), Ctx()
        register_projects(server, api)
        first = await server.tools['project_get']('M31', path='/Folder', limit=1, ctx=ctx)
        second = await server.tools['project_get']('M31', continue_with=first['continue_with'], ctx=ctx)
        assert second['items'][0]['name'] == 'Two'
        assert api.calls[1]['expected_project_id'] == PROJECT_ID
        assert api.calls[1]['expected_node_id'] == NODE_ID and api.calls[1]['expected_node_revision'] == 2
        with pytest.raises(ToolError, match='CONTINUATION_EXPIRED'):
            await server.tools['project_get']('Other', continue_with=first['continue_with'], ctx=ctx)
    asyncio.run(run())


def test_project_read_projection_binds_folder_and_rejects_changed_identity():
    from astrophoto.mcp.operations.projects.tree import prepare_project_read, project_read_result
    args = {'path': '/Folder', 'limit': 1, 'recursive': False}
    query, scope = prepare_project_read('M31', args, None)
    assert query['name'] == 'M31' and query['path'] == '/Folder'
    response = {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1},
                'target': {'id': NODE_ID, 'name': 'Folder', 'kind': 'folder', 'revision': 2},
                'items': [{'name': 'One', 'kind': 'folder'}], 'next': ASSET_ID}
    page = project_read_result(response, 'M31', args, None, scope)
    assert page['items'][0]['path'] == '/Folder/One'
    query, scope = prepare_project_read('M31', args, page['next_cursor'])
    assert query['expected_project_id'] == PROJECT_ID and query['expected_node_id'] == NODE_ID
    assert query['expected_node_revision'] == 2
    with pytest.raises(ToolError, match='folder changed'):
        project_read_result({**response, 'target': {**response['target'], 'revision': 3}},
                            'M31', args, page['next_cursor'], scope)
    with pytest.raises(ToolError, match='different project'):
        project_read_result({**response, 'project': {**response['project'], 'id': NODE_ID}},
                            'M31', args, page['next_cursor'], scope)


def test_project_read_reference_validates_external_identity():
    from astrophoto.mcp.operations.projects.tree import prepare_project_read, project_read_result
    args = {'path': '/Alias', 'limit': 100, 'recursive': False}
    _, scope = prepare_project_read('M31', args, None)
    response = {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1},
                'node': {'name': 'Alias', 'kind': 'image_result', 'resource_id': ASSET_ID,
                         'resource_name': 'Asset', 'asset_type': 'image_result'},
                'resource': {'id': ASSET_ID, 'name': 'Asset', 'revision': 1, 'asset_type': 'image_result',
                             'filter_state': 'unknown', 'filter_id': None, 'equipment_train_id': None}}
    assert project_read_result(response, 'M31', args, None, scope)['asset']['name'] == 'Asset'
    with pytest.raises(ToolError, match='does not identify'):
        project_read_result({**response, 'node': {**response['node'], 'resource_id': NODE_ID}},
                            'M31', args, None, scope)
