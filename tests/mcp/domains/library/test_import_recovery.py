import asyncio

from fastmcp import Client



def test_import_unknown_receipt_recovers_only_from_original_storage(tmp_path):
    import httpx
    import pytest
    from astrophoto.mcp.server import create_server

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


def test_import_status_resolves_task_from_host_when_origin_record_is_missing(tmp_path):
    import httpx
    from astrophoto.mcp.runtime import task_origins
    from astrophoto.mcp.server import create_server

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
    from astrophoto.mcp.runtime import task_origins
    from astrophoto.mcp.server import create_server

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
