"""Provide isolated listener, settings and storage roots for public tests."""

from unittest.mock import Mock
from uuid import uuid4

import pytest
from tests.support.temp_roots import open_isolated_appdata_root


@pytest.fixture
def runtime_without_database(monkeypatch):
    """Exercise host admission and protocol handlers without persistent operations.

    Args:
        monkeypatch: Restore the storage boundary and startup recovery after this test.
    """
    from astrophoto import app
    from astrophoto.storage.library import runtime as library_runtime_module

    library_instance_identifier = str(uuid4())
    runtime_transaction_stub = Mock(spec_set=library_runtime_module.DatabaseTransactionManager)
    runtime_transaction_stub.library_instance_id = library_instance_identifier
    runtime_transaction_stub.open_read_session.side_effect = AssertionError("Unexpected database read")
    runtime_transaction_stub.open_write_transaction.side_effect = AssertionError("Unexpected database write")
    monkeypatch.setattr(
        library_runtime_module.LibraryPostgresManager,
        "open_library_database",
        Mock(return_value=(library_instance_identifier, None)),
    )
    monkeypatch.setattr(library_runtime_module, "DatabaseTransactionManager", Mock(return_value=runtime_transaction_stub))
    monkeypatch.setattr(app, "recover_startup_operations", lambda media_runtime_service: None)
    yield
    runtime_transaction_stub.open_read_session.assert_not_called()
    runtime_transaction_stub.open_write_transaction.assert_not_called()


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
