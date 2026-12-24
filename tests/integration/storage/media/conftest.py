import pytest

from astrophoto.storage.library.layout import StorageLayout
from astrophoto.storage.media import ManagedMediaFiles


@pytest.fixture
def media_files(tmp_path):
    root = tmp_path / ".astrophoto"
    root.mkdir()
    return ManagedMediaFiles(StorageLayout(root))
