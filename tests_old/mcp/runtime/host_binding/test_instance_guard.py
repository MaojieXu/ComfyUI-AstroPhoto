import asyncio

import pytest
from fastmcp.exceptions import ToolError
from fastmcp import Client

from astrophoto.mcp.server import create_server
from tests.mcp.support import HOST_URL, HostServicesDouble, ProjectCalls


def test_import_status_rejects_a_receipt_for_another_operation():
    from astrophoto.mcp.operations.library.imports import import_status
    from tests.mcp.support import ImportCalls

    operation = '12345678-1234-4123-8123-123456789abc'
    services = HostServicesDouble(imports=ImportCalls({'status': {
        'operation_id': '87654321-1234-4123-8123-123456789abc', 'phase': 'queued', 'status': 'queued',
        'receipt': {}}}))

    async def run():
        with pytest.raises(ToolError, match='INVALID_RESPONSE'):
            await import_status(services, task=operation)

    asyncio.run(run())


def test_project_page_rejects_an_empty_cursor():
    services = HostServicesDouble(projects=ProjectCalls({'project_read': {'items': [], 'total': 0, 'next': ''}}))

    async def run():
        async with Client(create_server(HOST_URL,
                                        services=services), mode='legacy') as client:
            result = await client.call_tool('project_list', {}, raise_on_error=False)
            assert result.is_error and 'INVALID_RESPONSE' in result.content[0].text
            assert 'empty continuation cursor' in result.content[0].text

    asyncio.run(run())
    assert services.projects.calls == [('project_read',
                                        {'q': '', 'sort': 'name_asc', 'limit': '50'}, None)]
