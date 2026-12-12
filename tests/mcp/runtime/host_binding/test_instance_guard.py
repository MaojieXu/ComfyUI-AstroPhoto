import asyncio

import httpx
import pytest
from fastmcp.exceptions import ToolError


def test_explicit_instance_is_forwarded_by_the_remaining_http_clients():
    """The public HTTP client still pins the instance header before it sends a business request."""

    seen = []

    def respond(request):
        seen.append((request.method, request.headers.get('X-AstroPhoto-Instance-ID')))
        if request.headers.get('X-AstroPhoto-Instance-ID') != 'current-instance':
            return httpx.Response(409, json={'error': {'code': 'TARGET_INSTANCE_MISMATCH'}})
        return httpx.Response(200, json={'items': [], 'next': None})

    async def run():
        from astrophoto.mcp.api.projects.client import ProjectAPI

        transport = httpx.MockTransport(respond)
        api = ProjectAPI('http://127.0.0.1:8188', transport)
        with pytest.raises(ToolError, match='TARGET_INSTANCE_MISMATCH'):
            await api.page('projects', {}, None, 10, expected_instance='old-instance')
        page = await api.page('projects', {}, None, 10, expected_instance='current-instance')
        assert page['items'] == []

    asyncio.run(run())
    assert seen == [('GET', 'old-instance'), ('GET', 'current-instance')]


def test_import_status_rejects_a_receipt_for_another_operation():
    from astrophoto.mcp.operations.library.imports import import_status
    from tests.mcp.support import HOST_INSTANCE, HostServicesDouble, ImportCalls

    operation = '12345678-1234-4123-8123-123456789abc'
    services = HostServicesDouble(imports=ImportCalls({'status': {
        'operation_id': '87654321-1234-4123-8123-123456789abc', 'phase': 'queued', 'status': 'queued',
        'receipt': {}}}))

    async def run():
        with pytest.raises(ToolError, match='INVALID_RESPONSE'):
            await import_status(services, task=f'v1.{HOST_INSTANCE}.{operation}')

    asyncio.run(run())


def test_project_page_rejects_an_empty_cursor():
    from astrophoto.mcp.api.projects.client import ProjectAPI

    transport = httpx.MockTransport(lambda _request: httpx.Response(200, json={"items": [], "next": ""}))
    api = ProjectAPI("http://127.0.0.1:8188", transport)
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        asyncio.run(api.page("projects", {}, None, 10))
