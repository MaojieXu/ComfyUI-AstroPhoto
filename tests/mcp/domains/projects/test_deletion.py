import asyncio

import pytest
from fastmcp.exceptions import ToolError
from astrophoto.mcp.operations.projects.deletion import remove
from astrophoto.mcp.tools.projects import register_projects


PROJECT_ID = '12345678-1234-4123-8123-123456789abc'


NODE_ID = '87654321-1234-4123-8123-123456789abc'


@pytest.mark.parametrize('changes', [
    {'id': NODE_ID}, {'deleted': False}, {'affected_folders': True},
    {'affected_references': -1}, {'affected_folders': None},
])
def test_project_remove_does_not_claim_success_for_invalid_receipt(changes):
    class Catalog:
        async def call(self, method, route, *, body=None, expected_instance=None):
            assert method == 'DELETE' and expected_instance == 'instance'
            return {'id': PROJECT_ID, 'deleted': True, 'affected_folders': 0, 'affected_references': 0, **changes}
    async def exercise():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/', 'instance', 'token')
    asyncio.run(exercise())


def test_project_node_remove_checks_deleted_node_identity():
    class Catalog:
        async def call(self, method, route, *, params=None, body=None, expected_instance=None):
            assert expected_instance == 'instance'
            if method == 'GET':
                return {'node': {'id': NODE_ID, 'name': 'Folder', 'revision': 1,
                                 'kind': 'folder', 'resource_id': None}}
            assert method == 'DELETE' and route.endswith('/nodes/' + NODE_ID)
            return {'id': PROJECT_ID, 'deleted': True, 'affected_folders': 0, 'affected_references': 0}
    async def exercise():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/Folder', 'instance', 'token')
    asyncio.run(exercise())


def test_project_remove_invalid_json_is_unconfirmed():
    class Catalog:
        async def call(self, *_args, **_kwargs):
            raise ToolError('INVALID_RESPONSE: invalid JSON')
    async def exercise():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/', 'instance', 'token')
    asyncio.run(exercise())


@pytest.mark.parametrize('failure', ['NETWORK_ERROR', 'TIMEOUT', 'HTTP_500'])
def test_project_remove_transport_or_server_failure_is_unconfirmed(failure):
    from astrophoto.mcp.api.errors import HostResponseError
    class Catalog:
        async def call(self, *_args, **_kwargs):
            if failure == 'HTTP_500':
                raise HostResponseError('INTERNAL_STORAGE_ERROR: HTTP 500', 500)
            raise ToolError(failure + ': injected')
    async def exercise():
        with pytest.raises(ToolError, match='PROJECT_REMOVE_UNCONFIRMED'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/', 'instance', 'token')
    asyncio.run(exercise())


def test_project_remove_preserves_target_mismatch():
    class Catalog:
        async def call(self, *_args, **_kwargs):
            raise ToolError('TARGET_INSTANCE_MISMATCH: changed')
    async def exercise():
        with pytest.raises(ToolError, match='TARGET_INSTANCE_MISMATCH'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/', 'instance', 'token')
    asyncio.run(exercise())


def test_project_remove_preserves_http_rejection_even_when_error_code_matches_transport():
    from astrophoto.mcp.api.errors import HostResponseError
    class Catalog:
        async def call(self, *_args, **_kwargs):
            raise HostResponseError('TIMEOUT: explicit rejection', 409)
    async def exercise():
        with pytest.raises(HostResponseError, match='explicit rejection'):
            await remove(Catalog(), {'id': PROJECT_ID, 'name': 'M31'}, '/', 'instance', 'token')
    asyncio.run(exercise())


def test_project_deletion_requires_matching_confirmation(monkeypatch):
    from types import SimpleNamespace
    class Server:
        def __init__(self): self.tools = {}
        def tool(self, **_kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register
    class API:
        async def call(self, method, route, *, params=None, body=None, expected_instance=None):
            if route == 'projects':
                return {'project': {'id': PROJECT_ID, 'name': 'M31', 'revision': 1}}
            if method == 'GET':
                return {'affected_folders': 1, 'affected_references': 0, 'impact_token': 'fingerprint'}
            assert body == {'expected_impact': 'fingerprint'}
            return {'id': PROJECT_ID, 'deleted': True, 'affected_folders': 1, 'affected_references': 0}
    class Ctx:
        request_context = SimpleNamespace(protocol_version='2026-07-28')
        fastmcp = SimpleNamespace()
    async def target(_api): return ['host', 'instance']
    monkeypatch.setattr('astrophoto.mcp.api.status.target_binding', target)
    async def run():
        api, server, ctx = API(), Server(), Ctx()
        register_projects(server, api)
        preview = await server.tools['project_impact']('M31', ctx=ctx)
        with pytest.raises(ToolError, match='USER_CONFIRMATION_REQUIRED'):
            await server.tools['project_delete']('M31', preview['confirmation'], ctx=ctx)
        with pytest.raises(ToolError, match='CONFIRMATION_EXPIRED'):
            await server.tools['project_remove_node']('M31', '/Other', preview['confirmation'], True, ctx=ctx)
        result = await server.tools['project_delete']('M31', preview['confirmation'], True, ctx=ctx)
        assert result['status'] == 'removed'
    asyncio.run(run())
