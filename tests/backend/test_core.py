import importlib
import tomllib

import pytest

from astrophoto.core import paths
from astrophoto.core.config import load_config
from astrophoto.host.bootstrap import bootstrap


@pytest.fixture
def user_home(monkeypatch, tmp_path):
    """Isolate the current user profile so Path.home() stays inside tmp_path."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    return home


def test_import_and_config_do_not_create_directories(user_home, pytestconfig):
    importlib.reload(paths)
    root = user_home / ".astrophoto"
    assert paths.data_home() == root
    config = load_config()
    assert config.data_home == root
    assert config.extension_id == "ComfyUI_AstroPhoto"
    with (pytestconfig.rootpath / "pyproject.toml").open("rb") as metadata:
        assert config.version == tomllib.load(metadata)["project"]["version"]
    assert list(user_home.iterdir()) == []


def test_data_home_follows_the_redirected_user_profile(user_home):
    assert paths.data_home() == user_home / ".astrophoto"
    assert not (user_home / ".astrophoto").exists()


def test_astrophoto_home_does_not_move_the_root(monkeypatch, user_home, tmp_path):
    legacy = tmp_path / "legacy-root"
    monkeypatch.setenv("ASTROPHOTO_HOME", str(legacy))
    assert paths.data_home() == user_home / ".astrophoto"
    assert load_config().data_home == user_home / ".astrophoto"
    assert not legacy.exists()


@pytest.mark.parametrize("value", ["", " ", "relative/data"])
def test_invalid_astrophoto_home_is_ignored(monkeypatch, user_home, value):
    monkeypatch.setenv("ASTROPHOTO_HOME", value)
    assert paths.data_home() == user_home / ".astrophoto"


def test_bootstrap_does_not_create_the_root_before_open(user_home):
    runtime = bootstrap(lambda: True)
    assert runtime.config.data_home == user_home / ".astrophoto"
    assert runtime.lifecycle.phase == "not_open"
    assert list(user_home.iterdir()) == []
