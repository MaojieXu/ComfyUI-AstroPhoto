import asyncio

import pytest
from fastmcp import Client

from astrophoto.mcp.discovery import DESCRIPTIONS, ENTRY_POINTS, category_for
from astrophoto.mcp.server import create_server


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
            assert 'equipment_groups' not in categories
            # Diagnostics tools need the built-in host binding.
            assert categories == (set(DESCRIPTIONS) - {'diagnostics'}
                                  if address != 'http://example.test' else set())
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
                assert names == set()
            assert not {'version', 'connection_status'} & names
            assert 'workflow_export' not in names
            assert (await client.call_tool('call_tool', {'name': 'version'}, raise_on_error=False)).is_error
            assert (await client.call_tool('call_tool', {'name': 'list_tool_categories'}, raise_on_error=False)).is_error
            assert (await client.call_tool('call_tool', {'name': 'missing'}, raise_on_error=False)).is_error
            retired = await client.call_tool('call_tool', {'name': 'optical_train_get'}, raise_on_error=False)
            assert retired.is_error and 'UNKNOWN_TOOL: optical_train_get' in retired.content[0].text
            equipment = await client.call_tool('list_category_tools', {'category': 'equipment'})
            assert {tool['name'] for tool in equipment.data['tools']} == (set() if address == 'http://example.test' else {
                'equipment_list', 'equipment_get', 'equipment_update', 'equipment_group_update', 'equipment_create', 'equipment_deletion_impact', 'equipment_delete',
                'equipment_group_list', 'equipment_group_get', 'equipment_group_create',
                'equipment_group_deletion_impact', 'equipment_group_delete',
            })
            canvas = await client.call_tool('list_category_tools', {'category': 'canvas'})
            assert {tool['name'] for tool in canvas.data['tools']} == (set() if address == 'http://example.test' else {
                'canvas_list_sessions', 'canvas_get', 'canvas_find_nodes',
                'canvas_list_subgraphs', 'canvas_open_subgraph',
            })
            workflow = (await client.call_tool('list_category_tools', {'category': 'workflow'})).data
            current = {tool['name'] for tool in workflow['tools']}
            if address != 'http://example.test':
                assert {'canvas_command_status', 'node_search', 'node_describe', 'workflow_canvases',
                        'workflow_inspect', 'workflow_get', 'workflow_replace', 'workflow_patch',
                        'node_inspect', 'node_update', 'workflow_save', 'workflow_save_as',
                        'node_preview', 'node_decide', 'node_compare'} <= current
                assert len(current) == 26
                for name in ('canvas_apply', 'node_input_inspect'):
                    removed = await client.call_tool('call_tool', {'name': name}, raise_on_error=False)
                    assert removed.is_error and 'UNKNOWN_TOOL' in removed.content[0].text
    asyncio.run(run())
