import asyncio

import httpx
import pytest
from fastmcp import Client, FastMCP
from astrophoto.core.errors import StorageError, WriteUnconfirmed
from astrophoto.mcp.tools.projects import register_projects
from astrophoto.mcp.server import create_server
from tests.mcp.support import HOST_INSTANCE, HOST_URL, HostServicesDouble, ProjectCalls


PROJECT_ID = '12345678-1234-4123-8123-123456789abc'


NODE_ID = '87654321-1234-4123-8123-123456789abc'


ASSET_ID = 'abcdef01-1234-4123-8123-123456789abc'


PARENT_ID = '11111111-1234-4123-8123-123456789abc'


PROJECT = {'id': PROJECT_ID, 'name': 'M31', 'revision': 1, 'notes': 'old'}


def summary(_instance_id, _query, _project_id):
    return {'project': dict(PROJECT)}


def summary_or_node(_instance_id, query, _project_id):
    if 'name' in query:
        return {'project': dict(PROJECT)}
    return {'node': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Folder', 'revision': 1, 'kind': 'folder',
                     'resource_id': None, 'parent_id': None}}


async def call(services, tool, arguments):
    server = FastMCP('test')
    register_projects(server, services)
    async with Client(server) as client:
        return await client.call_tool(tool, arguments, raise_on_error=False)


def exercise(services, tool, arguments):
    """Return the tool result and the recorded service calls."""
    result = asyncio.run(call(services, tool, arguments))
    return result, services.projects


@pytest.mark.parametrize('failure', ['unconfirmed', 'bad_receipt', 'wrong_name'])
def test_project_create_reports_unconfirmed_result(failure):
    def create(_instance_id, _body):
        if failure == 'unconfirmed':
            raise WriteUnconfirmed('WRITE_UNCONFIRMED')
        if failure == 'bad_receipt':
            return {'name': 'M31'}
        return {'id': PROJECT_ID, 'name': 'Other', 'revision': 1}

    projects = ProjectCalls({'project_create': create})
    result, seen = exercise(HostServicesDouble(projects=projects), 'project_create', {'name': 'M31'})
    assert result.is_error and 'PROJECT_CREATE_UNCONFIRMED' in result.content[0].text
    assert seen.calls == [('project_create', HOST_INSTANCE, {'name': 'M31'})]


def test_project_create_preserves_explicit_rejection():
    def create(_instance_id, _body):
        raise StorageError('REVISION_CONFLICT', details={'name': 'M31'})

    result, _ = exercise(HostServicesDouble(projects=ProjectCalls({'project_create': create})),
                         'project_create', {'name': 'M31'})
    assert result.is_error and 'REVISION_CONFLICT' in result.content[0].text
    assert 'PROJECT_CREATE_UNCONFIRMED' not in result.content[0].text


def test_project_create_submits_once_after_reading_the_target():
    services = HostServicesDouble(projects=ProjectCalls({'project_create': {**PROJECT, 'notes': 'original'}}))
    result, seen = exercise(services, 'project_create', {'name': 'M31', 'notes': 'original'})
    assert result.data['name'] == 'M31' and result.data['notes'] == 'original'
    assert seen.writes() == [('project_create', HOST_INSTANCE, {'name': 'M31', 'notes': 'original'})]


@pytest.mark.parametrize('failure', ['unconfirmed', 'bad_items', 'reference', 'missing_items'])
def test_project_create_folders_reports_unconfirmed_result(failure):
    def folders(_instance_id, _project_id, _body):
        if failure == 'unconfirmed':
            raise WriteUnconfirmed('WRITE_UNCONFIRMED')
        if failure == 'missing_items':
            return {}
        if failure == 'reference':
            return {'items': [{'kind': 'image_result', 'name': 'Raw', 'resource_id': ASSET_ID,
                               'resource_name': 'Asset', 'asset_type': 'image_result'}]}
        return {'items': {}}

    services = HostServicesDouble(projects=ProjectCalls({'project_read': summary, 'project_add_folders': folders}))
    result, seen = exercise(services, 'project_create_folders', {'project_name': 'M31', 'paths': ['/Raw/L']})
    assert result.is_error and 'PROJECT_FOLDERS_UNCONFIRMED' in result.content[0].text
    assert [call[0] for call in seen.calls] == ['project_read', 'project_add_folders']


def test_project_create_folders_counts_created_parents_and_preserves_rejection():
    state = {'rejected': False}

    def folders(_instance_id, _project_id, _body):
        if state['rejected']:
            raise StorageError('REVISION_CONFLICT', details={'path': '/Raw/L'})
        return {'items': [{'project_id': PROJECT_ID, 'kind': 'folder', 'name': 'Raw'}, {'project_id': PROJECT_ID, 'kind': 'folder', 'name': 'L'}]}

    services = HostServicesDouble(projects=ProjectCalls({'project_read': summary, 'project_add_folders': folders}))
    args = {'project_name': 'M31', 'paths': ['/Raw/L']}
    result, _ = exercise(services, 'project_create_folders', args)
    assert result.data['created'] == 2
    state['rejected'] = True
    result, _ = exercise(services, 'project_create_folders', args)
    assert result.is_error and 'REVISION_CONFLICT' in result.content[0].text


REFERENCE = {'project_id': PROJECT_ID, 'parent_id': None, 'kind': 'image_result', 'resource_id': ASSET_ID, 'name': 'Alias',
             'resource_name': 'Asset', 'asset_type': 'image_result'}


@pytest.mark.parametrize('failure', ['unconfirmed', 'empty', 'wrong_id', 'wrong_alias', 'wrong_name', 'rejected'])
def test_project_add_assets_checks_write_receipt(failure):
    def references(_instance_id, _project_id, _body):
        if failure == 'unconfirmed':
            raise WriteUnconfirmed('WRITE_UNCONFIRMED')
        if failure == 'rejected':
            raise StorageError('REVISION_CONFLICT', details={'existing_path': '/Raw/Alias'})
        if failure == 'empty':
            return {'items': []}
        row = {**REFERENCE, 'resource_id': 'bad' if failure == 'wrong_id' else ASSET_ID,
               'name': 'Other' if failure == 'wrong_alias' else 'Alias',
               'resource_name': 'Other' if failure == 'wrong_name' else 'Asset'}
        return {'items': [row]}

    services = HostServicesDouble(projects=ProjectCalls({'project_read': summary,
                                                         'project_add_references': references}))
    result, seen = exercise(services, 'project_add_assets', {
        'project_name': 'M31', 'folder_path': '/', 'assets': [{'name': 'Asset', 'alias': 'Alias'}],
    })
    assert result.is_error
    assert ('REVISION_CONFLICT' if failure == 'rejected' else 'PROJECT_REFERENCES_UNCONFIRMED') in result.content[0].text
    assert len(seen.writes()) == 1


def test_project_add_assets_accepts_folder_path_with_spaces():
    services = HostServicesDouble(projects=ProjectCalls({'project_read': summary,
                                                         'project_add_references': {'items': [{**REFERENCE, 'parent_id': PARENT_ID}]}}))
    result, seen = exercise(services, 'project_add_assets', {
        'project_name': 'M31', 'folder_path': '/ Session ', 'assets': [{'name': 'Asset', 'alias': 'Alias'}],
    })
    assert result.data['items'][0]['path'] == '/Session/Alias'
    assert seen.writes() == [('project_add_references', HOST_INSTANCE, PROJECT_ID,
                              {'parent_path': '/Session', 'assets': [{'resource_name': 'Asset', 'name': 'Alias'}]})]


def test_project_update_reports_only_actual_changes_and_clears():
    state = {'row': dict(PROJECT)}

    def read(_instance_id, _query, _project_id):
        return {'project': dict(state['row'])}

    def create_or_update(_instance_id, _project_id, body):
        state['row'] = {**state['row'], **{key: value for key, value in body.items() if key != 'revision'},
                        'revision': state['row']['revision'] + 1}
        return dict(state['row'])

    services = HostServicesDouble(projects=ProjectCalls({'project_read': read, 'project_update': create_or_update}))
    result, seen = exercise(services, 'project_update', {'project_name': 'M31', 'notes': None})
    assert result.data['changed'] == ['notes'] and result.data['cleared'] == ['notes']
    result, _ = exercise(services, 'project_update', {'project_name': 'M31', 'notes': None})
    assert result.data['changed'] == [] and result.data['cleared'] == []
    assert [call[0] for call in seen.calls] == ['project_read', 'project_update', 'project_read', 'project_update']


def test_project_update_requires_a_field_to_change():
    services = HostServicesDouble(projects=ProjectCalls({'project_read': summary}))
    result, seen = exercise(services, 'project_update', {'project_name': 'M31'})
    assert result.is_error and 'INVALID_ARGUMENT' in result.content[0].text
    assert seen.writes() == []


@pytest.mark.parametrize('failure', ['unconfirmed', 'wrong_id', 'wrong_revision', 'wrong_notes', 'rejected'])
def test_project_update_does_not_claim_invalid_receipt(failure):
    def update(_instance_id, _project_id, body):
        if failure == 'unconfirmed':
            raise WriteUnconfirmed('WRITE_UNCONFIRMED')
        if failure == 'rejected':
            raise StorageError('REVISION_CONFLICT')
        return {'id': NODE_ID if failure == 'wrong_id' else PROJECT_ID, 'name': 'M31',
                'revision': 1 if failure == 'wrong_revision' else 2,
                'notes': 'old' if failure == 'wrong_notes' else 'new'}

    services = HostServicesDouble(projects=ProjectCalls({'project_read': summary, 'project_update': update}))
    result, seen = exercise(services, 'project_update', {'project_name': 'M31', 'notes': 'new'})
    assert result.is_error
    assert ('REVISION_CONFLICT' if failure == 'rejected' else 'PROJECT_UPDATE_UNCONFIRMED') in result.content[0].text
    assert len(seen.writes()) == 1


@pytest.mark.parametrize('failure', ['unconfirmed', 'wrong_id', 'wrong_parent', 'wrong_name', 'missing_parent',
                                     'missing_resource', 'rejected'])
def test_project_node_update_checks_receipt(failure):
    def update_node(_instance_id, _project_id, _node_id, _body):
        if failure == 'unconfirmed':
            raise WriteUnconfirmed('WRITE_UNCONFIRMED')
        if failure == 'rejected':
            raise StorageError('REVISION_CONFLICT')
        result = {'project_id': PROJECT_ID, 'id': PROJECT_ID if failure == 'wrong_id' else NODE_ID,
                  'name': 'Other' if failure == 'wrong_name' else 'New',
                  'revision': 2, 'kind': 'folder', 'resource_id': None,
                  'parent_id': PARENT_ID if failure == 'wrong_parent' else None}
        if failure == 'missing_parent':
            result.pop('parent_id')
        if failure == 'missing_resource':
            result.pop('resource_id')
        return result

    services = HostServicesDouble(projects=ProjectCalls({'project_read': summary_or_node, 'project_update_node': update_node}))
    result, seen = exercise(services, 'project_update_node', {
        'project_name': 'M31', 'path': '/Folder', 'new_name': 'New',
    })
    assert result.is_error
    assert ('REVISION_CONFLICT' if failure == 'rejected'
            else 'PROJECT_NODE_UPDATE_UNCONFIRMED') in result.content[0].text
    assert len(seen.writes()) == 1


def test_project_move_binds_verified_destination_folder():
    nodes = {'/Folder': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Folder', 'revision': 1, 'kind': 'folder',
                         'resource_id': None, 'parent_id': None},
             '/Destination': {'project_id': PROJECT_ID, 'id': PARENT_ID, 'name': 'Destination', 'revision': 1, 'kind': 'folder',
                              'resource_id': None, 'parent_id': None}}

    def read(_instance_id, query, _project_id):
        if query.get('view') == 'node':
            return {'node': dict(nodes[query['path']])}
        return {'project': dict(PROJECT)}

    def update_node(_instance_id, _project_id, _node_id, _body):
        return {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Folder', 'revision': 2, 'kind': 'folder',
                'resource_id': None, 'parent_id': PARENT_ID}

    services = HostServicesDouble(projects=ProjectCalls({'project_read': read, 'project_update_node': update_node}))
    result, seen = exercise(services, 'project_update_node', {
        'project_name': 'M31', 'path': '/Folder', 'new_parent_path': '/ Destination ',
    })
    assert result.data['path'] == '/Destination/Folder'
    reads = [call[2]['path'] for call in seen.calls if call[0] == 'project_read' and call[2].get('view') == 'node']
    assert reads == ['/Folder', '/Destination']
    assert seen.writes() == [('project_update_node', HOST_INSTANCE, PROJECT_ID, NODE_ID,
                              {'revision': 1, 'parent_id': PARENT_ID})]


def test_project_move_reports_rejected_replacement_folder():
    nodes = {'/Folder': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Folder', 'revision': 1, 'kind': 'folder',
                         'resource_id': None, 'parent_id': None},
             '/Destination': {'project_id': PROJECT_ID, 'id': PARENT_ID, 'name': 'Destination', 'revision': 1, 'kind': 'folder',
                              'resource_id': None, 'parent_id': None}}

    def read(_instance_id, query, _project_id):
        if query.get('view') == 'node':
            return {'node': dict(nodes[query['path']])}
        return {'project': dict(PROJECT)}

    def update_node(_instance_id, _project_id, _node_id, _body):
        raise StorageError('INVALID_LIBRARY_REFERENCE')

    services = HostServicesDouble(projects=ProjectCalls({'project_read': read, 'project_update_node': update_node}))
    result, _ = exercise(services, 'project_update_node', {
        'project_name': 'M31', 'path': '/Folder', 'new_parent_path': '/Destination',
    })
    assert result.is_error and 'INVALID_LIBRARY_REFERENCE' in result.content[0].text


@pytest.mark.parametrize('tool,arguments', [
    ('project_create', {'name': 'M31'}),
    ('project_update', {'project_name': 'M31', 'notes': 'changed'}),
    ('project_create_folders', {'project_name': 'M31', 'paths': ['/Raw']}),
    ('project_add_assets', {'project_name': 'M31', 'folder_path': '/',
                            'assets': [{'name': 'Asset', 'alias': 'Alias'}]}),
    ('project_update_node', {'project_name': 'M31', 'path': '/Folder', 'new_name': 'Rename'}),
])
def test_every_project_write_reaches_the_service_once(tool, arguments):
    def read(_instance_id, query, _project_id):
        if query.get('view') == 'node':
            return {'node': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Folder', 'revision': 1, 'kind': 'folder',
                             'resource_id': None, 'parent_id': None}}
        return {'project': dict(PROJECT)}

    projects = ProjectCalls({
        'project_read': read,
        'project_create': {**PROJECT, 'notes': None},
        'project_update': {**PROJECT, 'revision': 2, 'notes': 'changed'},
        'project_add_folders': {'items': [{'project_id': PROJECT_ID, 'kind': 'folder', 'name': 'Raw'}]},
        'project_add_references': {'items': [REFERENCE]},
        'project_update_node': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Rename', 'revision': 2, 'kind': 'folder',
                                'resource_id': None, 'parent_id': None},
    })
    services = HostServicesDouble(projects=projects)
    result = asyncio.run(call(services, tool, arguments))
    assert not result.is_error, result.content[0].text
    assert len(projects.writes()) == 1
    assert {call[1] for call in projects.calls} == {HOST_INSTANCE}


def test_every_project_tool_answers_without_internal_http():
    """All ten project tools reach the injected service and never fall back to HTTP."""
    def read(_instance_id, query, _project_id):
        if query.get('view') == 'impact':
            return {'affected_folders': 1, 'affected_references': 0, 'impact_token': 'fingerprint'}
        if 'name' in query:
            return {'project': dict(PROJECT), 'target': None, 'items': [], 'total': 0, 'next': None}
        if 'path' in query:
            return {'node': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Folder', 'revision': 1, 'kind': 'folder',
                             'resource_id': None, 'parent_id': None}}
        return {'items': [], 'total': 0, 'next': None}

    projects = ProjectCalls({
        'project_read': read,
        'project_create': {**PROJECT, 'notes': None},
        'project_update': {**PROJECT, 'revision': 2, 'notes': 'changed'},
        'project_add_folders': {'items': [{'project_id': PROJECT_ID, 'kind': 'folder', 'name': 'Raw'}]},
        'project_add_references': {'items': [REFERENCE]},
        'project_update_node': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'New', 'revision': 2, 'kind': 'folder',
                                'resource_id': None, 'parent_id': None},
    })
    services = HostServicesDouble(projects=projects)
    def remove(instance, project, node, token):
        assert instance == HOST_INSTANCE and project == PROJECT_ID and token == 'fingerprint'
        return {'id': node or project, 'deleted': True, 'impact_token': token,
                'affected_folders': 1, 'affected_references': 0}

    projects.results['project_remove'] = remove
    calls = [
        ('project_list', {}),
        ('project_get', {'project_name': 'M31'}),
        ('project_create', {'name': 'M31'}),
        ('project_update', {'project_name': 'M31', 'notes': 'changed'}),
        ('project_create_folders', {'project_name': 'M31', 'paths': ['/Raw']}),
        ('project_add_assets', {'project_name': 'M31', 'folder_path': '/',
                                'assets': [{'name': 'Asset', 'alias': 'Alias'}]}),
        ('project_update_node', {'project_name': 'M31', 'path': '/Folder', 'new_name': 'New'}),
        ('project_impact', {'project_name': 'M31'}),
        ('project_delete', {'project_name': 'M31', 'confirmed': True}),
        ('project_remove_node', {'project_name': 'M31', 'path': '/Folder', 'confirmed': True}),
    ]

    def unexpected_request(request):
        pytest.fail(f"unexpected HTTP call in isolated test: {request.method} {request.url.path}")

    async def run():
        server = create_server(HOST_URL, transport=httpx.MockTransport(unexpected_request), services=services)
        async with Client(server, mode='legacy') as client:
            for tool, arguments in calls:
                result = await client.call_tool(tool, arguments, raise_on_error=False)
                if tool.startswith('project_remove') or tool == 'project_delete':
                    assert result.is_error and result.content[0].text.startswith('CONFIRMATION_REQUIRED:')
                    impact = await client.call_tool('project_impact', {
                        'project_name': 'M31', 'path': arguments.get('path', '/')})
                    removed = await client.call_tool(tool, {**arguments, 'confirmation': impact.data['confirmation']})
                    assert removed.data['status'] == 'removed'
                else:
                    assert not result.is_error, (tool, result.content[0].text)

    asyncio.run(run())
    assert [item[3] for item in projects.writes() if item[0] == 'project_remove'] == [None, NODE_ID]
    assert {call[0] for call in projects.calls} >= {
        'project_read', 'project_create', 'project_update', 'project_add_folders',
        'project_add_references', 'project_update_node'}
    assert {call[1] for call in projects.calls} == {HOST_INSTANCE}


@pytest.mark.parametrize("wrong", [{"project_id": PARENT_ID}, {"name": "Other"}])
def test_project_edit_rejects_a_different_target_before_writing(wrong):
    def read(instance, query, project_id):
        result = summary_or_node(instance, query, project_id)
        if "node" in result:
            result["node"].update(wrong)
        return result

    services = HostServicesDouble(projects=ProjectCalls({"project_read": read}))
    result, seen = exercise(services, "project_update_node", {
        "project_name": "M31", "path": "/Folder", "new_name": "Rename"})
    assert result.is_error and result.content[0].text.startswith("INVALID_RESPONSE:")
    assert seen.writes() == []


@pytest.mark.parametrize("page", [{"project": PROJECT}, {"items": []}, {"items": {}, "next": None}])
def test_project_list_rejects_wrong_response_variant(page):
    services = HostServicesDouble(projects=ProjectCalls({"project_read": page}))
    result, _ = exercise(services, "project_list", {})
    assert result.is_error and result.content[0].text.startswith("INVALID_RESPONSE:")


@pytest.mark.parametrize("path", ["/" + "a" * 120, "/" + "a" * 80 + "/" + "b" * 60])
def test_reference_conflict_preserves_long_logical_paths(path):
    services = HostServicesDouble(projects=ProjectCalls({"project_read": summary}, failures={
        "project_add_references": StorageError("REVISION_CONFLICT", details={"existing_path": path})}))
    result, _ = exercise(services, "project_add_assets", {
        "project_name": "M31", "folder_path": "/", "assets": [{"name": "Asset"}]})
    assert result.is_error and result.content[0].text.startswith("REVISION_CONFLICT:")
    assert path in result.content[0].text
