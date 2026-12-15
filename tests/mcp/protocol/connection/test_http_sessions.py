import asyncio
import socket

import uvicorn
from fastmcp import Client

from astrophoto.mcp.runtime.connections import ConnectionRegistry
from astrophoto.mcp.server import create_http_app


def test_http_connections_track_canvas_changes_and_remove_confirmed_disconnect():
    from uuid import uuid4
    from tests.mcp.support import HOST_URL, canvas_services

    async def run():
        registry = ConnectionRegistry()
        page, target = str(uuid4()), str(uuid4())
        from io import BytesIO
        from PIL import Image

        async def compare(canvas_id, node_id, port, direction, pair, **view):
            assert pair and view["frame_id"] == "frame"
            images = []
            for value in (51, 77):
                stream = BytesIO()
                Image.new("L", (6, 4), value).save(stream, "PNG")
                images.append(stream.getvalue())
            return dict(canvas_id=canvas_id, node_id=node_id, port=port, direction=direction,
                        state="ready", frame_id="frame", best="one", current="two",
                        images=[dict(side="best", version="one"), dict(side="current", version="two")]), images

        services = canvas_services(page, [{'state': 'completed', 'revision': str(uuid4())}], target)
        services.canvas.preview = compare
        app = create_http_app(HOST_URL, registry,
                              services=services)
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
                    await a.call_tool('call_tool', {'name': 'node_update', 'arguments': {
                        'canvas_id': target, 'node_id': 1, 'command_id': str(uuid4()), 'parameters': {'factor': 3},
                    }})
                    assert registry.canvas_changes() == [{'session_id': page, 'target_id': target}]
                assert len(registry.snapshot()) == 1
            assert registry.snapshot() == []
            async with Client(f'http://127.0.0.1:{port}/mcp') as modern:
                from base64 import b64decode
                pair = await modern.call_tool("call_tool", dict(name="node_compare", arguments=dict(
                    canvas_id=target, node_id=1, port="result", frame_id="frame")))
                assert [Image.open(BytesIO(b64decode(item.data))).getpixel((0, 0))
                        for item in pair.content if item.type == "image"] == [51, 77]
                assert (await modern.call_tool('list_tool_categories', {})).data['categories']
                assert registry.snapshot() == []
        finally:
            server.should_exit = True
            await task
            sock.close()
    asyncio.run(run())


def test_modern_http_pagination_and_confirmation(monkeypatch, tmp_path):
    import pytest
    from fastmcp.exceptions import ToolError
    from astrophoto.mcp.runtime.connections import SessionObserver
    from astrophoto.mcp.server import create_server

    deleted = []
    from tests.mcp.support import HostServicesDouble, LibraryCalls

    class Library(LibraryCalls):
        async def deletion_impact(self, request):
            self.calls.append(('deletion_impact', request))
            return {'id': '12345678-1234-4123-8123-123456789abc', 'member_id': None,
                    'impact_revision': 'revision', 'associated': 1}

        async def delete_named(self, request):
            self.calls.append(('delete_named', request))
            assert request['expected_id'] == '12345678-1234-4123-8123-123456789abc'
            deleted.append(request['expected_id'])
            return {'deleted': True, 'id': request['expected_id']}

    class Bound(HostServicesDouble):
        async def page(self, kind, query):
            after = query.get('after')
            row = {'name': 'first' if after is None else 'second', 'equipment_type': 'camera',
                   'product_name': 'camera'}
            return {'items': [row], 'total': 2, 'next': None if after else 'cursor'}
    async def run():
        registry = ConnectionRegistry()
        mcp = create_server('http://127.0.0.1:8188',
                            connections=registry, services=Bound(library=Library()))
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
                mcp._astrophoto_short_state['pagination:' + handle]['expires'] = 0
                with pytest.raises(ToolError, match='CONTINUATION_EXPIRED'):
                    await client.call_tool('equipment_list', {'continue_with': handle})
                impact = (await client.call_tool('library_deletion_impact', {'name': 'one'})).data
                code = impact['confirmation']
                with pytest.raises(ToolError, match='CONFIRMATION_EXPIRED'):
                    await client.call_tool('library_remove', {'name': 'two', 'confirmation': code, 'confirmed': True})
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
