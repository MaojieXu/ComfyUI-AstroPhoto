"""Provide isolated listener, settings and storage roots for public tests."""

import pytest
from tests.support.temp_roots import open_isolated_appdata_root


@pytest.fixture(autouse=True)
def clean_listener_environment(monkeypatch):
    """Keep the developer's listener overrides out of test instances.

    Args:
        monkeypatch: Pytest fixture used to clear listener environment variables.
    """
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    monkeypatch.delenv("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", raising=False)


@pytest.fixture
def isolated_settings_home(tmp_path, monkeypatch):
    """Keep configuration discovery inside a temporary home for opt-in suites.

    Args:
        tmp_path: Pytest temporary directory used as the isolated home.
        monkeypatch: Pytest fixture used to update home environment variables.
    """
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)


@pytest.fixture(name="tmp_path")
def postgres_accessible_temporary_root(tmp_path, request):
    """Provide a temporary root that PostgreSQL child processes can access.

    Integration and contract tests receive an isolated LOCALAPPDATA root with
    ordinary permissions. Other tests keep the regular pytest temporary root.

    Args:
        tmp_path: Built-in pytest temporary directory resolved from the parent fixture.
        request: Current test request whose path selects host-facing isolation.
    """
    if not {"integration", "contract"}.intersection(request.path.parts):
        yield tmp_path
        return
    with open_isolated_appdata_root() as custom_temporary_root:
        yield custom_temporary_root
