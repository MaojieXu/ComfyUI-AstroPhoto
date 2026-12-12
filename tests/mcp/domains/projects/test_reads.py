import asyncio

import httpx
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from astrophoto.mcp.api.projects.views import node_view, project_view
from astrophoto.mcp.operations.projects.tree import node_record, project_record
from astrophoto.mcp.server import create_server
from astrophoto.mcp.tools.projects import register_projects
from tests.mcp.support import HOST_INSTANCE, HOST_URL, HostServicesDouble, ProjectCalls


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
    services = HostServicesDouble(projects=ProjectCalls({'project_read': {'project': project}}))

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await project_record(services, "M31", HOST_INSTANCE)
    asyncio.run(exercise())


@pytest.mark.parametrize("node", [None, {}, {"id": NODE_ID, "name": "item", "project_id": PROJECT_ID, "revision": 1, "kind": "video"},
                                  {"id": NODE_ID, "name": "item", "project_id": PROJECT_ID, "revision": 1, "kind": "image_result",
                                   "resource_id": PROJECT_ID, "resource_name": "Asset", "asset_type": "unknown"},
                                  {"id": NODE_ID, "name": "item", "project_id": PROJECT_ID, "revision": 0, "kind": "folder", "resource_id": None},
                                  {"id": NODE_ID, "name": "item", "project_id": PROJECT_ID, "revision": 1, "kind": "folder"},
                                  {"id": "../bad", "name": "item", "project_id": PROJECT_ID, "revision": 1, "kind": "folder", "resource_id": None},
                                  {"id": NODE_ID, "name": "item", "project_id": PROJECT_ID, "revision": 1, "kind": "folder", "resource_id": PROJECT_ID},
                                  {"id": NODE_ID, "name": "item", "project_id": PROJECT_ID, "revision": 1, "kind": "video",
                                   "resource_id": PROJECT_ID, "resource_name": "Asset", "asset_type": "image_result"},
                                  {"id": NODE_ID, "name": "item", "project_id": PROJECT_ID, "revision": 1, "kind": "video",
                                   "resource_id": "../bad", "resource_name": "Asset", "asset_type": "video"}])
def test_node_record_rejects_invalid_reference(node):
    services = HostServicesDouble(projects=ProjectCalls({'project_read': {'node': node}}))

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await node_record(services, {"id": PROJECT_ID}, "/item", HOST_INSTANCE)
    asyncio.run(exercise())


def test_project_get_reads_a_reference_with_one_service_call_and_no_http():
    calls = []

    def read(instance_id, query, project_id):
        calls.append((instance_id, query, project_id))
        return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1},
                'node': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Alias', 'revision': 1, 'kind': 'image_result',
                         'resource_id': ASSET_ID, 'resource_name': 'Asset', 'asset_type': 'image_result'},
                'resource': {'id': ASSET_ID, 'name': 'Asset', 'revision': 1, 'asset_type': 'image_result',
                             'filter_state': 'unknown', 'filter_id': None, 'equipment_train_id': None}}

    services = HostServicesDouble(projects=ProjectCalls({'project_read': read}))

    def unexpected_request(request):
        pytest.fail(f"unexpected HTTP call in isolated test: {request.method} {request.url.path}")

    async def exercise():
        async with Client(create_server(HOST_URL, transport=httpx.MockTransport(unexpected_request),
                                        services=services), mode='legacy') as client:
            result = await client.call_tool('project_get', {'project_name': 'M31', 'path': '/Alias'})
            assert result.data['asset']['name'] == 'Asset' and result.data['node']['path'] == '/Alias'

    asyncio.run(exercise())
    assert calls == [(HOST_INSTANCE,
                      {'name': 'M31', 'path': '/Alias', 'view': 'children', 'sort': 'name_asc', 'limit': '100'},
                      None)]


def test_project_read_continuation_binds_folder_and_project():
    from types import SimpleNamespace
    class Server:
        def __init__(self): self.tools = {}
        def tool(self, **_kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register
    class Ctx:
        request_context = SimpleNamespace(protocol_version='2026-07-28')
        fastmcp = SimpleNamespace()
    def read(_instance_id, query, _project_id):
        second = 'after' in query
        return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1},
                'target': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Folder', 'kind': 'folder', 'revision': 2},
                'items': [{'project_id': PROJECT_ID, 'parent_id': NODE_ID, 'name': 'Two' if second else 'One', 'kind': 'folder'}],
                'total': 2, 'next': None if second else ASSET_ID}

    services = HostServicesDouble(projects=ProjectCalls({'project_read': read}))

    async def run():
        server, ctx = Server(), Ctx()
        register_projects(server, services)
        first = await server.tools['project_get']('M31', path='/Folder', limit=1, ctx=ctx)
        second = await server.tools['project_get']('M31', continue_with=first['continue_with'], ctx=ctx)
        assert second['items'][0]['name'] == 'Two'
        reads = [call[2] for call in services.projects.calls]
        assert reads[0]['name'] == 'M31' and 'after' not in reads[0]
        assert reads[1]['expected_project_id'] == PROJECT_ID
        assert reads[1]['expected_node_id'] == NODE_ID and reads[1]['expected_node_revision'] == 2
        with pytest.raises(ToolError, match='CONTINUATION_EXPIRED'):
            await server.tools['project_get']('Other', continue_with=first['continue_with'], ctx=ctx)

    asyncio.run(run())
    assert [call[1] for call in services.projects.calls] == [HOST_INSTANCE, HOST_INSTANCE]


def test_project_read_projection_binds_folder_and_rejects_changed_identity():
    from astrophoto.mcp.operations.projects.tree import prepare_project_read, project_read_result
    args = {'path': '/Folder', 'limit': 1, 'recursive': False}
    query, scope = prepare_project_read('M31', args, None)
    assert query['name'] == 'M31' and query['path'] == '/Folder'
    response = {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1},
                'target': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Folder', 'kind': 'folder', 'revision': 2},
                'items': [{'project_id': PROJECT_ID, 'parent_id': NODE_ID, 'name': 'One', 'kind': 'folder'}], 'next': ASSET_ID}
    page = project_read_result(response, 'M31', args, None, scope)
    assert page['items'][0]['path'] == '/Folder/One'
    for wrong in ({"parent_id": ASSET_ID}, {"project_id": ASSET_ID}):
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            project_read_result({**response, "items": [{**response["items"][0], **wrong}]},
                                "M31", args, None, scope)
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
                'node': {'project_id': PROJECT_ID, 'name': 'Alias', 'kind': 'image_result', 'resource_id': ASSET_ID,
                         'resource_name': 'Asset', 'asset_type': 'image_result'},
                'resource': {'id': ASSET_ID, 'name': 'Asset', 'revision': 1, 'asset_type': 'image_result',
                             'filter_state': 'unknown', 'filter_id': None, 'equipment_train_id': None}}
    assert project_read_result(response, 'M31', args, None, scope)['asset']['name'] == 'Asset'
    with pytest.raises(ToolError, match='does not identify'):
        project_read_result({**response, 'node': {**response['node'], 'resource_id': NODE_ID}},
                            'M31', args, None, scope)


def test_project_tools_refuse_a_host_without_the_shared_service():
    def unexpected_request(request):
        pytest.fail(f"unexpected HTTP call in isolated test: {request.method} {request.url.path}")

    async def exercise():
        async with Client(create_server(HOST_URL, transport=httpx.MockTransport(unexpected_request)),
                          mode='legacy') as client:
            for tool, args in (('project_list', {}), ('project_create', {'name': 'M31'})):
                result = await client.call_tool(tool, args, raise_on_error=False)
                assert result.is_error and 'HOST_NOT_BOUND' in result.content[0].text

    asyncio.run(exercise())
