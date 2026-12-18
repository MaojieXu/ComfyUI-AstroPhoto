"""Create independent application instances. Each test owns startup and shutdown."""

import pytest

from astrophoto_new.app import Application
from astrophoto_new.core.config import AppSettings


@pytest.fixture
def make_app(tmp_path):
    def create(*, services=None):
        return Application(AppSettings(extension_id="test", version="1", data_home=tmp_path), trusted_local=True, services=services)

    return create
