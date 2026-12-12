import asyncio

import httpx
import pytest
from fastmcp.exceptions import ToolError
from fastmcp import Client

from astrophoto.mcp.server import create_server
from tests.mcp.support import HOST_URL, HostServicesDouble, ProjectCalls


def test_explicit_instance_is_forwarded_by_the_remaining_http_client():
    """The public HTTP client still pins the instance header before it sends a business request."""

    seen = []

    def respond(request):
        seen.append((request.method, request.headers.get('X-AstroPhoto-Instance-ID')))
        if request.headers.get('X-AstroPhoto-Instance-ID') != 'current-instance':
            return httpx.Response(409, json={'error': {'code': 'TARGET_INSTANCE_MISMATCH'}})
        return httpx.Response(200, json={'items': [], 'next': None})

    async def run():
        from astrophoto.mcp.api.http import PublicHTTP

        transport = httpx.MockTransport(respond)
        api = PublicHTTP('http://127.0.0.1:8188', transport)
        with pytest.raises(ToolError, match='TARGET_INSTANCE_MISMATCH'):
            await api.request_object('GET', 'status', expected_instance='old-instance')
        status = await api.request_object('GET', 'status', expected_instance='current-instance')
        assert status['items'] == []

    asyncio.run(run())
    assert seen == [('GET', 'old-instance'), ('GET', 'current-instance')]


def test_import_status_rejects_a_receipt_for_another_operation():
    from astrophoto.mcp.operations.library.imports import import_status
    from tests.mcp.support import HOST_INSTANCE, ImportCalls

    operation = '12345678-1234-4123-8123-123456789abc'
    services = HostServicesDouble(imports=ImportCalls({'status': {
        'operation_id': '87654321-1234-4123-8123-123456789abc', 'phase': 'queued', 'status': 'queued',
        'receipt': {}}}))

    async def run():
        with pytest.raises(ToolError, match='INVALID_RESPONSE'):
            await import_status(services, task=f'v1.{HOST_INSTANCE}.{operation}')

    asyncio.run(run())


def test_project_page_rejects_an_empty_cursor():
    services = HostServicesDouble(projects=ProjectCalls({'project_read': {'items': [], 'total': 0, 'next': ''}}))

    def unexpected_request(request):
        pytest.fail(f"unexpected HTTP call in isolated test: {request.method} {request.url.path}")

    async def run():
        async with Client(create_server(HOST_URL, transport=httpx.MockTransport(unexpected_request),
                                        services=services), mode='legacy') as client:
            result = await client.call_tool('project_list', {}, raise_on_error=False)
            assert result.is_error and 'INVALID_RESPONSE' in result.content[0].text
            assert 'empty continuation cursor' in result.content[0].text

    asyncio.run(run())
    assert services.projects.calls == [('project_read', '11111111-1111-4111-8111-111111111111',
                                        {'q': '', 'sort': 'name_asc', 'limit': '50'}, None)]
