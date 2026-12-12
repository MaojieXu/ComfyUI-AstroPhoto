import asyncio

import httpx
import pytest
from fastmcp.exceptions import ToolError

from astrophoto.mcp.api.library.client import LibraryAPI


def test_explicit_instance_header_is_forwarded_to_the_import_api():
    seen = []

    def respond(request):
        seen.append((request.method, request.headers.get('X-AstroPhoto-Instance-ID')))
        if request.headers.get('X-AstroPhoto-Instance-ID') != 'current-instance':
            return httpx.Response(409, json={'error': {'code': 'TARGET_INSTANCE_MISMATCH'}})
        return httpx.Response(200, json={'task': 'IMP-ABCDEF12', 'operation_id': '12345678-1234-4123-8123-123456789abc'})

    async def run():
        transport = httpx.MockTransport(respond)
        library = LibraryAPI('http://127.0.0.1:8188', transport)
        with pytest.raises(ToolError, match='TARGET_INSTANCE_MISMATCH'):
            await library.library_request('GET', 'catalog-import/12345678-1234-4123-8123-123456789abc',
                                          expected_instance='old-instance')
        payload = await library.library_request('GET', 'catalog-import/12345678-1234-4123-8123-123456789abc',
                                                expected_instance='current-instance')
        assert payload[1]['task'] == 'IMP-ABCDEF12'

    asyncio.run(run())
    assert seen == [('GET', 'old-instance'), ('GET', 'current-instance')]


def test_import_status_rejects_a_receipt_for_another_operation():
    operation = '12345678-1234-4123-8123-123456789abc'
    transport = httpx.MockTransport(lambda _request: httpx.Response(200, json={
        'operation_id': operation, 'phase': 'queued', 'status': 'queued', 'receipt': {}}))
    api = LibraryAPI('http://127.0.0.1:8188', transport)
    with pytest.raises(ToolError, match='INVALID_RESPONSE'):
        asyncio.run(api.import_request('GET', 'catalog-import/87654321-1234-4123-8123-123456789abc',
                                       result='operation_status'))


def test_project_page_rejects_an_empty_cursor():
    from astrophoto.mcp.api.projects.client import ProjectAPI

    transport = httpx.MockTransport(lambda _request: httpx.Response(200, json={"items": [], "next": ""}))
    api = ProjectAPI("http://127.0.0.1:8188", transport)
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        asyncio.run(api.page("projects", {}, None, 10))
