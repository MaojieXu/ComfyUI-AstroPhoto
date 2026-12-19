import pytest

from astrophoto_new.storage.layout import StorageLayout
from astrophoto_new.storage.media import ManagedMediaFiles


@pytest.fixture
def media_files(tmp_path):
    root = tmp_path / ".astrophoto"
    root.mkdir()
    return ManagedMediaFiles(StorageLayout(root))
