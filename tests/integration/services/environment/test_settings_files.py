"""Verify settings ownership at the file, host, and database boundaries."""

import asyncio
import tomllib

import pytest
from sqlalchemy import text

from astrophoto.app import Application
from astrophoto.core.config import load_runtime_settings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, StartupConfigurationError
from astrophoto.schemas.environment import EnvironmentPatch
from astrophoto.services.environment.service import Environment
from astrophoto.storage.matrices import build_zarr_array_options

pytestmark = pytest.mark.usefixtures("isolated_settings_home")


def test_preconfigured_first_boot_applies_limits_and_preserves_files(tmp_path, monkeypatch):
    """Use a real cluster and check both ends of the settings pipeline."""
    root = tmp_path / ".astrophoto"
    root.mkdir()
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(root))
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    system = root / "system.toml"
    content = """# user settings
[postgres]
pool_size = 2
max_connections = 28
lock_timeout_seconds = 1.25
[zarr]
tile = 64
zstd_level = 2
concurrency = 1
[media]
max_workers = 2
[logging]
retained_sessions = 6
[cache]
minimum_free_bytes = 1234
"""
    system.write_text(content, encoding="utf8")
    preferences = root / "preferences.toml"
    preferences.write_text("[preview]\nhover_enabled = false\n[media]\nconversion_workers = 3\n", encoding="utf8")

    async def exercise():
        """Reopen once after publishing the initial schema beside the TOML files."""
        env = Environment(8188)
        app = Application(env.manager.get_runtime_settings(), trusted_local=True, environment=env)
        await app.start()
        try:
            assert app.storage.library_lifecycle_status == "ready"
            assert app.settings.runtime_system_settings.cache.minimum_free_bytes == 1234
            assert app.settings.runtime_system_settings.logging.retained_sessions == 6
            assert build_zarr_array_options(app.settings.runtime_system_settings.zarr, (1, 90, 150, 3))["chunks"] == (1, 64, 64, 3)
            assert env.snapshot().effective.hover_enabled is False
            with app.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.media
                assert media.settings.max_workers == 2
                assert media.settings.conversion_workers == 3
                with media.database.open_read_session() as session:
                    assert session.scalar(text("SHOW max_connections")) == "28"
                    assert session.scalar(text("SHOW lock_timeout")) == "1250ms"
                    assert session.get_bind().pool.size() == 2
                env.save(
                    EnvironmentPatch(expected_revision=env.manager.current_saved_environment.revision, changes={"hover_delay_ms": 300})
                )
            assert app.settings.runtime_preference_document.preview.hover_delay_ms == 300
            return app.storage.library_instance_identifier
        finally:
            await app.close()

    first = asyncio.run(exercise())
    assert first and asyncio.run(exercise()) == first
    completed = system.read_text(encoding="utf8")
    assert "# user settings" in completed
    assert tomllib.loads(completed)["postgres"]["pool_size"] == 2
    assert tomllib.loads(completed)["image"]["layout"] == "BHWC"
    assert tomllib.loads(preferences.read_text(encoding="utf8"))["revision"] == 2


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("system.toml", "[protocol]\napi_version = 2"),
        ("system.toml", "[protocol]\nnode_sdk_version = true"),
        ("system.toml", "[image]\ndtype = 'float16'"),
        ("system.toml", "[image]\nlayout = 'BCHW'"),
        ("system.toml", "[postgres]\nauth = 'trust'"),
        ("system.toml", "[postgres]\nmajor = 17"),
        ("system.toml", "[postgres]\nport_attempts = 0"),
        ("system.toml", "[zarr]\nformat = 2"),
        ("system.toml", "[postgres]\nhost = '0.0.0.0'"),
        ("system.toml", "[postgres]\nmax_connections = 3"),
        ("system.toml", "[zarr]\ntile = 0"),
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
def test_invalid_settings_never_replaced(tmp_path, filename, content):
    """Reject wrong ownership, invalid values and malformed TOML before startup."""
    path = tmp_path / filename
    path.write_text(content, encoding="utf8")
    with pytest.raises(StartupConfigurationError) as caught:
        load_runtime_settings(tmp_path)
    assert caught.value.code is ApplicationErrorCode.CONFIGURATION_ERROR
    assert caught.value.diagnostic.reason_code == f"invalid_{filename[:-5]}"
    assert path.read_text(encoding="utf8") == content
    assert list(tmp_path.iterdir()) == [path]


def test_stale_and_manual_edits_are_not_overwritten(tmp_path, monkeypatch):
    """Two separate snapshots must not clobber each other or a manual edit."""
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path))
    left = Environment(8188)
    right = Environment(8188)
    left.manager.ensure_runtime_document_files()
    left.manager.set_software_executable_path("siril", r"C:\Siril Folder\siril.exe", 0)
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        right.manager.set_software_executable_path("siril", "stale", 0)
    doc = tomllib.loads(left.manager.preference_document_path.read_text(encoding="utf8"))
    assert doc["software"]["siril"]["path"] == r"C:\Siril Folder\siril.exe"
    left.manager.preference_document_path.write_text("revision = 1\n[preview]\nhover_enabled = false", encoding="utf8")
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        left.manager.set_software_executable_path("siril", "stale", 1)
    assert load_runtime_settings().runtime_preference_document.preview.hover_enabled is False


@pytest.mark.parametrize("published", [False, True])
def test_interrupted_publication_preserves_settings(tmp_path, monkeypatch, published):
    """Retry unpublished work or reopen the committed database without touching TOML."""
    from astrophoto.database.postgres.credentials import PostgresCredentialStore
    from astrophoto.storage.library import postgres
    from astrophoto.storage.library.layout import LibraryStorageLayout

    root = tmp_path / ".astrophoto"
    root.mkdir()
    files = {"system.toml": b"[postgres]\npool_size = 2\n", "preferences.toml": b"# Custom\n"}
    for name, contents in files.items():
        (root / name).write_bytes(contents)
    layout = LibraryStorageLayout(root)
    store = PostgresCredentialStore(tmp_path / "credentials")
    publish = postgres.rename_without_replacement

    def interrupt(source, destination):
        """Simulate termination on either side of the atomic rename."""
        if published:
            publish(source, destination)
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(postgres, "rename_without_replacement", interrupt)
        with pytest.raises(InterruptedError):
            postgres.LibraryPostgresManager(layout, store).open_library_database()
    pending = store.read_interrupted_instance(root)
    assert pending and layout.identity_document_path.exists() == layout.postgres_data_directory.exists() == published
    reopened = postgres.LibraryPostgresManager(layout, store)
    try:
        identity, _ = reopened.open_library_database()
        assert (identity == pending) == published
        assert store.read_interrupted_instance(root) is None
        assert not list(tmp_path.glob(".ap-init-*"))
        for name, contents in files.items():
            assert (root / name).read_bytes() == contents
    finally:
        reopened.close_library_database()
