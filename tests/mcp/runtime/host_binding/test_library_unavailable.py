import asyncio

import pytest
from fastmcp import Client

from astrophoto.mcp.server import create_server
from tests.mcp.support import HOST_URL, HostServicesDouble, LibraryCalls


def test_library_tool_refuses_a_host_without_the_shared_service():
    async def exercise():
        server = create_server(HOST_URL)
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool("library_list", {}, raise_on_error=False)
            assert result.is_error
            text = result.content[0].text
            assert "HOST_NOT_BOUND" in text
            assert "panel" not in text.lower()
    asyncio.run(exercise())


def test_library_tool_reports_an_unregistered_extension():
    async def exercise():
        server = create_server(HOST_URL, services=HostServicesDouble(registered=False))
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool("library_list", {}, raise_on_error=False)
            assert result.is_error
            text = result.content[0].text
            assert "INSTANCE_UNAVAILABLE" in text and "extension is not registered" in text
            assert "panel" not in text.lower()
    asyncio.run(exercise())


@pytest.mark.parametrize(("phase", "message", "opens_panel"), [
    ("not_open", "Wait for automatic library startup, then check connection status again.", False),
    ("waiting_retry", "retries opening the library automatically", False),
    ("waiting_user", "follow the storage error and recovery actions", True),
])
def test_library_tool_reports_the_storage_phase(phase, message, opens_panel):
    async def exercise():
        server = create_server(HOST_URL, services=HostServicesDouble(phase=phase))
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool("library_list", {}, raise_on_error=False)
            assert result.is_error
            text = result.content[0].text
            assert "INSTANCE_UNAVAILABLE" in text and message in text
            assert ("open the astrophoto panel" in text.lower()) is opens_panel
    asyncio.run(exercise())


def test_library_tool_calls_the_catalog_service():
    library = LibraryCalls({"list_assets": {"items": [], "total": 0, "next": None}})
    services = HostServicesDouble(library=library)

    async def exercise():
        server = create_server(HOST_URL, services=services)
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool("library_list", {})
            assert not result.is_error
            assert result.data["items"] == [] and result.data["total"] == 0
    asyncio.run(exercise())
    assert [call[0] for call in library.calls] == ["list_assets"]
