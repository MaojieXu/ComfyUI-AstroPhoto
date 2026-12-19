import pytest

from astrophoto_new.storage.media import directories, reading


def test_asset_path_and_collision_names_follow_storage_contract(media_files):
    assert media_files.asset_directory("image", "M42") == media_files.layout.root / "storage/images/M42"
    assert media_files.directory_name("image", "M42", occupied={"M42"}) == "M42 (2)"
    directory = media_files.asset_directory("sequence", "Ha")
    assert media_files.stored_filename(directory, "Light_1.fit", target_extension=".fits") == "Light_1.fits"
    assert media_files.stored_filename(directory, "Light_1.fit", target_extension=".fits", occupied={"light_1.FITS"}) == "Light_1 (2).fits"
    with pytest.raises(ValueError):
        media_files.asset_directory("image", "../escape")


def test_inspect_asset_entries_distinguishes_missing_directory_from_missing_parent(media_files):
    directories.create_asset_directory(media_files, "image", "Present")
    present = media_files.asset_directory("image", "Present")
    (present / "001.fits").write_bytes(b"frame")
    assert [name for name, _ in reading.inspect_asset_entries(media_files, "image", "Present")] == ["001.fits"]

    (present / "001.fits").unlink()
    present.rmdir()
    # The parent still exists, so only the missing Asset directory is confirmed.
    assert reading.inspect_asset_entries(media_files, "image", "Present") is None

    with pytest.raises(NotADirectoryError):
        reading.inspect_asset_entries(media_files, "sequence", "MissingParent")


def test_managed_key_validation_rejects_other_storage_roots(media_files):
    with pytest.raises(ValueError):
        reading.inspect(media_files, "database/astrophoto.sqlite3")
    with pytest.raises(ValueError):
        reading.inspect(media_files, "storage/images/../escape/file.fits")
