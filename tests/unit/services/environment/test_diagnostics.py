"""Exercise database and storage diagnostics for the environment page."""

from types import SimpleNamespace

from astrophoto.services.environment import diagnostics
from astrophoto.storage.library.layout import LibraryStorageLayout


def test_disk_capacity_reports_media_volume(tmp_path, monkeypatch):
    library_storage_layout = LibraryStorageLayout(tmp_path / ".astrophoto")
    queried_volume_paths = []

    def read_volume_usage(queried_volume_path):
        """Record which storage volume is inspected.

        Args:
            queried_volume_path: Directory passed to the disk usage provider.
        """
        queried_volume_paths.append(queried_volume_path)
        return SimpleNamespace(total=4096, free=1024)

    monkeypatch.setattr(diagnostics.shutil, "disk_usage", read_volume_usage)

    assert diagnostics.read_storage_capacity(library_storage_layout) == {"total": 4096, "free": 1024}
    assert queried_volume_paths == [library_storage_layout.library_root_path]


def test_disk_capacity_ignores_unavailable_volume(tmp_path, monkeypatch):
    library_storage_layout = LibraryStorageLayout(tmp_path / ".astrophoto")

    def read_unavailable_volume(queried_volume_path):
        """Model a volume disappearing during inspection."""
        raise OSError("volume unavailable")

    monkeypatch.setattr(diagnostics.shutil, "disk_usage", read_unavailable_volume)

    assert diagnostics.read_storage_capacity(library_storage_layout) == {}
    assert diagnostics.read_storage_capacity(None) == {}
