import asyncio
import socket

import uvicorn
from fastmcp import Client

from astrophoto_mcp.runtime.connections import ConnectionRegistry
from astrophoto_mcp.server import create_http_app


def test_http_connections_isolate_roles_and_remove_confirmed_disconnect(monkeypatch):
    from uuid import uuid4
    from astrophoto_mcp.api.canvas import CanvasClient

    async def dispatch(_self, _session, _payload, _command):
        return {'state': 'completed', 'revision': str(uuid4())}

    monkeypatch.setattr(CanvasClient, 'dispatch', dispatch)
    async def run():
        registry = ConnectionRegistry()
        app = create_http_app('http://127.0.0.1:8188', 'host-id', registry, route_prefix='/astrophoto-instance/test/')
        sock = socket.socket()
        sock.bind(('127.0.0.1', 0))
        sock.listen()
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level='error', lifespan='on'))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started:
            if task.done():
                await task
                raise AssertionError('HTTP server failed to start')
            await asyncio.sleep(.01)
        try:
            async with Client(f'http://127.0.0.1:{port}/mcp', mode='legacy') as a:
                async with Client(f'http://127.0.0.1:{port}/mcp', mode='legacy') as b:
                    assert (await a.call_tool('connect', {'role': 'A'})).data['associated']
                    assert (await b.call_tool('connect', {'role': 'B'})).data['associated']
                    assert {x['role'] for x in registry.snapshot()} == {'A', 'B'}
                    page, target = str(uuid4()), str(uuid4())
                    await a.call_tool('call_tool', {'name': 'canvas_apply', 'arguments': {
                        'session_id': page, 'target_id': target, 'expected_revision': str(uuid4()),
                        'command_id': str(uuid4()), 'commands': [{'action': 'add_node', 'node_type': 'Example'}],
                    }})
                    assert registry.canvas_changes() == [{'session_id': page, 'target_id': target, 'role': 'A'}]
                assert [x['role'] for x in registry.snapshot()] == ['A']
            assert registry.snapshot() == []
            assert registry.registrations() == ['A', 'B']
            async with Client(f'http://127.0.0.1:{port}/mcp') as modern:
                assert not (await modern.call_tool('connect', {'role': 'unassociated'})).data['associated']
                assert registry.unassociated_registration
                assert registry.registrations() == ['A', 'B']
                assert (await modern.call_tool('version', {})).data['name'] == 'astrophoto-mcp'
                assert registry.snapshot() == []
        finally:
            server.should_exit = True
            await task
            sock.close()
    asyncio.run(run())


def test_business_requests_bind_runtime_identity():
    import httpx
    from astrophoto_mcp.api.http import HTTPSession, PublicHTTP

    seen = []
    def respond(request):
        seen.append(request.headers.get('X-AstroPhoto-Runtime-ID'))
        return httpx.Response(200, json={}, headers={'X-AstroPhoto-Runtime-ID': 'host-id'})

    async def run():
        transport = httpx.MockTransport(respond)
        api = PublicHTTP('http://127.0.0.1:8188/', transport,
                         session=HTTPSession(transport, host_instance_id='host-id'))
        await api.request_object('GET', 'equipment')
    asyncio.run(run())
    assert seen == ['host-id']


def test_embedded_log_does_not_create_data_root(tmp_path, monkeypatch):
    root = tmp_path / 'unopened'
    monkeypatch.setenv('ASTROPHOTO_MCP_LOG_DATA_ROOT', str(root))
    app = create_http_app('http://127.0.0.1:8188', 'host-id', ConnectionRegistry(), route_prefix='/astrophoto-instance/test/')

    async def run():
        async with app.app.router.lifespan_context(app.app):
            pass
    asyncio.run(run())
    assert not root.exists()


def test_import_unknown_receipt_recovers_only_from_original_storage(tmp_path):
    import httpx
    import pytest
    from astrophoto_mcp.server import create_server

    operation = []
    current = ['first']
    root = tmp_path / 'root'
    root.mkdir()

    def respond(request):
        if request.url.path == '/astrophoto/v1/status':
            return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
                'runtime': {'routes_registered': True}, 'data_home': str(root),
                'storage_instance_id': current[0], 'storage': {'status': 'ready'}}, headers={'X-AstroPhoto-Runtime-ID': 'host'})
        if request.url.path.endswith('/catalog-import'):
            import json
            operation.append(json.loads(request.content)['operation_id'])
            raise httpx.ReadTimeout('lost', request=request)
        if request.url.path.endswith('/IMP-' + operation[0].replace('-', '')[:8].upper()):
            pytest.fail('short task ID could resolve to a different import')
        if request.url.path.endswith('/' + operation[0]):
            return httpx.Response(200, json={'operation_id': operation[0], 'phase': 'queued', 'status': 'queued', 'receipt': {}}, headers={'X-AstroPhoto-Runtime-ID': 'host'})
        return httpx.Response(404)

    async def run():
        server = create_server('http://127.0.0.1:8188', transport=httpx.MockTransport(respond), host_instance_id='host')
        async with Client(server, mode='legacy') as client:
            with pytest.raises(Exception, match='IMPORT_OUTCOME_UNKNOWN'):
                await client.call_tool('library_import', {'asset_type': 'video', 'name': 'Video', 'source_paths': ['C:/test.avi']})
            assert (await client.call_tool('library_import_status', {'task': operation[0]})).data['task'] == operation[0]
            alias = 'IMP-' + operation[0].replace('-', '')[:8].upper()
            assert (await client.call_tool('library_import_status', {'task': alias})).data['task'] == alias
            current[0] = 'replacement'
            with pytest.raises(Exception, match='TASK_ORIGIN_UNAVAILABLE'):
                await client.call_tool('library_import_status', {'task': operation[0]})
    asyncio.run(run())


def test_status_probe_rejects_replaced_host():
    import httpx
    import pytest
    from astrophoto_mcp.api.status import inspect_host
    from astrophoto_mcp.api.http import HTTPSession

    seen = []
    def respond(request):
        seen.append((request.url.path, request.headers.get('X-AstroPhoto-Runtime-ID')))
        return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
            'runtime': {'routes_registered': True}})
    async def run():
        transport = httpx.MockTransport(respond)
        with pytest.raises(Exception, match='TARGET_INSTANCE_MISMATCH'):
            await inspect_host('http://127.0.0.1:8188', transport,
                               session=HTTPSession(transport, host_instance_id='original'))
    asyncio.run(run())
    assert seen == [('/astrophoto/v1/status', 'original')]


def test_import_status_resolves_task_from_host_after_data_root_move(tmp_path):
    import httpx
    from astrophoto_mcp.runtime import task_origins
    from astrophoto_mcp.server import create_server

    previous, current = tmp_path / 'previous', tmp_path / 'current'
    current.mkdir()
    operation = '12345678-1234-4234-8234-123456789abc'
    task = 'IMP-12345678'
    task_origins.record_operation(previous, operation, task, 'storage')
    assert task_origins.query_origin(current, task) is None
    seen = []

    def respond(request):
        seen.append((request.method, request.url.path, request.headers.get('X-AstroPhoto-Instance-ID')))
        if request.url.path == '/astrophoto/v1/status':
            return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
                'runtime': {'routes_registered': True}, 'data_home': str(current),
                'storage_instance_id': 'storage', 'storage': {'status': 'ready'}},
                headers={'X-AstroPhoto-Runtime-ID': 'host'})
        return httpx.Response(200, json={'operation_id': operation, 'phase': 'importing', 'status': 'running',
                                         'receipt': {'copied': 2}}, headers={'X-AstroPhoto-Runtime-ID': 'host'})

    async def run():
        server = create_server('http://127.0.0.1:8188', transport=httpx.MockTransport(respond), host_instance_id='host')
        async with Client(server, mode='legacy') as client:
            result = (await client.call_tool('library_import_status', {'task': task})).data
            assert result['task'] == task and result['imported'] == 2
    asyncio.run(run())
    assert seen == [('GET', '/astrophoto/v1/status', None),
                    ('GET', '/astrophoto/v1/library/catalog-import/' + task, 'storage')]


def test_import_origin_is_recorded_before_submission_and_collision_fails(tmp_path):
    import httpx
    import pytest
    from astrophoto_mcp.runtime import task_origins
    from astrophoto_mcp.server import create_server

    root = tmp_path / 'data'
    root.mkdir()
    operation = '12345678-1234-4234-8234-123456789abc'
    task_origins.record_operation(root, operation, 'IMP-12345678', 'old')
    with pytest.raises(Exception, match='TASK_ORIGIN_STORAGE_ERROR'):
        task_origins.record_operation(root, '12345678-0000-4000-8000-000000000000', 'IMP-12345678', 'new')
    assert task_origins.query_origin(root, 'IMP-12345678') == ('old', operation)

    def respond(request):
        if request.url.path == '/astrophoto/v1/status':
            return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
                'runtime': {'routes_registered': True}, 'data_home': str(root),
                'storage_instance_id': 'storage', 'storage': {'status': 'ready'}}, headers={'X-AstroPhoto-Runtime-ID': 'host'})
        pytest.fail('submission must not be sent when origin persistence fails')

    async def run():
        server = create_server('http://127.0.0.1:8188', transport=httpx.MockTransport(respond), host_instance_id='host')
        from unittest.mock import patch
        with patch.object(task_origins, 'record_operation', side_effect=OSError('unavailable')):
            async with Client(server, mode='legacy') as client:
                with pytest.raises(Exception):
                    await client.call_tool('library_import', {'asset_type': 'video', 'name': 'Video', 'source_paths': ['C:/test.avi']})
    asyncio.run(run())


def test_ready_root_receives_embedded_logs(tmp_path):
    from astrophoto_mcp.runtime.runlog import RunLog
    root = tmp_path / 'ready'
    root.mkdir()
    async def run():
        log = RunLog(root, root_provider=lambda: root)
        async with log.lifespan():
            log.record('mcp.tool', 'version', 'finished', outcome='succeeded')
    asyncio.run(run())
    assert list((root / 'runtime' / 'logs' / 'mcp').glob('*.jsonl'))


def test_modern_http_unknown_agent_pagination_and_confirmation(monkeypatch, tmp_path):
    import httpx
    import pytest
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryClient, LibraryAPI
    from astrophoto_mcp.runtime.connections import SessionObserver
    from astrophoto_mcp.server import create_server
    from astrophoto_mcp.operations.equipment import records as equipment_records

    storage = ['one']
    deleted = []
    async def listing(api, kind, query='', archive='active', sort='name_asc', cursor=None,
                      limit=50, equipment_type=None, expected_instance=None):
        row = {'name': 'first' if cursor is None else 'second', 'equipment_type': 'camera',
               'product_name': 'camera'}
        return {'items': [row], 'total': 2, 'next': 'cursor' if cursor is None else None}
    async def find_name(client, name, *args, **kwargs):
        return {'id': 'asset-1' if name == 'one' else 'asset-2', 'name': name,
                'asset_type': 'image_result', 'revision': 1}
    async def send(self, method, route, **kwargs):
        assert route == 'status'
        return 200, {'storage_instance_id': storage[0]}
    async def named_request(self, method, route, *, body=None, expected_instance=None):
        if route == 'named/deletion-impact':
            return {'id': '12345678-1234-4123-8123-123456789abc', 'member_id': None,
                    'impact_revision': 'revision', 'associated': 1}
        assert route == 'named/delete' and body['expected_id'] == '12345678-1234-4123-8123-123456789abc'
        deleted.append(route)
        return {'deleted': True}
    def respond(request):
        return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
            'runtime': {'routes_registered': True}, 'data_home': str(tmp_path),
            'storage_instance_id': storage[0], 'storage': {'status': 'ready'}})
    monkeypatch.setattr(equipment_records, 'listing', listing)
    monkeypatch.setattr(LibraryAPI, '_send', send)
    monkeypatch.setattr(LibraryClient, 'named_request', named_request)


    async def run():
        registry = ConnectionRegistry()
        mcp = create_server('http://127.0.0.1:8188', transport=httpx.MockTransport(respond), connections=registry)
        app = SessionObserver(mcp.http_app(path='/mcp', stateless_http=False), registry)
        sock = socket.socket()
        sock.bind(('127.0.0.1', 0))
        sock.listen()
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level='error', lifespan='on'))
        running = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started:
            if running.done():
                await running
                raise AssertionError('HTTP server failed to start')
            await asyncio.sleep(.01)
        try:
            async with Client(f'http://127.0.0.1:{port}/mcp') as client:
                assert not (await client.call_tool('connect', {'role': 'unknown'})).data['associated']
                page = (await client.call_tool('equipment_list', {'limit': 1})).data
                handle = page['continue_with']
                assert len(handle) == 32
                assert (await client.call_tool('equipment_list', {'continue_with': handle})).data['items'][0]['name'] == 'second'
                storage[0] = 'two'
                with pytest.raises(ToolError, match='CONTINUATION_EXPIRED'):
                    await client.call_tool('equipment_list', {'continue_with': handle})
                storage[0] = 'one'
                mcp._astrophoto_short_state['pagination:' + handle]['expires'] = 0
                with pytest.raises(ToolError, match='CONTINUATION_EXPIRED'):
                    await client.call_tool('equipment_list', {'continue_with': handle})
                impact = (await client.call_tool('library_deletion_impact', {'name': 'one'})).data
                code = impact['confirmation']
                with pytest.raises(ToolError, match='CONFIRMATION_EXPIRED'):
                    await client.call_tool('library_remove', {'name': 'two', 'confirmation': code, 'confirmed': True})
                storage[0] = 'two'
                with pytest.raises(ToolError, match='CONFIRMATION_EXPIRED'):
                    await client.call_tool('library_remove', {'name': 'one', 'confirmation': code, 'confirmed': True})
                storage[0] = 'one'
                assert (await client.call_tool('library_remove', {'name': 'one', 'confirmation': code, 'confirmed': True})).data['removed']
                impact = (await client.call_tool('library_deletion_impact', {'name': 'one'})).data
                code = impact['confirmation']
                mcp._astrophoto_short_state['deletion:' + code]['expires'] = 0
                with pytest.raises(ToolError, match='CONFIRMATION_EXPIRED'):
                    await client.call_tool('library_remove', {'name': 'one', 'confirmation': code, 'confirmed': True})
                assert len(deleted) == 1
        finally:
            server.should_exit = True
            await running
            sock.close()
    asyncio.run(run())


def test_private_route_blocks_old_host_and_requires_positive_identity():
    import httpx
    import pytest
    from astrophoto_mcp.api.http import HTTPSession, PublicHTTP

    prefix = '/astrophoto-instance/secret-token/'
    paths = []
    mode = ['old']
    def respond(request):
        paths.append((request.method, request.url.path))
        if mode[0] == 'old':
            return httpx.Response(404 if request.url.path.startswith(prefix) else 200, json={})
        identity = 'host' if mode[0] == 'correct' else 'other'
        return httpx.Response(200, json={'ok': True}, headers={'X-AstroPhoto-Runtime-ID': identity})
    async def run():
        transport = httpx.MockTransport(respond)
        api = PublicHTTP('http://127.0.0.1:8188/', transport,
                         session=HTTPSession(transport, host_instance_id='host', route_prefix=prefix))
        for identity in ('old', 'wrong'):
            mode[0] = identity
            with pytest.raises(Exception, match='TARGET_INSTANCE_MISMATCH') as error:
                await api.request_object('POST', 'equipment', body={})
            assert 'secret-token' not in str(error.value)
        assert paths == [('GET', prefix + 'astrophoto/v1/status')] * 2
        mode[0] = 'correct'
        assert await api.request_object('POST', 'equipment', body={}) == {'ok': True}
        assert paths[-2:] == [('GET', prefix + 'astrophoto/v1/status'), ('POST', prefix + 'astrophoto/v1/equipment')]
        with pytest.raises(Exception, match='native host endpoint'):
            await api.get('queue')
    asyncio.run(run())


def test_private_route_is_redacted_in_httpx_logs(caplog):
    import httpx
    import logging
    from astrophoto_mcp.api.http import HTTPSession, PublicHTTP

    async def run():
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={}, headers={'X-AstroPhoto-Runtime-ID': 'host'}))
        api = PublicHTTP('http://127.0.0.1:8188/', transport,
                         session=HTTPSession(transport, host_instance_id='host', route_prefix='/astrophoto-instance/private-token/'))
        await api.request_object('GET', 'equipment')
    with caplog.at_level(logging.INFO, logger='httpx'):
        asyncio.run(run())
    assert '[redacted]' in caplog.text
    assert 'private-token' not in caplog.text
