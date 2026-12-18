import tomllib
from pathlib import Path

import pytest

from astrophoto_new.core.config import load_config, load_mcp_config
from astrophoto_new.core.errors import ConfigurationError, FailureEvidence


@pytest.fixture
def metadata(tmp_path: Path) -> Path:
    path = tmp_path / "pyproject.toml"
    path.write_text('[project]\nname = "Example"\nversion = "1.2.3"\n', encoding="utf-8")
    return path


def test_project_identity_comes_only_from_metadata(monkeypatch, pytestconfig):
    monkeypatch.setenv("ASTROPHOTO_EXTENSION_ID", "untrusted")
    monkeypatch.setenv("ASTROPHOTO_VERSION", "untrusted")
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    with (pytestconfig.rootpath / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)["project"]
    monkeypatch.setenv("ASTROPHOTO_DATABASE", "not-json")
    monkeypatch.setenv("ASTROPHOTO_LOGGING", "not-json")
    settings = load_config()
    assert (settings.extension_id, settings.version) == (project["name"], project["version"])


@pytest.mark.parametrize("value", [None, ""])
def test_defaults_do_not_create_storage(metadata, tmp_path, monkeypatch, value):
    for key in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(tmp_path))
    for key in ("ASTROPHOTO_DATA_HOME", "ASTROPHOTO_MCP_PORT"):
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)
    settings = load_config(metadata_path=metadata)
    assert settings.data_home == tmp_path / ".astrophoto"
    assert not settings.data_home.exists()
    assert load_mcp_config().url == "http://127.0.0.1:8765/mcp"


def test_process_overrides_and_isolated_settings(metadata, tmp_path, monkeypatch):
    root = tmp_path / "Test Data"
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(root))
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "9200")
    original = load_config(metadata_path=metadata)
    assert original.data_home == root
    assert load_mcp_config().url == "http://127.0.0.1:9200/mcp"
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", "~/other")
    second = load_config(metadata_path=metadata)
    assert second.data_home == Path.home() / "other"
    assert original.data_home == root
    assert not root.exists()


@pytest.mark.parametrize("content", [b"[project", b"\xff", b"[other]", b'project = "wrong"', b"[project]\nname = 5\nversion = '  '"])
def test_invalid_project_metadata(metadata, content):
    metadata.write_bytes(content)
    with pytest.raises(ConfigurationError) as caught:
        load_config(metadata_path=metadata)
    assert caught.value.diagnostic.stage == "load_identity"
    assert caught.value.__cause__ is not None


def test_field_errors_exclude_raw_values(metadata):
    metadata.write_text('[project]\nname = ["private"]\n', encoding="utf-8")
    with pytest.raises(ConfigurationError) as caught:
        load_config(metadata_path=metadata)
    assert caught.value.details == {"fields": {"name": "string_type", "version": "missing"}}


def test_missing_metadata_reports_read_failure(tmp_path):
    with pytest.raises(ConfigurationError) as caught:
        load_config(metadata_path=tmp_path / "missing.toml")
    assert caught.value.diagnostic == FailureEvidence("load_identity", "metadata_read_failed")
    assert isinstance(caught.value.__cause__, FileNotFoundError)


@pytest.mark.parametrize("path", ["relative/data", "  ", ".."])
def test_reject_invalid_data_home(metadata, monkeypatch, path):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", path)
    with pytest.raises(ConfigurationError) as caught:
        load_config(metadata_path=metadata)
    assert "data_home" in caught.value.details["fields"]


@pytest.mark.parametrize("port", [1, 65535])
def test_port_boundaries(monkeypatch, port):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(port))
    monkeypatch.setenv("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", "8")
    settings = load_mcp_config()
    assert settings.port == port
    assert settings.graceful_shutdown_seconds == 8
    assert settings.origin == f"http://127.0.0.1:{port}"
    assert settings.url == settings.origin + "/mcp"


@pytest.mark.parametrize("port", ["0", "-1", "65536", "secret", "3.14", " ", "1_000", "1.0", "１２"])
def test_reject_invalid_ports_without_echoing_input(monkeypatch, port):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", port)
    with pytest.raises(ConfigurationError) as caught:
        load_mcp_config()
    assert caught.value.diagnostic == FailureEvidence("load_mcp_config", "invalid_settings")
    assert caught.value.details["fields"]["port"] in {"greater_than_equal", "less_than_equal", "value_error"}


@pytest.mark.parametrize("key", ["ASTROPHOTO_MCP_PORT", "ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS"])
def test_invalid_listener_does_not_block_application_settings(metadata, monkeypatch, key):
    monkeypatch.setenv(key, "invalid")
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    assert load_config(metadata_path=metadata).extension_id == "Example"
    with pytest.raises(ConfigurationError):
        load_mcp_config()
