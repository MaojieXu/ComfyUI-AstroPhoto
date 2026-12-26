"""Assert invalid configuration files are never rewritten during startup."""

import pytest

from astrophoto.core.config import load_runtime_settings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import StartupConfigurationError

pytestmark = pytest.mark.usefixtures("isolated_settings_home")


@pytest.mark.parametrize(
    ("settings_file_name", "settings_document_text"),
    [
        pytest.param("system.toml", "[preview]\ndisplay_cache_bytes = -1", id="node-preview-bytes"),
        pytest.param("system.toml", "[preview]\nresize_workers = 0", id="node-preview-workers"),
        pytest.param("system.toml", "[preview]\nstretch_curve_cache_entries = -1", id="node-preview-curves"),
        pytest.param("preferences.toml", "[preview]\nresize_workers = 2", id="node-preview-owner"),
        pytest.param("system.toml", "[zarr]\ncompression_codec = 'unknown'", id="zarr-codec"),
        pytest.param("system.toml", "[zarr]\ncompression_level = 10", id="zarr-level"),
        pytest.param("system.toml", "[zarr]\ncompression_shuffle = 'auto'", id="zarr-shuffle"),
        pytest.param("preferences.toml", "[zarr]\ncompression_level = 5", id="zarr-ownership"),
        ("system.toml", "[protocol]\napi_version = 2"),
        ("system.toml", "[protocol]\nnode_sdk_version = 2"),
        ("system.toml", "[image]\ndtype = 'float16'"),
        ("system.toml", "[image]\nlayout = 'BCHW'"),
        ("system.toml", "[postgres]\nauth = 'trust'"),
        ("system.toml", "[postgres]\nmajor = 17"),
        ("system.toml", "[postgres]\nport_attempts = 0"),
        ("system.toml", "[postgres]\nhost = '0.0.0.0'"),
        ("system.toml", "[postgres]\nmax_connections = 3"),
        ("system.toml", "[media]\nconversion_workers = 1"),
        ("preferences.toml", "[postgres]\npool_size = 5"),
        ("preferences.toml", "[preview]\nhover_delay_ms = 22"),
        ("preferences.toml", "[mcp]\nport = '8765'"),
        ("preferences.toml", "[mcp]\nport = 65536"),
        ("preferences.toml", "[application]\ndata_home = 'relative'"),
        ("preferences.toml", "[media]\nconversion_workers = 9"),
        ("preferences.toml", "[broken"),
    ],
)
def test_invalid_settings_never_replaced(tmp_path, settings_file_name, settings_document_text):
    """Reject wrong ownership, invalid values and malformed TOML before startup."""
    settings_file_path = tmp_path / settings_file_name
    settings_file_path.write_text(settings_document_text, encoding="utf8")
    with pytest.raises(StartupConfigurationError) as configuration_load_error:
        load_runtime_settings(tmp_path)
    assert configuration_load_error.value.application_error_code is ApplicationErrorCode.CONFIGURATION_ERROR
    assert configuration_load_error.value.failure_diagnostic_evidence.failure_reason_code == f"invalid_{settings_file_name[:-5]}"
    assert settings_file_path.read_text(encoding="utf8") == settings_document_text
    assert list(tmp_path.iterdir()) == [settings_file_path]
