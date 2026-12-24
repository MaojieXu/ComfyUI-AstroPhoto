"""Exercise media paths in an isolated library."""

import pytest
from tests.support.media import create_test_asset_directory

from astrophoto.storage.media import reading


def test_asset_paths_follow_storage_contract(managed_media_paths):
    assert managed_media_paths.resolve_asset_directory("image", "M42") == managed_media_paths.library_storage_root / "storage/images/M42"
    with pytest.raises(ValueError):
        managed_media_paths.resolve_asset_directory("image", "../escape")


def test_inspect_asset_entries_distinguishes_missing_directory_from_missing_parent(managed_media_paths):
    create_test_asset_directory(managed_media_paths, "image", "Present")
    existing_asset_dir = managed_media_paths.resolve_asset_directory("image", "Present")
    (existing_asset_dir / "001.fits").write_bytes(b"frame")
    assert [asset_directory_name for asset_directory_name, _ in reading.inspect_asset_entries(managed_media_paths, "image", "Present")] == [
        "001.fits"
    ]

    (existing_asset_dir / "001.fits").unlink()
    existing_asset_dir.rmdir()
    # The parent still exists, so only the missing Asset directory is confirmed.
    assert reading.inspect_asset_entries(managed_media_paths, "image", "Present") is None

    with pytest.raises(NotADirectoryError):
        reading.inspect_asset_entries(managed_media_paths, "sequence", "MissingParent")


def test_managed_key_validation_rejects_other_storage_roots(managed_media_paths):
    with pytest.raises(ValueError):
        reading.read_managed_file_identity(managed_media_paths, "database/postgres/PG_VERSION")
    with pytest.raises(ValueError):
        reading.read_managed_file_identity(managed_media_paths, "storage/images/../escape/file.fits")
