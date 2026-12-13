import asyncio
from types import SimpleNamespace

import pytest
from fastmcp.exceptions import ToolError
from astrophoto.core.errors import FailureEvidence, StorageError, WriteUnconfirmed
from astrophoto.mcp.operations.projects.deletion import remove
from astrophoto.mcp.tools.projects import register_projects
from tests.mcp.support import HostServicesDouble, ProjectCalls


PROJECT_ID = '12345678-1234-4123-8123-123456789abc'


NODE_ID = '87654321-1234-4123-8123-123456789abc'


PROJECT = {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}


def read(query, _project_id):
    if 'name' in query:
        return {'project': dict(PROJECT)}
    if query.get('view') == 'impact':
        return {'node_id': None if query['path'] == '/' else NODE_ID, 'affected_folders': 1, 'affected_references': 0, 'impact_token': 'fingerprint'}
    return {'node': {'project_id': PROJECT_ID, 'id': NODE_ID, 'name': 'Folder', 'revision': 1, 'kind': 'folder',
                     'resource_id': None, 'parent_id': None}}


class Server:
    def __init__(self):
        self.tools = {}

    def tool(self, **_kwargs):
        def register(fn):
            self.tools[fn.__name__] = fn
            return fn
        return register


class Ctx:
    request_context = SimpleNamespace(protocol_version='2026-07-28')
    fastmcp = SimpleNamespace()


def exercise(tool, *args, **kwargs):
    """Call one registered tool through the session state machine it uses for confirmations."""
    async def run():
        server, ctx = Server(), Ctx()
        register_projects(server, kwargs.pop('services'))
        return await server.tools[tool](*args, ctx=ctx, **kwargs)
    return asyncio.run(run())


@pytest.mark.parametrize('changes', [
    {'impact_token': 'wrong'}, {'affected_folders': 2}, {'id': NODE_ID}, {'deleted': False}, {'affected_folders': True},
    {'affected_references': -1}, {'affected_folders': None},
])
def test_project_remove_does_not_claim_success_for_invalid_receipt(changes):
    services = HostServicesDouble(projects=ProjectCalls({'project_remove': {
        'id': PROJECT_ID, 'path': '/', 'deleted': True, 'impact_token': 'token', 'affected_folders': 0, 'affected_references': 0, **changes}}))

    async def exercise_remove():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(services, {'id': PROJECT_ID, 'name': 'M31'},
                         {'node_id': None, 'impact_token': 'token', 'counts': {'affected_folders': 0, 'affected_references': 0}})
    asyncio.run(exercise_remove())
    assert len(services.projects.writes()) == 1


def test_project_node_remove_checks_deleted_node_identity():
    services = HostServicesDouble(projects=ProjectCalls({
        'project_read': read,
        'project_remove': {'id': PROJECT_ID, 'path': '/', 'deleted': True, 'impact_token': 'token', 'affected_folders': 0, 'affected_references': 0}}))

    async def exercise_remove():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(services, {'id': PROJECT_ID, 'name': 'M31'},
                         {'node_id': NODE_ID, 'path': '/Folder', 'impact_token': 'token', 'counts': {'affected_folders': 0, 'affected_references': 0}})
    asyncio.run(exercise_remove())
    assert services.projects.writes() == [('project_remove', PROJECT_ID, NODE_ID, 'token')]


def test_project_remove_reports_a_committed_write_without_receipt():
    def refuse(_project_id, _node_id, _token):
        raise WriteUnconfirmed('WRITE_UNCONFIRMED')

    services = HostServicesDouble(projects=ProjectCalls({'project_remove': refuse}))

    async def exercise_remove():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(services, {'id': PROJECT_ID, 'name': 'M31'},
                         {'node_id': None, 'impact_token': 'token', 'counts': {'affected_folders': 0, 'affected_references': 0}})
    asyncio.run(exercise_remove())
    assert len(services.projects.writes()) == 1


def test_project_remove_preserves_an_explicit_rejection():
    def refuse(_project_id, _node_id, _token):
        raise StorageError('REVISION_CONFLICT',
                           diagnostic=FailureEvidence('delete_tree_node', 'revision_mismatch'))

    services = HostServicesDouble(projects=ProjectCalls({'project_remove': refuse}))

    async def exercise_remove():
        with pytest.raises(ToolError, match='stage=delete_tree_node reason_code=revision_mismatch'):
            await remove(services, {'id': PROJECT_ID, 'name': 'M31'},
                         {'node_id': None, 'impact_token': 'token', 'counts': {'affected_folders': 0, 'affected_references': 0}})
    asyncio.run(exercise_remove())
    assert len(services.projects.writes()) == 1


def test_project_remove_preserves_storage_unavailability():
    def refuse(_project_id, _node_id, _token):
        raise StorageError('STORAGE_NOT_OPEN')

    services = HostServicesDouble(projects=ProjectCalls({'project_remove': refuse}))

    async def exercise_remove():
        with pytest.raises(ToolError, match='STORAGE_NOT_OPEN'):
            await remove(services, {'id': PROJECT_ID, 'name': 'M31'},
                         {'node_id': None, 'impact_token': 'token', 'counts': {'affected_folders': 0, 'affected_references': 0}})
    asyncio.run(exercise_remove())


@pytest.mark.parametrize('tool,args', [
    ('project_delete', {'project_name': 'M31'}),
    ('project_remove_node', {'project_name': 'M31', 'path': '/Folder'}),
])
@pytest.mark.parametrize('confirmed', [False, True])
def test_removal_without_a_confirmation_handle_is_refused(tool, args, confirmed):
    services = HostServicesDouble(projects=ProjectCalls({'project_read': read}))
    with pytest.raises(ToolError, match='^CONFIRMATION_REQUIRED:'):
        exercise(tool, **args, confirmed=confirmed, services=services)
    assert services.projects.writes() == []


def test_removal_with_a_handle_requires_explicit_approval():
    services = HostServicesDouble(projects=ProjectCalls({'project_read': read}))
    preview = exercise('project_impact', project_name='M31', services=services)
    with pytest.raises(ToolError, match='USER_CONFIRMATION_REQUIRED'):
        exercise('project_delete', project_name='M31', confirmation=preview['confirmation'], services=services)
    assert services.projects.writes() == []


def test_project_deletion_requires_matching_confirmation():
    services = HostServicesDouble(projects=ProjectCalls({
        'project_read': read,
        'project_remove': {'id': PROJECT_ID, 'path': '/', 'deleted': True, 'impact_token': 'fingerprint', 'affected_folders': 1, 'affected_references': 0}}))
    preview = exercise('project_impact', project_name='M31', services=services)
    assert preview['affected_folders'] == 1 and 'impact_token' not in preview
    with pytest.raises(ToolError, match='CONFIRMATION_EXPIRED'):
        exercise('project_remove_node', project_name='M31', path='/Other',
                 confirmation=preview['confirmation'], confirmed=True, services=services)
    result = exercise('project_delete', project_name='M31', confirmation=preview['confirmation'],
                      confirmed=True, services=services)
    assert result['status'] == 'removed' and result['path'] == '/'
    assert services.projects.writes() == [('project_remove', PROJECT_ID, None, 'fingerprint')]


def test_project_delete_reports_an_invalidated_impact_token():
    def refuse(_project_id, _node_id, _token):
        raise StorageError('REVISION_CONFLICT',
                           diagnostic=FailureEvidence('delete_tree_node', 'revision_mismatch'))

    services = HostServicesDouble(projects=ProjectCalls({'project_read': read, 'project_remove': refuse}))
    preview = exercise('project_impact', project_name='M31', services=services)
    with pytest.raises(ToolError, match='REVISION_CONFLICT'):
        exercise('project_delete', project_name='M31', confirmation=preview['confirmation'],
                 confirmed=True, services=services)
    assert len(services.projects.writes()) == 1


def test_project_node_removal_rejects_the_project_root():
    services = HostServicesDouble(projects=ProjectCalls({'project_read': read}))
    with pytest.raises(ToolError, match='INVALID_PATH'):
        exercise('project_remove_node', project_name='M31', path='/', services=services)
    assert services.projects.writes() == []


@pytest.mark.parametrize('change', ['expired', 'replacement'])
def test_confirmation_rejects_expiry_and_replacement(change, monkeypatch):
    services = HostServicesDouble(projects=ProjectCalls({'project_read': read}))
    preview = exercise('project_impact', project_name='M31', services=services)
    if change == 'expired':
        state = Ctx.fastmcp._astrophoto_short_state
        state['project-deletion:' + preview['confirmation']]['expires'] = 0
    else:
        monkeypatch.setitem(PROJECT, 'id', NODE_ID)
    with pytest.raises(ToolError, match='CONFIRMATION_EXPIRED'):
        exercise('project_delete', project_name='M31', confirmation=preview['confirmation'],
                 confirmed=True, services=services)
    assert services.projects.writes() == []


@pytest.mark.parametrize("path", [None, "/Bad/../Folder", "/Different", "/A//Folder"])
def test_damaged_removed_path_is_not_confirmed(path):
    services = HostServicesDouble(projects=ProjectCalls({"project_remove": {
        "id": NODE_ID, "deleted": True, "path": path, "impact_token": "token",
        "affected_folders": 0, "affected_references": 0}}))
    record = {"node_id": NODE_ID, "path": "/Folder", "impact_token": "token",
              "counts": {"affected_folders": 0, "affected_references": 0}}
    with pytest.raises(ToolError, match="PROJECT_REMOVE_UNCONFIRMED"):
        asyncio.run(remove(services, PROJECT, record))
    assert len(services.projects.writes()) == 1
