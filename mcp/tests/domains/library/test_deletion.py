import asyncio

import httpx
import pytest



CATALOG_ID = "12345678-1234-4123-8123-123456789abc"


OTHER_CATALOG_ID = "87654321-1234-4123-8123-123456789abc"


def test_deletion_error_preserves_unconfirmed_state_and_safe_identifiers():
    from astrophoto_mcp.api.library.errors import catalog_error

    ident = "12345678-1234-4123-8123-123456789abc"
    response = httpx.Response(500, json={"error": {"code": "INTERNAL_STORAGE_ERROR", "details": {
        "catalog_state": "unconfirmed", "deleted_files": [ident, "private path", 12], "secret": "private detail",
    }}})
    error = str(catalog_error(response))
    assert "catalog_state=unconfirmed" in error and ident in error
    assert "query the original host before retrying" in error
    assert "private path" not in error and "private detail" not in error


def test_partial_deletion_error_preserves_cleanup_state():
    from astrophoto_mcp.api.library.errors import catalog_error

    ident = "12345678-1234-4123-8123-123456789abc"
    response = httpx.Response(409, json={"error": {"code": "MANAGED_FILE_DELETE_FAILED", "details": {
        "removed_asset_ids": [ident], "remaining_asset_ids": [], "deleted_files": [ident], "cleanup_pending": True,
    }}})
    error = str(catalog_error(response))
    assert "cleanup_pending=true" in error and ident in error


def test_batch_remove_confirms_original_ids_and_preserves_partial_errors(monkeypatch):
    from astrophoto_mcp.protocol import confirmations, pagination
    from astrophoto_mcp.tools.library import register_library
    from fastmcp.exceptions import ToolError
    class Server:
        def __init__(self):
            self.tools = {}
        def tool(self, **kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register
    class API:
        base_url = 'http://localhost:8188'
        def __init__(self):
            self.requests = []
        async def _send(self, *args, **kwargs):
            return 200, {'storage_instance_id': 'instance'}
        async def status_payload(self):
            return {'storage_instance_id': 'instance'}
        async def library_request(self, method, route, *, body=None, params=None, expected_instance=None, import_receipt=False):
            self.requests.append((route, body))
            if route.endswith('batch-deletion-impact'):
                return 200, {'items': [
                    {'name': 'one', 'kind': 'video', 'id': CATALOG_ID, 'status': 'succeeded',
                     'result': {'impact_revision': 'impact', 'files': 1}},
                    {'name': 'missing', 'status': 'failed', 'error': {'code': 'LIBRARY_RECORD_NOT_FOUND'}}]}
            assert body == {'items': [{'kind': 'video', 'id': CATALOG_ID, 'impact_revision': 'impact'}]}
            return 200, {'items': [{'kind': 'video', 'id': CATALOG_ID, 'status': 'succeeded', 'result': {'deleted': True}}]}
    class Backend:
        def __init__(self):
            self.api = API()
    state = {}
    async def set_state(ctx, key, value):
        state[key] = value
    async def get_state(ctx, key):
        return state.get(key)
    monkeypatch.setattr(confirmations, 'set_state', set_state)
    monkeypatch.setattr(pagination, 'set_state', set_state)
    monkeypatch.setattr(confirmations, 'get_state', get_state)
    monkeypatch.setattr(pagination, 'get_state', get_state)
    server, backend = Server(), Backend()
    register_library(server, backend)
    tool = server.tools['library_batch_remove']
    async def exercise():
        args = {'names': ['one', 'missing'], 'ctx': object()}
        preview = await tool(**args)
        with pytest.raises(ToolError, match='USER_CONFIRMATION_REQUIRED'):
            await tool(**args, confirmation=preview['confirmation'])
        result = await tool(**args, confirmation=preview['confirmation'], confirmed=True)
        assert result['items'][0]['name'] == 'one'
        assert result['items'][1]['error']['code'] == 'LIBRARY_RECORD_NOT_FOUND'
        assert len(backend.api.requests) == 2
    asyncio.run(exercise())


def test_batch_subframe_deletion_uses_member_token_and_reports_missing(monkeypatch):
    from astrophoto_mcp.protocol import confirmations, pagination
    from astrophoto_mcp.tools.library import register_library
    class Server:
        def __init__(self):
            self.tools = {}
        def tool(self, **kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register
    class API:
        base_url = 'http://localhost:8188'
        async def _send(self, *args, **kwargs):
            return 200, {'storage_instance_id': 'instance'}
        async def status_payload(self):
            return {'storage_instance_id': 'instance'}
        async def library_request(self, method, route, *, body=None, params=None, expected_instance=None, import_receipt=False):
            if route.endswith('batch-deletion-impact'):
                return 200, {'items': [
                    {'name': 'Lights', 'kind': 'subframe_collection', 'id': CATALOG_ID, 'member_id': OTHER_CATALOG_ID,
                     'status': 'succeeded', 'result': {'impact_revision': 'token'}},
                    {'name': 'Lights', 'status': 'failed', 'error': {'code': 'FILE_NOT_FOUND'}}]}
            assert body['items'] == [{'kind': 'subframe_collection', 'id': CATALOG_ID,
                                      'member_id': OTHER_CATALOG_ID, 'impact_revision': 'token'}]
            return 200, {'items': [{'kind': 'subframe_collection', 'id': CATALOG_ID, 'member_id': OTHER_CATALOG_ID,
                                    'status': 'succeeded', 'result': {'deleted': True}}]}
    class Backend:
        api = API()
    state = {}
    async def set_state(ctx, key, value):
        state[key] = value
    async def get_state(ctx, key):
        return state.get(key)
    monkeypatch.setattr(confirmations, 'set_state', set_state)
    monkeypatch.setattr(pagination, 'set_state', set_state)
    monkeypatch.setattr(confirmations, 'get_state', get_state)
    monkeypatch.setattr(pagination, 'get_state', get_state)
    server = Server()
    register_library(server, Backend())
    tool = server.tools['library_batch_remove_subframes']
    async def exercise():
        args = {'collection_name': 'Lights', 'files': ['one.fit', 'missing.fit'], 'ctx': object()}
        preview = await tool(**args)
        result = await tool(**args, confirmation=preview['confirmation'], confirmed=True)
        assert result['items'][0]['file_name'] == 'one.fit'
        assert result['items'][1]['error']['code'] == 'FILE_NOT_FOUND'
    asyncio.run(exercise())
