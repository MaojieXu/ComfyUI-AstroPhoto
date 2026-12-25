"""Provide shared fixtures for runtime logging integration tests."""

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest

from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.logging import RuntimeLogHandler, configure_runtime_logging


@pytest.fixture
def runtime_app_settings(tmp_path: Path) -> RuntimeAppSettings:
    """Create isolated application settings under the test data root."""
    return RuntimeAppSettings(library_root_path=tmp_path / "data")


@pytest.fixture
def runtime_log_session(runtime_app_settings: RuntimeAppSettings) -> Iterator[RuntimeLogHandler]:
    """Configure one runtime log session and close it after the test.

    Args:
        runtime_app_settings: Isolated application settings that own the temporary log directory.
    """
    runtime_log_handler = configure_runtime_logging(runtime_app_settings, str(uuid4()))
    try:
        yield runtime_log_handler
    finally:
        runtime_log_handler.close()
