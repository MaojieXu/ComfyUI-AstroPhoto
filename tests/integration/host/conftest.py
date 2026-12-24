"""Create independent application instances. Each test owns startup and shutdown."""

import pytest

from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings


@pytest.fixture
def make_app(tmp_path):
    def create(*, services=None):
        return Application(RuntimeAppSettings(data_home=tmp_path), trusted_local=True, services=services)

    return create
