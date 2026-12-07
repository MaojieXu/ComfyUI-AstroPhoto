import asyncio

import httpx
import pytest
from fastmcp import Client

from astrophoto_mcp.discovery import DESCRIPTIONS, ENTRY_POINTS, category_for
from astrophoto_mcp.server import create_server


@pytest.mark.parametrize('mode', ['auto', 'legacy'])
@pytest.mark.parametrize('address', ['http://127.0.0.1:8188', 'http://example.test'])
def test_category_catalog_and_direct_calls(monkeypatch, mode, address):
    monkeypatch.delenv('COMFYUI_URL', raising=False)

    async def run():
        server = create_server(address)
        async with Client(server, mode=mode) as client:
            assert {t.name for t in await client.list_tools()} == ENTRY_POINTS
            token = server.local_provider.transforms[0]._bypass.set(True)
            try:
                underlying = await server.local_provider.list_tools()
            finally:
                server.local_provider.transforms[0]._bypass.reset(token)
            assert all(t.name in ENTRY_POINTS or category_for(t.name) for t in underlying)
            result = await client.call_tool('list_tool_categories', {})
            categories = {item['name'] for item in result.data['categories']}
            assert categories == (set(DESCRIPTIONS) if address != 'http://example.test' else {'connection'})
            names = set()
            for category in categories:
                page = (await client.call_tool('list_category_tools', {'category': category})).data
                for tool in page['tools']:
                    assert tool['name'] not in names
                    assert category_for(tool['name']) == category
                    assert tool['description'] and tool['inputSchema']['type'] == 'object'
                    names.add(tool['name'])
            assert 'connection_select' not in names
            assert names == {tool.name for tool in underlying} - ENTRY_POINTS
            if address == 'http://example.test':
                assert names == {'version', 'connection_status'}
            assert 'workflow_export' not in names
            assert (await client.call_tool('call_tool', {'name': 'version'})).data == (await client.call_tool('version', {})).data
            assert (await client.call_tool('call_tool', {'name': 'list_tool_categories'}, raise_on_error=False)).is_error
            assert (await client.call_tool('call_tool', {'name': 'missing'}, raise_on_error=False)).is_error
            canvas = await client.call_tool('list_category_tools', {'category': 'canvas'})
            assert {tool['name'] for tool in canvas.data['tools']} == (set() if address == 'http://example.test' else {
                'canvas_list_sessions', 'canvas_get', 'canvas_find_nodes', 'canvas_apply',
                'canvas_command_status', 'node_search', 'node_describe',
                'canvas_list_subgraphs', 'canvas_open_subgraph',
            })
    asyncio.run(run())


def test_proxy_preserves_structured_status_and_validation_error():
    def respond(request):
        if request.url.path.endswith('/system_stats'):
            return httpx.Response(200, json={'system': {'os': 'test'}})
        return httpx.Response(200, json={'AstroPhotoFileSource': {}})

    async def run():
        async with Client(create_server('http://example.test', transport=httpx.MockTransport(respond))) as client:
            direct = await client.call_tool('connection_status', {})
            proxy = await client.call_tool('call_tool', {'name': 'connection_status'})
            assert direct.structured_content["source"] == "bound"
            assert proxy.structured_content == direct.structured_content
            assert proxy.content == direct.content
            error = await client.call_tool('call_tool', {'name': 'version', 'arguments': {'extra': 1}},
                                           raise_on_error=False)
            assert error.is_error
    asyncio.run(run())
