"""Reuse the original test fixtures for explicitly requested stress runs."""

from astrophoto_software.test.tests.conftest import execute, graph, sky, stars, write  # noqa: F401
from tests.integration.test_direct_import import host  # noqa: F401
from tests.integration.test_storage_init import root  # noqa: F401
