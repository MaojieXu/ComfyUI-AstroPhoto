import pytest

from astrophoto.mcp.server import create_server
from mcp.types import Tool
from tests.mcp.support import HostServicesDouble

@pytest.fixture
def host_services():
    """Build an injected host-service double whose calls are recorded on the object."""
    return HostServicesDouble


@pytest.fixture(autouse=True)
def isolated_log_root(monkeypatch, tmp_path):
    monkeypatch.setenv("ASTROPHOTO_MCP_LOG_DATA_ROOT", str(tmp_path))


@pytest.fixture
def server():
    # No HTTP connection is made while constructing or inspecting this server.
    return create_server("http://127.0.0.1:1")


@pytest.fixture
def business_tools():
    async def discover(client):
        categories = (await client.call_tool('list_tool_categories', {})).data['categories']
        pages = [await client.call_tool('list_category_tools', {'category': c['name']}) for c in categories]
        return [Tool.model_validate(item) for page in pages for item in page.data['tools']]

    return discover
