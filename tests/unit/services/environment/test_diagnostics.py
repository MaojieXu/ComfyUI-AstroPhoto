"""Exercise database and storage diagnostics for the environment page."""

from types import SimpleNamespace
from unittest.mock import Mock

from astrophoto.services.environment import diagnostics
from astrophoto.storage.library.layout import LibraryStorageLayout


def test_disk_capacity_reports_media_volume(tmp_path, monkeypatch):
    """Read disk usage from the active library volume."""
    library_storage_layout = LibraryStorageLayout(tmp_path / ".astrophoto")
    disk_usage_mock = Mock(return_value=SimpleNamespace(total=4096, free=1024))
    monkeypatch.setattr(diagnostics.shutil, "disk_usage", disk_usage_mock)

    assert diagnostics.read_storage_capacity(library_storage_layout) == {"total": 4096, "free": 1024}
    disk_usage_mock.assert_called_once_with(library_storage_layout.library_root_path)


def test_disk_capacity_ignores_unavailable_volume(tmp_path, monkeypatch):
    """Omit capacity when a volume disappears and skip probing an unbound library."""
    library_storage_layout = LibraryStorageLayout(tmp_path / ".astrophoto")
    disk_usage_mock = Mock(side_effect=OSError("volume unavailable"))
    monkeypatch.setattr(diagnostics.shutil, "disk_usage", disk_usage_mock)

    assert diagnostics.read_storage_capacity(library_storage_layout) == {}
    assert diagnostics.read_storage_capacity(None) == {}
    disk_usage_mock.assert_called_once_with(library_storage_layout.library_root_path)
