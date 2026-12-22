import asyncio
import json
import socket
from threading import Event
from unittest.mock import patch

import numpy as np
import pytest
from astropy.io import fits
from filelock import FileLock

from astrophoto.app import Application
from astrophoto.core.config import load_config
from astrophoto.core.errors import AstroPhotoError, ConfigurationError
from astrophoto.mcp.lifecycle import Listener
from astrophoto.schemas.environment import EnvironmentPatch
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto.services.environment import Environment
from astrophoto.services.media import decoding
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.imports.retry import retry_import
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.media import publication


def test_node_preview_keeps_explicit_opt_out_until_reset(tmp_path):
    path = tmp_path / "environment.json"
    settings = load_config()
    env = Environment(path, settings, 8188)
    env.save(EnvironmentPatch(expected_revision=0, changes={"max_edge": 1024}), None)
    env = Environment(path, settings, 8188)
    assert env.snapshot().effective.node_auto_preview is True
    env.save(EnvironmentPatch(expected_revision=1, changes={"node_auto_preview": False}), None)
    env.save(EnvironmentPatch(expected_revision=2, changes={"max_edge": 2048}), None)
    env = Environment(path, settings, 8188)
    assert env.snapshot().effective.node_auto_preview is False
    assert env.snapshot().sources["node_auto_preview"] == "user"
    env.save(EnvironmentPatch(expected_revision=3, changes={"node_auto_preview": None}), None)
    restored = Environment(path, settings, 8188).snapshot()
    assert restored.effective.node_auto_preview is True
    assert restored.sources["node_auto_preview"] == "default"


def test_environment_restart_and_restore(tmp_path, monkeypatch):
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    path = tmp_path / "host" / "environment.json"
    other = tmp_path / "other"

    async def run():
        ids = []
        for i in range(3):
            env = Environment(path, load_config(), 8188)
            assert env.startup.mcp_port == [8765, 9000, 8765][i]
            assert env.settings.data_home == [tmp_path / ".astrophoto", other, tmp_path / ".astrophoto"][i]
            app = Application(env.settings, trusted_local=True, environment=env)
            await app.start()
            try:
                assert app.storage.status == "ready"
                ids.append(app.storage.instance_id)
                if i < 2:
                    values = {"data_home": str(other), "mcp_port": 9000} if not i else {"data_home": None, "mcp_port": None}
                    result = env.save(EnvironmentPatch(expected_revision=i, changes=values), None)
                    assert set(result.restart_required) == set(values)
                    assert result.effective.data_home == str(app.settings.data_home)
                    if not i:
                        assert not other.exists()
            finally:
                await app.close()
        assert ids[0] == ids[2] != ids[1]

    asyncio.run(run())


def test_environment_busy_library_can_be_replaced(tmp_path, monkeypatch):
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    path = tmp_path / "env.json"
    root = tmp_path / "busy"
    env = Environment(path, load_config(), 8188)
    env.save(EnvironmentPatch(expected_revision=0, changes={"data_home": str(root), "conversion_workers": 2}), None)

    async def run():
        active = Environment(path, load_config(), 8188)
        app = Application(active.settings, trusted_local=True, environment=active)
        await app.start()
        try:
            assert app.storage.status == "unavailable"
            assert not active.details(None).storage["can_open"]
            active.save(EnvironmentPatch(expected_revision=1, changes={"data_home": None}), None)
        finally:
            await app.close()

    with FileLock(str(root) + ".lock"):
        asyncio.run(run())
    assert Environment(path, load_config(), 8188).settings.data_home == tmp_path / ".astrophoto"


def test_environment_reserved_and_busy_port(tmp_path, monkeypatch):
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "data"))
    path = tmp_path / "env.json"

    async def run(port):
        env = Environment(path, load_config(), 8188)
        env.save(EnvironmentPatch(expected_revision=0, changes={"mcp_port": port}), None)
        restored = Environment(path, load_config(), 8188)
        listener = Listener(trusted_local=True, port=restored.startup.mcp_port)
        try:
            await listener.retry()
            assert listener.summary().reason_code == "port_in_use"
            restored.save(EnvironmentPatch(expected_revision=1, changes={"mcp_port": None}), None)
            assert restored.snapshot().effective.mcp_port == port
        finally:
            await listener.close()

    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        asyncio.run(run(busy.getsockname()[1]))
    assert Environment(path, load_config(), 8188).startup.mcp_port == 8765


def test_invalid_root_does_not_mutate_existing_directories(tmp_path, monkeypatch):
    monkeypatch.delenv("ASTROPHOTO_DATA_HOME", raising=False)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    env = Environment(tmp_path / "config" / "prefs.json", load_config(), 8188)
    other = tmp_path / "unrelated"
    other.mkdir()
    doc = other / "source.txt"
    doc.write_bytes(b"keep")
    for value in [str(other), str(env.settings.data_home / "nested"), str(env.path.parent), "relative"]:
        with pytest.raises(AstroPhotoError):
            env.save(EnvironmentPatch(expected_revision=0, changes={"data_home": value}), None)
    assert doc.read_bytes() == b"keep" and not env.path.exists()


def test_environment_validation_and_failed_write(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    env = Environment(tmp_path / "prefs.json", load_config(), 8188)
    for changes in [
        {"unknown": None},
        {"data_home": None},
        {"mcp_port": 8188},
        {"max_edge": 128},
        {"preview_compute_factor": 1},
        {"preview_compute_factor": 2},
        {"conversion_workers": True},
    ]:
        with pytest.raises(AstroPhotoError):
            env.save(EnvironmentPatch(expected_revision=0, changes=changes), None)
    with patch("astrophoto.services.environment.write_json_atomic", side_effect=OSError), pytest.raises(ConfigurationError):
        env.save(EnvironmentPatch(expected_revision=0, changes={"max_edge": 256}), None)
    assert env.snapshot().revision == 0 and not env.path.exists()
    env.path.write_bytes(b"broken")
    with pytest.raises(ConfigurationError):
        Environment(env.path, load_config(), 8188)
    assert env.path.read_bytes() == b"broken"


def test_program_path_uses_revision_and_survives_other_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    monkeypatch.delenv("ASTROPHOTO_MCP_PORT", raising=False)
    path = tmp_path / "environment.json"
    env = Environment(path, load_config(), 8188)
    env.save(EnvironmentPatch(expected_revision=0, changes={"max_edge": 1024}), None)
    env.set_software("sdk", False, True, 1)

    saved = env.set_program("first", "/opt/first", 2)
    assert saved.revision == 3
    assert saved.values.max_edge == 1024
    assert saved.software == {"sdk": False}
    assert saved.software_paths == {"first": "/opt/first"}

    saved = env.set_program("siril", "/opt/siril", 3)
    assert saved.revision == 4
    assert saved.software_paths == {"first": "/opt/first", "siril": "/opt/siril"}
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        env.set_program("siril", "/opt/stale", 3)
    assert env.saved.revision == 4 and env.saved.software_paths["siril"] == "/opt/siril"

    assert env.set_program("siril", "/opt/siril", 4).revision == 4
    assert env.set_program("missing", None, 4).revision == 4

    env.save(EnvironmentPatch(expected_revision=4, changes={"hover_enabled": False}), None)
    restored = Environment(path, load_config(), 8188).saved
    assert restored.revision == 5
    assert restored.values.max_edge == 1024 and restored.values.hover_enabled is False
    assert restored.software == {"sdk": False}
    assert restored.software_paths == {"first": "/opt/first", "siril": "/opt/siril"}

    saved = env.set_program("first", None, 5)
    assert saved.revision == 6
    assert saved.software_paths == {"siril": "/opt/siril"}
    assert saved.values == restored.values and saved.software == restored.software
    restored = Environment(path, load_config(), 8188).saved
    assert restored.software_paths == {"siril": "/opt/siril"}

    with patch("astrophoto.services.environment.write_json_atomic", side_effect=OSError), pytest.raises(ConfigurationError):
        env.set_program("other", "/opt/other", 6)
    assert env.saved.revision == 6 and env.saved.software_paths == {"siril": "/opt/siril"}
    assert Environment(path, load_config(), 8188).saved.software_paths == {"siril": "/opt/siril"}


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


@pytest.mark.parametrize("old_value", [1, 2, None])
def test_environment_cutover_preserves_sparse_settings_and_strict_validation(tmp_path, old_value):
    path = tmp_path / "environment.json"
    config = load_config()
    env = Environment(path, config, 8188)
    env.save(EnvironmentPatch(expected_revision=0, changes={"node_auto_preview": False, "max_edge": 1024}), None)
    saved = json.loads(path.read_text(encoding="utf8"))
    if old_value is not None:
        saved["values"]["preview_compute_factor"] = old_value
        path.write_text(json.dumps(saved), encoding="utf8")
        with pytest.raises(ConfigurationError):
            Environment(path, config, 8188)
        # Model the one-time removal by the old host before starting the new one.
        del saved["values"]["preview_compute_factor"]
        path.write_text(json.dumps(saved), encoding="utf8")
    view = Environment(path, config, 8188).snapshot()
    assert view.values.max_edge == 1024 and view.values.node_auto_preview is False
    assert "preview_compute_factor" not in view.sources
    saved["values"]["unknown"] = True
    path.write_text(json.dumps(saved), encoding="utf8")
    with pytest.raises(ConfigurationError):
        Environment(path, config, 8188)
