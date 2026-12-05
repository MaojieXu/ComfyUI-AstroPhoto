import pytest

from astrophoto_mcp.server import create_server


@pytest.fixture(autouse=True)
def isolated_log_root(monkeypatch, tmp_path):
    monkeypatch.setenv("ASTROPHOTO_MCP_LOG_DATA_ROOT", str(tmp_path))


@pytest.fixture
def server():
    # No HTTP connection is made while constructing or inspecting this server.
    return create_server("http://127.0.0.1:1")
