import asyncio
import socket

import uvicorn
from fastmcp import Client

from astrophoto.mcp.runtime.connections import ConnectionRegistry
from astrophoto.mcp.server import create_http_app


def test_http_connections_track_canvas_changes_and_remove_confirmed_disconnect(monkeypatch):
    from uuid import uuid4
    from astrophoto.mcp.api.canvas import CanvasClient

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
                async with Client(f'http://127.0.0.1:{port}/mcp', mode='legacy'):
                    assert len(registry.snapshot()) == 2
                    page, target = str(uuid4()), str(uuid4())
                    await a.call_tool('call_tool', {'name': 'canvas_apply', 'arguments': {
                        'session_id': page, 'target_id': target, 'expected_revision': str(uuid4()),
                        'command_id': str(uuid4()), 'commands': [{'action': 'add_node', 'node_type': 'Example'}],
                    }})
                    assert registry.canvas_changes() == [{'session_id': page, 'target_id': target}]
                assert len(registry.snapshot()) == 1
            assert registry.snapshot() == []
            async with Client(f'http://127.0.0.1:{port}/mcp') as modern:
                assert (await modern.call_tool('list_tool_categories', {})).data['categories']
                assert registry.snapshot() == []
        finally:
            server.should_exit = True
            await task
            sock.close()
    asyncio.run(run())


def test_modern_http_pagination_and_confirmation(monkeypatch, tmp_path):
    import httpx
    import pytest
    from fastmcp.exceptions import ToolError
    from astrophoto.mcp.api.library.client import LibraryClient, LibraryAPI
    from astrophoto.mcp.runtime.connections import SessionObserver
    from astrophoto.mcp.server import create_server

    storage = ['one']
    deleted = []
    from tests.mcp.support import HOST_URL, HostServicesDouble

    class Bound(HostServicesDouble):
        async def binding(self):
            return {'base_url': HOST_URL, 'registered': True, 'phase': 'ready',
                    'storage_instance_id': storage[0]}

        async def page(self, instance_id, kind, query):
            after = query.get('after')
            row = {'name': 'first' if after is None else 'second', 'equipment_type': 'camera',
                   'product_name': 'camera'}
            return {'items': [row], 'total': 2, 'next': None if after else 'cursor'}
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
    monkeypatch.setattr(LibraryAPI, '_send', send)
    monkeypatch.setattr(LibraryClient, 'named_request', named_request)


    async def run():
        registry = ConnectionRegistry()
        mcp = create_server('http://127.0.0.1:8188', transport=httpx.MockTransport(respond),
                            connections=registry, services=Bound())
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
