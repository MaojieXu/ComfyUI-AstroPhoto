"""Exercise database and storage diagnostics for the environment page."""

from types import SimpleNamespace

from astrophoto.services.environment import diagnostics
from astrophoto.storage.library.layout import LibraryStorageLayout


def test_disk_capacity_reports_media_volume(tmp_path, monkeypatch):
    layout = LibraryStorageLayout(tmp_path / ".astrophoto")
    probed = []

    def usage(path):
        """Record which volume the diagnostic actually queries."""
        probed.append(path)
        return SimpleNamespace(total=4096, free=1024)

    monkeypatch.setattr(diagnostics.shutil, "disk_usage", usage)

    assert diagnostics.disk_capacity(layout) == {"total": 4096, "free": 1024}
    assert probed == [layout.library_root_path]


def test_disk_capacity_ignores_unavailable_volume(tmp_path, monkeypatch):
    layout = LibraryStorageLayout(tmp_path / ".astrophoto")

    def fail(path):
        """Model a volume disappearing during inspection."""
        raise OSError("volume unavailable")

    monkeypatch.setattr(diagnostics.shutil, "disk_usage", fail)

    assert diagnostics.disk_capacity(layout) == {}
    assert diagnostics.disk_capacity(None) == {}
