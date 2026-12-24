"""Provide an isolated library for media operations."""

import pytest

from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.media import ManagedMediaPaths


@pytest.fixture
def managed_media_paths(tmp_path):
    """Create an empty managed library for a single filesystem test.

    Args:
        tmp_path: Private directory for this test.
    """
    library_storage_root = tmp_path / ".astrophoto"
    library_storage_root.mkdir()
    return ManagedMediaPaths(LibraryStorageLayout(library_storage_root))
