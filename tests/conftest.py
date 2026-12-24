"""Provide isolated listener, settings and storage roots for public tests."""

import pytest
from tests.support.temp_roots import local_appdata_root


@pytest.fixture(autouse=True)
def clean_listener_environment(monkeypatch):
    """Keep the developer's listener overrides out of test instances."""
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    monkeypatch.delenv("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", raising=False)


@pytest.fixture
def isolated_settings_home(tmp_path, monkeypatch):
    """Keep configuration discovery inside a temporary home for opt-in suites."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)


@pytest.fixture
def tmp_path(tmp_path, request):
    """Allow the PostgreSQL child to inherit ordinary permissions in host-facing tests."""
    if not {"integration", "contract"}.intersection(request.path.parts):
        yield tmp_path
        return
    with local_appdata_root() as work:
        yield work
