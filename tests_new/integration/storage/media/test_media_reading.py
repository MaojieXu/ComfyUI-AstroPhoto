import pytest

from astrophoto_new.storage.media import directories, reading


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
    (output / "Jupiter.ser").write_bytes(b"video")

    assert reading.verify_export_directory(media_files, destination, "Jupiter", {"Jupiter.ser": identity}) == len(b"video")
    (output / "extra.txt").write_bytes(b"outside result")
    assert reading.verify_export_directory(media_files, destination, "Jupiter", {"Jupiter.ser": identity}) is None
    assert (output / "extra.txt").read_bytes() == b"outside result"
