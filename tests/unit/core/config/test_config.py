"""Check configuration loading and validation from an isolated home."""

import pytest
from pydantic import ValidationError

from astrophoto.core.config import (
    RuntimeLoggingSettings,
    load_mcp_settings,
    load_runtime_settings,
)
from astrophoto.core.config.system import RuntimePostgresSettings
from astrophoto.core.errors.exceptions import OperationFailureEvidence, StartupConfigurationError

pytestmark = pytest.mark.usefixtures("isolated_settings_home")


def test_internal_settings_do_not_read_environment_overrides(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATABASE", "not-json")
    monkeypatch.setenv("ASTROPHOTO_LOGGING", "not-json")
    loaded_runtime_settings = load_runtime_settings()
    assert loaded_runtime_settings.library_root_path == tmp_path / ".astrophoto"
    assert not loaded_runtime_settings.library_root_path.exists()
    assert loaded_runtime_settings.runtime_system_settings.runtime_postgres_settings.lock_timeout_seconds == 3.0
    assert loaded_runtime_settings.runtime_system_settings.runtime_logging_settings == RuntimeLoggingSettings()


@pytest.mark.parametrize("data_home_environment_text", [None, ""])
def test_defaults_do_not_create_storage(tmp_path, monkeypatch, data_home_environment_text):
    if data_home_environment_text is not None:
        monkeypatch.setenv("ASTROPHOTO_DATA_HOME", data_home_environment_text)
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    loaded_runtime_settings = load_runtime_settings()
    assert loaded_runtime_settings.library_root_path == tmp_path / ".astrophoto"
    assert not loaded_runtime_settings.library_root_path.exists()
    assert load_mcp_settings().mcp_listener_url == "http://127.0.0.1:8765/mcp"


def test_reloading_environment_preserves_previous_settings_snapshot(tmp_path, monkeypatch):
    configured_data_home_path = tmp_path / "Test Data"
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(configured_data_home_path))
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "9200")
    original_runtime_settings = load_runtime_settings()
    assert original_runtime_settings.library_root_path == configured_data_home_path
    assert load_mcp_settings().mcp_listener_url == "http://127.0.0.1:9200/mcp"
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", "~/other")
    reloaded_runtime_settings = load_runtime_settings()
    assert reloaded_runtime_settings.library_root_path == tmp_path / "other"
    assert original_runtime_settings.library_root_path == configured_data_home_path
    assert not configured_data_home_path.exists()


def test_renamed_fields_do_not_add_environment_names(tmp_path, monkeypatch):
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    monkeypatch.setenv("ASTROPHOTO_CONFIGURATION_ROOT_PATH", str(tmp_path / "other"))
    monkeypatch.setenv("ASTROPHOTO_MCP_LISTENER_PORT", "9999")
    assert load_runtime_settings().library_root_path == tmp_path / ".astrophoto"
    assert load_mcp_settings().mcp_listener_port == 8765


def test_class_keyword_model_configuration_preserves_rules(monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", "9")
    loaded_mcp_settings = load_mcp_settings()
    assert loaded_mcp_settings.graceful_shutdown_seconds == 9
    with pytest.raises(ValidationError):
        loaded_mcp_settings.graceful_shutdown_seconds = 8
    with pytest.raises(ValidationError):
        RuntimeLoggingSettings(slow_background_request_ms="2000")
    with pytest.raises(ValidationError):
        RuntimeLoggingSettings(unknown_setting=1)


@pytest.mark.parametrize("invalid_data_home_value", ["relative/data", "  ", ".."])
def test_reject_invalid_data_home(monkeypatch, invalid_data_home_value):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", invalid_data_home_value)
    with pytest.raises(StartupConfigurationError) as captured_configuration_error:
        load_runtime_settings()
    assert "data_home" in captured_configuration_error.value.public_error_details["fields"]


@pytest.mark.parametrize("listener_port_number", [1, 65535])
def test_mcp_listener_port_accepts_boundary_values(monkeypatch, listener_port_number):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(listener_port_number))
    monkeypatch.setenv("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", "8")
    loaded_mcp_settings = load_mcp_settings()
    assert loaded_mcp_settings.mcp_listener_port == listener_port_number
    assert loaded_mcp_settings.graceful_shutdown_seconds == 8
    assert loaded_mcp_settings.mcp_listener_origin == f"http://127.0.0.1:{listener_port_number}"
    assert loaded_mcp_settings.mcp_listener_url == loaded_mcp_settings.mcp_listener_origin + "/mcp"


@pytest.mark.parametrize("listener_port_number", [1, 65535])
def test_explicit_listener_port_override_accepts_boundary_values(monkeypatch, listener_port_number):
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    assert load_mcp_settings(listener_port_number).mcp_listener_port == listener_port_number


def test_explicit_listener_port_override_supersedes_environment(monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "invalid")
    assert load_mcp_settings(9300).mcp_listener_port == 9300


@pytest.mark.parametrize(
    ("listener_port_number", "expected_validation_code"),
    [(0, "greater_than_equal"), (65536, "less_than_equal")],
)
def test_explicit_listener_port_override_rejects_invalid_values(
    monkeypatch, listener_port_number, expected_validation_code
):
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    with pytest.raises(StartupConfigurationError) as captured_configuration_error:
        load_mcp_settings(listener_port_number)
    assert captured_configuration_error.value.public_error_details == {
        "fields": {"port": expected_validation_code}
    }


@pytest.mark.parametrize(
    "invalid_port_text,expected_validation_code",
    [
        ("0", "greater_than_equal"),
        ("-1", "value_error"),
        ("65536", "less_than_equal"),
        ("secret", "value_error"),
        ("3.14", "value_error"),
        (" ", "value_error"),
        ("1_000", "value_error"),
        ("1.0", "value_error"),
        ("１２", "value_error"),
    ],
)
def test_invalid_listener_port_exposes_only_validation_code(monkeypatch, invalid_port_text, expected_validation_code):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", invalid_port_text)
    with pytest.raises(StartupConfigurationError) as captured_configuration_error:
        load_mcp_settings()
    assert captured_configuration_error.value.failure_diagnostic_evidence == OperationFailureEvidence(
        "load_mcp_config", "invalid_settings"
    )
    assert captured_configuration_error.value.public_error_details == {"fields": {"port": expected_validation_code}}


def test_postgres_budget_requires_two_pools_and_five_spare_connections():
    """Two pools of three regular and two overflow connections need fifteen slots in total."""
    accepted_postgres_settings = RuntimePostgresSettings(pool_size=3, max_overflow=2, max_connections=15)
    assert accepted_postgres_settings.maximum_server_connection_count == 15
    with pytest.raises(ValueError, match="Insufficient PostgreSQL connection budget"):
        RuntimePostgresSettings(pool_size=3, max_overflow=2, max_connections=14)


def test_configuration_errors_redact_rejected_inputs(tmp_path, monkeypatch):
    """Public configuration errors must not expose environment or TOML values."""
    secret_marker_value = "private-config-marker-8123"
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", secret_marker_value)
    with pytest.raises(StartupConfigurationError) as captured_configuration_error:
        load_mcp_settings()
    captured_configuration_failure = captured_configuration_error.value
    assert captured_configuration_failure.public_error_details == {"fields": {"port": "value_error"}}
    assert secret_marker_value not in "\n".join(
        (
            str(captured_configuration_failure),
            repr(captured_configuration_failure),
            repr(captured_configuration_failure.public_error_details),
            repr(captured_configuration_failure.failure_diagnostic_evidence),
        )
    )

    monkeypatch.delenv("ASTROPHOTO_MCP_PORT")
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", secret_marker_value)
    with pytest.raises(StartupConfigurationError) as captured_configuration_error:
        load_runtime_settings()
    captured_configuration_failure = captured_configuration_error.value
    assert captured_configuration_failure.public_error_details == {"fields": {"data_home": "invalid_path"}}
    assert captured_configuration_failure.failure_diagnostic_evidence == OperationFailureEvidence(
        "resolve_data_home", "home_unavailable"
    )
    assert secret_marker_value not in "\n".join(
        (
            str(captured_configuration_failure),
            repr(captured_configuration_failure),
            repr(captured_configuration_failure.public_error_details),
            repr(captured_configuration_failure.failure_diagnostic_evidence),
        )
    )

    monkeypatch.delenv("ASTROPHOTO_DATA_HOME")
    invalid_settings_directory = tmp_path / "invalid-toml"
    invalid_settings_directory.mkdir()
    preference_document_path = invalid_settings_directory / "preferences.toml"
    preference_document_path.write_text(f"[preview]\nhover_delay_ms = '{secret_marker_value}'\n", encoding="utf8")
    with pytest.raises(StartupConfigurationError) as captured_configuration_error:
        load_runtime_settings(invalid_settings_directory)
    captured_configuration_failure = captured_configuration_error.value
    assert captured_configuration_failure.public_error_details is None
    assert captured_configuration_failure.failure_diagnostic_evidence == OperationFailureEvidence(
        "load_config", "invalid_preferences"
    )
    assert secret_marker_value not in "\n".join(
        (
            str(captured_configuration_failure),
            repr(captured_configuration_failure),
            repr(captured_configuration_failure.public_error_details),
            repr(captured_configuration_failure.failure_diagnostic_evidence),
        )
    )


@pytest.mark.parametrize(
    "listener_environment_key",
    ["ASTROPHOTO_MCP_PORT", "ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS"],
)
def test_invalid_listener_does_not_block_application_settings(tmp_path, monkeypatch, listener_environment_key):
    monkeypatch.setenv(listener_environment_key, "invalid")
    assert load_runtime_settings().library_root_path == tmp_path / ".astrophoto"
    with pytest.raises(StartupConfigurationError):
        load_mcp_settings()
