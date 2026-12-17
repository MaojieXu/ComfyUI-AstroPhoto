from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest

from astrophoto_new.core.config import AppSettings
from astrophoto_new.core.logging import SessionLog, configure_logging


@pytest.fixture
def settings(tmp_path: Path) -> AppSettings:
    return AppSettings(extension_id="test", version="test", data_home=tmp_path / "data")


@pytest.fixture
def session(settings: AppSettings) -> Iterator[SessionLog]:
    log = configure_logging(settings, str(uuid4()))
    try:
        yield log
    finally:
        log.close()
