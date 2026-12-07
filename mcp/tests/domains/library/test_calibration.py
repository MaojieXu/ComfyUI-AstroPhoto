import asyncio

import pytest



CATALOG_ID = "12345678-1234-4123-8123-123456789abc"


OTHER_CATALOG_ID = "87654321-1234-4123-8123-123456789abc"


@pytest.mark.parametrize("fields", [None, [], {}, {"iso": {}}, {"iso": {"status": "match", "actual": 1}},
                                    {"iso": {"status": "invalid", "actual": 1, "expected": 1}}])
def test_calibration_comparison_rejects_incomplete_response(fields):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.views import comparison_view

    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        comparison_view(fields)


def test_calibration_comparison_preserves_explicit_unknown_values():
    from astrophoto_mcp.api.library.views import comparison_view

    assert comparison_view({"iso": {"status": "unknown", "actual": None, "expected": 100}}) == {
        "iso": {"status": "unknown", "collection": None, "master": 100},
    }


def test_batch_calibration_previews_confirms_and_reports_partial_failure(monkeypatch):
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
        async def _send(self, *args, **kwargs):
            return 200, {'storage_instance_id': 'instance'}
        async def status_payload(self):
            return {'storage_instance_id': 'instance'}
    class Backend:
        api = API()
        def __init__(self):
            self.calls = []
            self.changed = False
        async def call(self, method, route, *, body, **kwargs):
            self.calls.append(body['preview'])
            comparison = {'id': OTHER_CATALOG_ID, 'name': 'Dark', 'fields': {'gain': {
                'status': 'difference' if self.changed else 'match', 'actual': 1, 'expected': 1}},
                'previous_master_name': 'Old', 'warnings': ['bias_calibration_unknown']}
            return {'items': [{'collection_id': CATALOG_ID, 'collection_name': body['collection_names'][0], 'comparison': comparison,
                               'confirmation_token': 'token' if body['preview'] else None},
                              {'collection_id': None, 'collection_name': body['collection_names'][1], 'error': 'INVALID_CALIBRATION_MASTER'}]}
    async def find(client, name, *args, **kwargs):
        return {'id': {'Dark': 'master', 'one': 'one-id', 'two': 'two-id'}[name], 'name': name}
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
    tool = server.tools['library_batch_calibration']

    async def exercise():
        args = dict(collection_names=['one', 'two'], master_name='Dark', action='bind', ctx=object())
        preview = await tool(**args)
        assert preview['items'][0]['comparison']['previous_master_name'] == 'Old'
        assert preview['items'][1]['error'] == 'INVALID_CALIBRATION_MASTER'
        with pytest.raises(ToolError, match='USER_CONFIRMATION_REQUIRED'):
            await tool(**args, confirmation=preview['confirmation'])
        result = await tool(**args, confirmation=preview['confirmation'], confirmed=True)
        assert result['status'] == 'submitted'
        assert result['items'][1]['error'] == 'INVALID_CALIBRATION_MASTER'
        assert backend.calls == [True, False]
    asyncio.run(exercise())


def test_single_collection_multi_master_confirmation_uses_backend_token(monkeypatch):
    from astrophoto_mcp.operations.library import calibration as library_calibration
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
    class Backend:
        api = API()
        def __init__(self):
            self.requests = []
        async def call(self, method, route, *, body, **kwargs):
            self.requests.append(body)
            items = [{'id': CATALOG_ID if master == 'dark' else OTHER_CATALOG_ID, 'name': master, 'fields': {'gain': {'status': 'unknown', 'actual': None, 'expected': None}},
                      'previous_master_name': None, 'warnings': []} for master in body['master_names']]
            return {'collection_id': CATALOG_ID, 'items': items, **({'confirmation_token': 'backend-token'} if body['preview'] else {})}
    async def find(client, name, *args, **kwargs):
        return {'id': name, 'name': name}
    state = {}
    async def set_state(ctx, key, value):
        state[key] = value
    async def get_state(ctx, key):
        return state.get(key)
    monkeypatch.setattr(confirmations, 'set_state', set_state)
    monkeypatch.setattr(pagination, 'set_state', set_state)
    monkeypatch.setattr(confirmations, 'get_state', get_state)
    monkeypatch.setattr(pagination, 'get_state', get_state)
    monkeypatch.setattr(library_calibration, 'comparison_view', lambda fields, *_args: fields)
    server, backend = Server(), Backend()
    register_library(server, backend)
    tool = server.tools['library_bind_calibration']
    async def exercise():
        args = {'collection_name': 'lights', 'master_names': ['dark', 'flat'], 'ctx': object()}
        preview = await tool(**args)
        assert len(preview['items']) == 2
        result = await tool(**args, confirmation=preview['confirmation'], confirmed=True)
        assert result['status'] == 'submitted'
        assert backend.requests[-1]['confirmation_token'] == 'backend-token'
        assert backend.requests[-1]['master_names'] == ['dark', 'flat']
    asyncio.run(exercise())


def test_import_calibration_candidates_forward_draft_without_writes(monkeypatch):
    from astrophoto_mcp.operations.library import calibration as library_calibration
    from astrophoto_mcp.tools.library import register_library
    from astrophoto_mcp.tools.schemas.library import CaptureParameters
    class Server:
        def __init__(self):
            self.tools = {}
        def tool(self, **kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register
    class Backend:
        api = object()
        async def page(self, route, params, cursor, limit, *, body, expected_instance):
            assert route == 'calibration-candidates'
            assert body == {'frame_type': 'light', 'gain': 12}
            assert expected_instance == 'instance'
            return {'items': [{'status': 'unknown', 'warnings': ['bias_calibration_unknown'],
                               'comparison': {'gain': {'status': 'unknown', 'actual': 12, 'expected': None}}}],
                    'total': 1, 'next_cursor': None}
    async def target(_api):
        return ['url', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    monkeypatch.setattr(library_calibration, 'public', lambda _item: {'name': 'Dark'})
    server = Server()
    register_library(server, Backend())
    async def exercise():
        result = await server.tools['library_find_import_calibration'](
            frame_type='light', capture=CaptureParameters(gain=12), ctx=object())
        assert result['items'][0]['warnings'] == ['bias_calibration_unknown']
        assert result['items'][0]['comparison']['gain']['status'] == 'unknown'
    asyncio.run(exercise())
