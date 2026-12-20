import pytest

from astrophoto_new.storage.media import directories, reading
from astrophoto_new.storage.media import identity as media_identity


def test_directory_scan_and_inspection_never_open_media(media_files, monkeypatch):
    directory = directories.create_asset_directory(media_files, "image", "Ha")
    path = directory / "frame.fits"
    path.write_bytes(b"original")
    info = path.stat()

    def reject_open(*args, **kwargs):
        pytest.fail("Unexpected content read")

    monkeypatch.setattr(type(path), "open", reject_open)
    expected = media_identity.FileIdentity(info.st_size, info.st_mtime_ns, info.st_dev, info.st_ino)
    assert reading.source_fingerprint(path) == expected
    assert reading.inspect_asset_entries(media_files, "image", "Ha") == [(path.name, expected)]
    assert reading.inspect(media_files, "storage/images/Ha/frame.fits") == expected


def test_source_fingerprint_rejects_replacement_during_preflight(tmp_path):
    source = tmp_path / "authorized.fit"
    source.write_bytes(b"original")
    fingerprint = reading.source_fingerprint(source)
    with reading.open_source(source, fingerprint) as stream:
        assert stream.read() == b"original"
    source.write_bytes(b"replacement-content")
    with pytest.raises(ValueError, match="fingerprint"):
        with reading.open_source(source, fingerprint):
            pass


def test_copy_out_verifies_and_never_overwrites(media_files, tmp_path):
    directories.create_asset_directory(media_files, "video", "Jupiter")
    source = media_files.asset_directory("video", "Jupiter") / "Jupiter.ser"
    source.write_bytes(b"video")
    key = media_files.asset_relative_key("video", "Jupiter", "Jupiter.ser")
    identity = reading.inspect(media_files, key)
    destination = tmp_path / "export"
    destination.mkdir()

    result = reading.copy_out(media_files, key, destination, "Jupiter.ser", identity)
    assert result.filename == "Jupiter.ser"
    assert result.size_bytes == identity.size_bytes
    assert (destination / result.filename).read_bytes() == b"video"
    with pytest.raises(FileExistsError):
        reading.copy_out(media_files, key, destination, "Jupiter.ser", identity)


def test_verify_export_directory_is_read_only_and_requires_the_exact_file_manifest(media_files, tmp_path):
    directories.create_asset_directory(media_files, "video", "Jupiter")
    source = media_files.asset_directory("video", "Jupiter") / "Jupiter.ser"
    source.write_bytes(b"video")
    identity = reading.inspect(media_files, media_files.asset_relative_key("video", "Jupiter", "Jupiter.ser"))
    destination = tmp_path / "export-verification"
    output = destination / "Jupiter"
    output.mkdir(parents=True)
    copied = reading.copy_out(media_files, "storage/videos/Jupiter/Jupiter.ser", output, "Jupiter.ser", identity)
    assert reading.verify_export_directory(media_files, destination, "Jupiter", {"Jupiter.ser": identity}) is None
    identity = copied.identity

    assert reading.verify_export_directory(media_files, destination, "Jupiter", {"Jupiter.ser": identity}) == len(b"video")
    replacement = destination / "replacement.ser"
    replacement.write_bytes(b"video")
    replacement.replace(output / "Jupiter.ser")
    assert reading.verify_export_directory(media_files, destination, "Jupiter", {"Jupiter.ser": identity}) is None
    identity = reading.source_fingerprint(output / "Jupiter.ser")
    (output / "extra.txt").write_bytes(b"outside result")
    assert reading.verify_export_directory(media_files, destination, "Jupiter", {"Jupiter.ser": identity}) is None
    assert (output / "extra.txt").read_bytes() == b"outside result"


def test_scan_rejects_hard_links(media_files, tmp_path):
    directory = directories.create_asset_directory(media_files, "image", "Ha")
    source = tmp_path / "other.fits"
    source.write_bytes(b"original")
    (directory / "frame.fits").hardlink_to(source)
    with pytest.raises(ValueError, match="owned regular file"):
        reading.list_asset_entries(media_files, "image", "Ha")
