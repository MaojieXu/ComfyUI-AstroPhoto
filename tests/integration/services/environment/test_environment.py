"""Verify environment preferences, lifecycle transitions and diagnostics."""

import asyncio
import socket
import tomllib
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
from astropy.io import fits
from filelock import FileLock

from astrophoto.app import Application
from astrophoto.core.config import load_runtime_settings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, StartupConfigurationError
from astrophoto.mcp.lifecycle import Listener
from astrophoto.schemas.environment import EnvironmentPatch
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto.services.environment import diagnostics
from astrophoto.services.environment.service import Environment
from astrophoto.services.media import decoding
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.imports.retry import retry_import
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.media import publication

pytestmark = pytest.mark.usefixtures("isolated_settings_home")


def test_node_preview_keeps_explicit_opt_out_until_reset(tmp_path):
    env = Environment(8188, tmp_path / ".astrophoto")
    assert env.manager.get_runtime_settings().data_home == tmp_path / ".astrophoto"
    env.save(EnvironmentPatch(expected_revision=0, changes={"max_edge": 1024}))
    env = Environment(8188, tmp_path / ".astrophoto")
    assert env.snapshot().effective.node_auto_preview is True
    env.save(EnvironmentPatch(expected_revision=1, changes={"node_auto_preview": False}))
    env.save(EnvironmentPatch(expected_revision=2, changes={"max_edge": 2048}))
    env = Environment(8188, tmp_path / ".astrophoto")
    assert env.snapshot().effective.node_auto_preview is False
    assert env.snapshot().sources["node_auto_preview"] == "user"
    env.save(EnvironmentPatch(expected_revision=3, changes={"node_auto_preview": None}))
    restored = Environment(8188, tmp_path / ".astrophoto").snapshot()
    assert restored.effective.node_auto_preview is True
    assert restored.sources["node_auto_preview"] == "default"


def test_environment_restart_and_restore(tmp_path):
    other = tmp_path / "other"

    async def run():
        """Switch libraries twice while retaining the original settings root."""
        ids = []
        for i in range(3):
            env = Environment(8188)
            assert env.manager.startup_preference_values.mcp_port == [8765, 9000, 8765][i]
            assert env.manager.get_runtime_settings().data_home == [tmp_path / ".astrophoto", other, tmp_path / ".astrophoto"][i]
            app = Application(env.manager.get_runtime_settings(), trusted_local=True, environment=env)
            await app.start()
            try:
                assert app.storage.library_lifecycle_status == "ready"
                ids.append(app.storage.library_instance_identifier)
                if i < 2:
                    values = {"data_home": str(other), "mcp_port": 9000} if not i else {"data_home": None, "mcp_port": None}
                    result = env.save(EnvironmentPatch(expected_revision=i, changes=values))
                    assert set(result.restart_required) == set(values)
                    assert result.effective.data_home == str(app.settings.data_home)
                    if not i:
                        assert not other.exists()
            finally:
                await app.close()
        assert ids[0] == ids[2] != ids[1]

    asyncio.run(run())


def test_environment_busy_library_can_be_replaced(tmp_path):
    root = tmp_path / "busy"
    env = Environment(8188)
    env.save(EnvironmentPatch(expected_revision=0, changes={"data_home": str(root), "conversion_workers": 2}))

    async def run():
        """Reset a busy library selection without opening the database."""
        active = Environment(8188)
        app = Application(active.manager.get_runtime_settings(), trusted_local=True, environment=active)
        await app.start()
        try:
            assert app.storage.library_lifecycle_status == "unavailable"
            assert not active.details(None).storage["can_open"]
            active.save(EnvironmentPatch(expected_revision=1, changes={"data_home": None}))
        finally:
            await app.close()

    with FileLock(str(root) + ".lock"):
        asyncio.run(run())
    assert Environment(8188).manager.get_runtime_settings().data_home == tmp_path / ".astrophoto"


def test_media_budget_uses_saved_limits_without_persisting_process_overrides(tmp_path, monkeypatch):
    root = tmp_path / "library"
    root.mkdir()
    (root / "system.toml").write_text("[media]\nmax_workers = 2\nconversion_buffer_factor = 3\n", encoding="utf8")
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(root))
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "9123")
    env = Environment(8188)
    env.manager.ensure_runtime_document_files()
    memory = 4 * 1024**3
    changes = {"conversion_workers": 6, "conversion_memory_bytes": memory, "max_decoded_bytes": 1024**3}

    result = env.save(EnvironmentPatch(expected_revision=0, changes=changes))

    assert env.snapshot() == result
    assert result.revision == 1 and result.restart_required == []
    assert result.effective.mcp_port == 9123 and env.manager.current_saved_environment.saved_preference_values.mcp_port == 8765
    assert result.effective.conversion_workers == 6 and env.manager.startup_preference_values.conversion_workers == 4
    assert dict(env.manager.external_process_overrides) == {"data_home": str(root), "mcp_port": 9123}
    assert result.sources["mcp_port"] == result.sources["data_home"] == "external"
    assert all(result.sources[key] == "user" for key in changes)
    assert result.pixel_limit == env.manager.get_runtime_settings().effective_media_settings.import_pixel_budget_bytes == memory // 2 // 3
    document = tomllib.loads(env.manager.preference_document_path.read_text(encoding="utf8"))
    assert document["revision"] == 1 and document["mcp"]["port"] == 8765
    assert document["application"]["data_home"] == str(root) and document["media"] == changes
    restored = Environment(8188)
    assert (
        restored.manager.startup_preference_values.mcp_port == 9123 and restored.manager.startup_preference_values.conversion_workers == 6
    )
    assert restored.snapshot().pixel_limit == result.pixel_limit


def test_environment_reserved_and_busy_port(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "data"))

    async def run(port):
        """Check port conflicts and deferred reset in one listener lifetime."""
        env = Environment(8188)
        env.save(EnvironmentPatch(expected_revision=0, changes={"mcp_port": port}))
        restored = Environment(8188)
        listener = Listener(trusted_local=True, port=restored.manager.startup_preference_values.mcp_port)
        try:
            await listener.retry()
            assert listener.summary().reason_code == "port_in_use"
            restored.save(EnvironmentPatch(expected_revision=1, changes={"mcp_port": None}))
            assert restored.snapshot().effective.mcp_port == port
        finally:
            await listener.close()

    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        asyncio.run(run(busy.getsockname()[1]))
    assert Environment(8188).manager.startup_preference_values.mcp_port == 8765


def test_environment_details_reports_disk_capacity_and_database_transaction(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    monkeypatch.setattr(
        diagnostics.shutil,
        "disk_usage",
        lambda path: SimpleNamespace(total=4096, free=1024),
    )
    env = Environment(8188)
    app = Application(env.manager.get_runtime_settings(), trusted_local=True, environment=env)

    async def run():
        """Read the environment at the service boundary and capture transaction access."""
        await app.start()
        try:
            with app.storage.acquire_library_service_binding() as binding:
                details = env.details(binding.active_library_services.media)
        finally:
            await app.close()
        return details

    details = asyncio.run(run())

    assert details.storage["total"] == 4096
    assert details.storage["free"] == 1024
    assert details.storage["registered"] == 0
    assert details.diagnostics.postgres_connected is True
    assert details.diagnostics.database_bytes > 0


@pytest.mark.parametrize("case", ["existing", "nested", "parent", "relative"])
def test_invalid_root_preserves_existing_directories(tmp_path, case):
    env = Environment(8188)
    before = env.manager.current_saved_environment
    other = tmp_path / "unrelated"
    other.mkdir()
    doc = other / "source.txt"
    doc.write_bytes(b"keep")
    values = {
        "existing": str(other),
        "nested": str(env.manager.get_runtime_settings().data_home / "nested"),
        "parent": str(env.manager.preference_document_path.parent.parent),
        "relative": "relative",
    }

    with pytest.raises(AstroPhotoError) as caught:
        env.save(EnvironmentPatch(expected_revision=0, changes={"data_home": values[case]}))

    assert caught.value.code is ApplicationErrorCode.INVALID_REQUEST
    assert env.manager.current_saved_environment == before
    assert doc.read_bytes() == b"keep"
    assert not env.manager.preference_document_path.exists()


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"unknown": None}, id="unknown-field"),
        pytest.param({"data_home": None}, id="external-library"),
        pytest.param({"mcp_port": 8188}, id="http-port-conflict"),
        pytest.param({"max_edge": 128}, id="unsupported-choice"),
        pytest.param({"preview_compute_factor": 1}, id="obsolete-field-one"),
        pytest.param({"preview_compute_factor": 2}, id="obsolete-field-two"),
        pytest.param({"conversion_workers": True}, id="bool-as-worker-count"),
    ],
)
def test_invalid_environment_change_preserves_initial_state(tmp_path, monkeypatch, changes):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = Environment(8188)
    before = env.manager.current_saved_environment

    with pytest.raises(AstroPhotoError) as caught:
        env.save(EnvironmentPatch(expected_revision=0, changes=changes))

    assert caught.value.code is ApplicationErrorCode.INVALID_REQUEST
    assert caught.value.details is None
    assert env.manager.current_saved_environment == before
    assert not env.manager.preference_document_path.exists()


def test_failed_environment_write_preserves_snapshot_and_allows_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = Environment(8188)
    before = env.manager.current_saved_environment

    with patch("astrophoto.core.filesystem.operations.write_atomic_bytes", side_effect=OSError):
        with pytest.raises(StartupConfigurationError) as caught:
            env.save(EnvironmentPatch(expected_revision=0, changes={"max_edge": 256}))

    assert caught.value.code is ApplicationErrorCode.CONFIGURATION_ERROR
    assert caught.value.diagnostic.stage == "environment"
    assert caught.value.diagnostic.reason_code == "write_failed"
    assert env.manager.current_saved_environment == before
    assert not env.manager.preference_document_path.exists()

    saved = env.save(EnvironmentPatch(expected_revision=0, changes={"max_edge": 256}))

    assert saved.revision == 1
    assert saved.values.max_edge == 256
    assert Environment(8188).snapshot().values.max_edge == 256


def test_corrupt_preferences_fail_startup_without_rewrite(tmp_path, monkeypatch):
    root = tmp_path / "library"
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(root))
    root.mkdir()
    path = root / "preferences.toml"
    path.write_bytes(b"broken")

    with pytest.raises(StartupConfigurationError) as caught:
        Environment(8188)

    assert caught.value.code is ApplicationErrorCode.CONFIGURATION_ERROR
    assert caught.value.diagnostic.reason_code == "invalid_preferences"
    assert path.read_bytes() == b"broken"


def test_software_path_revisions_record_only_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = Environment(8188)
    env.save(EnvironmentPatch(expected_revision=0, changes={"max_edge": 1024}))
    env.manager.set_software_enabled_state("sdk", False, True, 1)

    first = env.manager.set_software_executable_path("first", "/opt/first", 2)
    siril = env.manager.set_software_executable_path("siril", "/opt/siril", 3)

    assert (first.revision, first.saved_preference_values.max_edge, first.software["sdk"].enabled) == (
        3,
        1024,
        False,
    )
    assert first.software["first"].path == "/opt/first"
    assert "siril" not in first.software
    assert siril.revision == 4
    assert siril.software["first"].path == "/opt/first"
    assert siril.software["siril"].path == "/opt/siril"
    with pytest.raises(AstroPhotoError) as caught:
        env.manager.set_software_executable_path("siril", "/opt/stale", 3)
    assert caught.value.code is ApplicationErrorCode.REVISION_CONFLICT
    assert env.manager.current_saved_environment == siril
    assert env.manager.set_software_executable_path("siril", "/opt/siril", 4).revision == 4
    assert env.manager.set_software_executable_path("missing", None, 4).revision == 4


def test_unrelated_environment_change_preserves_software_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = Environment(8188)
    env.save(EnvironmentPatch(expected_revision=0, changes={"max_edge": 1024}))
    env.manager.set_software_enabled_state("sdk", False, True, 1)
    env.manager.set_software_executable_path("first", "/opt/first", 2)
    env.manager.set_software_executable_path("siril", "/opt/siril", 3)

    saved = env.save(EnvironmentPatch(expected_revision=4, changes={"hover_enabled": False}))
    restored = Environment(8188).manager.current_saved_environment

    assert saved.revision == 5
    assert restored.revision == 5
    assert restored.saved_preference_values.max_edge == 1024
    assert restored.saved_preference_values.hover_enabled is False
    assert restored.software["sdk"].enabled is False
    assert restored.software["first"].path == "/opt/first"
    assert restored.software["siril"].path == "/opt/siril"


def test_clearing_software_path_preserves_other_values(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = Environment(8188)
    env.save(EnvironmentPatch(expected_revision=0, changes={"max_edge": 1024}))
    env.manager.set_software_enabled_state("sdk", False, True, 1)
    env.manager.set_software_executable_path("first", "/opt/first", 2)
    env.manager.set_software_executable_path("siril", "/opt/siril", 3)
    before = env.manager.current_saved_environment

    saved = env.manager.set_software_executable_path("first", None, 4)

    assert saved.revision == 5
    assert saved.saved_preference_values == before.saved_preference_values
    assert saved.software["sdk"] == before.software["sdk"]
    assert saved.software["first"].path == ""
    assert saved.software["siril"].path == "/opt/siril"
    assert Environment(8188).manager.current_saved_environment == saved


def test_failed_software_path_write_preserves_saved_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = Environment(8188)
    env.save(EnvironmentPatch(expected_revision=0, changes={"max_edge": 1024}))
    saved = env.manager.set_software_executable_path("siril", "/opt/siril", 1)

    with patch("astrophoto.core.filesystem.operations.write_atomic_bytes", side_effect=OSError):
        with pytest.raises(StartupConfigurationError) as caught:
            env.manager.set_software_executable_path("other", "/opt/other", 2)

    assert caught.value.code is ApplicationErrorCode.CONFIGURATION_ERROR
    assert env.manager.current_saved_environment == saved
    assert Environment(8188).manager.current_saved_environment == saved


@pytest.mark.parametrize("action", ["copy", "to_fits"])
def test_queued_conversion_keeps_original_limits(make_media, tmp_path, action):
    media, runner = make_media()
    file = tmp_path / "test.fit"
    header = fits.Header({"OBJECT": "M42"}) if action == "to_fits" else None
    fits.writeto(file, np.ones((64, 64), dtype=np.int16), header=header)
    data = MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(file)]))
    old = preview(media, data)
    plan = preview(media, data)
    assert plan.items[0].action == action
    accepted = commit(media, plan.preview_id, "env-test")
    previous = media.settings
    media.settings = previous.model_copy(update={"max_decoded_bytes": 256 * 1024**2})
    assert commit(media, plan.preview_id, "env-test").operation_id == accepted.operation_id
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        commit(media, old.preview_id, "env-test-stale")
    with patch.object(decoding, "convert_to_fits", wraps=decoding.convert_to_fits) as convert:
        runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
        if action == "copy":
            convert.assert_not_called()
        else:
            assert convert.call_args.kwargs["max_decoded_bytes"] == previous.max_decoded_bytes
    assert import_receipt(media, accepted.operation_id).status == "completed"


def test_clean_fits_retry_rechecks_settings(make_media, tmp_path):
    media, runner = make_media()
    file = tmp_path / "clean.fit"
    fits.writeto(file, np.ones((64, 64), dtype=np.int16))
    data = MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(file)]))
    plan = preview(media, data)
    assert plan.items[0].action == "copy"
    op = commit(media, plan.preview_id, "failed-copy").operation_id
    with patch.object(publication, "publish_asset_stage", side_effect=OSError("publication failed")):
        runner.jobs[op](OperationControl(Event(), Event()))
    media.settings = media.settings.model_copy(update={"max_decoded_bytes": 256 * 1024**2})
    retry = RetryImportInput(unit_indices=[0], idempotency_key="retry")
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT") as error:
        retry_import(media, op, retry, caller_scope="workbench")
    assert error.value.details == {"reason": "import_settings_changed"}


@pytest.mark.parametrize("field", ["preview_compute_factor", "unknown"])
def test_preference_tables_reject_unknown_fields(tmp_path, field):
    """Reject obsolete and misspelled fields without rewriting user input."""
    path = tmp_path / "preferences.toml"
    content = f"[preview]\n{field} = 1\n"
    path.write_text(content, encoding="utf8")
    with pytest.raises(StartupConfigurationError):
        load_runtime_settings(tmp_path)
    assert path.read_text(encoding="utf8") == content
