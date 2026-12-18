"""Isolate MCP startup settings from the developer's shell."""

import pytest


@pytest.fixture(autouse=True)
def clean_listener_environment(monkeypatch):
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    monkeypatch.delenv("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", raising=False)
