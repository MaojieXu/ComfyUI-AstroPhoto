import asyncio

import pytest



CATALOG_ID = "12345678-1234-4123-8123-123456789abc"


OTHER_CATALOG_ID = "87654321-1234-4123-8123-123456789abc"


@pytest.mark.parametrize("fields", [None, [], {}, {"iso": {}}, {"iso": {"status": "match", "actual": 1}},
                                    {"iso": {"status": "invalid", "actual": 1, "expected": 1}}])
def test_calibration_comparison_rejects_incomplete_response(fields):
    from fastmcp.exceptions import ToolError
    from astrophoto.mcp.api.library.views import comparison_view

    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        comparison_view(fields)


def test_calibration_comparison_preserves_explicit_unknown_values():
    from astrophoto.mcp.api.library.views import comparison_view

    assert comparison_view({"iso": {"status": "unknown", "actual": None, "expected": 100}}) == {
        "iso": {"status": "unknown", "collection": None, "master": 100},
    }


def test_batch_calibration_previews_confirms_and_reports_partial_failure(monkeypatch):
    from astrophoto.mcp.protocol import confirmations, pagination
    from astrophoto.mcp.tools.library import register_library
    from fastmcp.exceptions import ToolError
    from tests.mcp.support import HostServicesDouble, LibraryCalls

    class Server:
        def __init__(self):
            self.tools = {}
        def tool(self, **kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register

    def batch(body):
        collection_names, preview = body['collection_names'], body['preview']
        comparison = {'id': OTHER_CATALOG_ID, 'name': 'Dark', 'fields': {'gain': {
            'status': 'match', 'actual': 1, 'expected': 1}},
            'previous_master_name': 'Old', 'warnings': []}
        return {'items': [{'collection_id': CATALOG_ID, 'collection_name': collection_names[0], 'comparison': comparison,
                           'confirmation_token': 'token' if preview else None},
                          {'collection_id': None, 'collection_name': collection_names[1], 'error': 'INVALID_CALIBRATION_MASTER'}]}

    library = LibraryCalls({'batch_calibration': batch})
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
    register_library(server, None, None, HostServicesDouble(library=library))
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
    asyncio.run(exercise())
    assert [call[2]['preview'] for call in library.calls] == [True, False]


def test_single_collection_multi_master_confirmation_uses_backend_token(monkeypatch):
    from astrophoto.mcp.operations.library import calibration as library_calibration
    from astrophoto.mcp.protocol import confirmations, pagination
    from astrophoto.mcp.tools.library import register_library
    from tests.mcp.support import HostServicesDouble, LibraryCalls

    class Server:
        def __init__(self):
            self.tools = {}
        def tool(self, **kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register

    def binding(body):
        master_names, preview = body['master_names'], body['preview']
        items = [{'id': CATALOG_ID if master == 'dark' else OTHER_CATALOG_ID, 'name': master,
                  'fields': {'gain': {'status': 'unknown', 'actual': None, 'expected': None}},
                  'previous_master_name': None, 'warnings': []} for master in master_names]
        return {'collection_id': CATALOG_ID, 'items': items,
                **({'confirmation_token': 'backend-token'} if preview else {})}

    library = LibraryCalls({'bind_calibration_by_name': binding})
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
    server = Server()
    register_library(server, None, None, HostServicesDouble(library=library))
    tool = server.tools['library_bind_calibration']
    async def exercise():
        args = {'collection_name': 'lights', 'master_names': ['dark', 'flat'], 'ctx': object()}
        preview = await tool(**args)
        assert len(preview['items']) == 2
        result = await tool(**args, confirmation=preview['confirmation'], confirmed=True)
        assert result['status'] == 'submitted'
    asyncio.run(exercise())
    submitted = library.calls[-1][2]
    assert submitted['confirmation_token'] == 'backend-token'
    assert submitted['master_names'] == ['dark', 'flat']


def test_import_calibration_candidates_forward_draft_without_writes(monkeypatch):
    from astrophoto.mcp.operations.library import calibration as library_calibration
    from astrophoto.mcp.tools.library import register_library
    from astrophoto.mcp.tools.schemas.library import CaptureParameters
    from tests.mcp.support import HostServicesDouble, LibraryCalls

    class Server:
        def __init__(self):
            self.tools = {}
        def tool(self, **kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register

    library = LibraryCalls({'import_candidates': {
        'items': [{'status': 'unknown', 'master_type': 'bias', 'warnings': ['check_bias_exposure'],
                   'comparison': {'gain': {'status': 'unknown', 'actual': 12, 'expected': None}}}],
        'total': 1, 'next': None}})
    monkeypatch.setattr(library_calibration, 'public', lambda _item: {'name': 'Bias'})
    server = Server()
    register_library(server, None, None, HostServicesDouble(library=library))
    async def exercise():
        result = await server.tools['library_find_import_calibration'](
            frame_type='light', capture=CaptureParameters(gain=12), ctx=object())
        assert result['items'][0]['warnings'] == ['check_bias_exposure']
        assert result['items'][0]['comparison']['gain']['status'] == 'unknown'
    asyncio.run(exercise())
    action, _instance, body, query = library.calls[0]
    assert (action, body) == ('import_candidates', {'frame_type': 'light', 'gain': 12})
    assert int(query['limit']) == 50


def test_calibration_output_failure_distinguishes_preview_from_submission(monkeypatch):
    from pydantic import BaseModel, ValidationError

    from astrophoto.mcp.protocol import confirmations, pagination
    from astrophoto.mcp.tools.library import register_library
    from tests.mcp.support import HostServicesDouble, LibraryCalls

    class Server:
        def __init__(self):
            self.tools = {}

        def tool(self, **kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn

            return register

    class Head(BaseModel):
        value: int

    try:
        Head(value="not an integer")
    except ValidationError as exc:
        failure = exc

    def batch(body):
        comparison = {'id': OTHER_CATALOG_ID, 'name': body['master_name'],
                      'fields': {'gain': {'status': 'unknown', 'actual': None, 'expected': None}},
                      'previous_master_name': None, 'warnings': []}
        return {'items': [{'collection_id': CATALOG_ID, 'collection_name': body['collection_names'][0],
                           'comparison': comparison, 'bound': None,
                           'confirmation_token': 'token' if body['preview'] else None}]}

    library = LibraryCalls({'batch_calibration': batch})
    state = {}

    async def set_state(ctx, key, value):
        state[key] = value

    async def get_state(ctx, key):
        return state.get(key)

    monkeypatch.setattr(confirmations, 'set_state', set_state)
    monkeypatch.setattr(pagination, 'set_state', set_state)
    monkeypatch.setattr(confirmations, 'get_state', get_state)
    monkeypatch.setattr(pagination, 'get_state', get_state)
    monkeypatch.setattr('astrophoto.mcp.operations.library.calibration.comparison_view',
                        lambda fields, *_args: fields)
    server = Server()
    register_library(server, None, None, HostServicesDouble(library=library))
    tool = server.tools['library_batch_calibration']

    async def exercise():
        from fastmcp.exceptions import ToolError

        preview = await tool(collection_names=['Lights'], master_name='Dark', action='bind', ctx=object())
        library.failures['batch_calibration'] = failure
        with pytest.raises(ToolError, match='INVALID_RESPONSE'):
            await tool(collection_names=['Lights'], master_name='Dark', action='bind', ctx=object())
        with pytest.raises(ToolError, match='CALIBRATION_UNCONFIRMED'):
            await tool(collection_names=['Lights'], master_name='Dark', action='bind',
                       confirmation=preview['confirmation'], confirmed=True, ctx=object())

    asyncio.run(exercise())
