"""Exercise media reading in an isolated library."""

import pytest
from tests.support.media import create_test_asset_directory

from astrophoto.storage.media import identity as media_file_identity_module
from astrophoto.storage.media import reading


def test_directory_scan_and_inspection_never_open_media(managed_media_paths, monkeypatch):
    media_directory_path = create_test_asset_directory(managed_media_paths, "image", "Ha")
    media_file_path = media_directory_path / "frame.fits"
    media_file_path.write_bytes(b"original")
    media_file_stat = media_file_path.stat()

    def assert_no_content_read(*open_positional_arguments, **open_keyword_arguments):
        """Fail if metadata inspection opens a file."""
        pytest.fail("Unexpected content read")

    monkeypatch.setattr(type(media_file_path), "open", assert_no_content_read)
    expected_file_identity = media_file_identity_module.MediaFileIdentity(
        media_file_stat.st_size, media_file_stat.st_mtime_ns, media_file_stat.st_dev, media_file_stat.st_ino
    )
    assert reading.read_source_fingerprint(media_file_path) == expected_file_identity
    assert reading.inspect_asset_entries(managed_media_paths, "image", "Ha") == [(media_file_path.name, expected_file_identity)]
    assert reading.read_managed_file_identity(managed_media_paths, "storage/images/Ha/frame.fits") == expected_file_identity


def test_source_fingerprint_rejects_replacement_during_preflight(tmp_path):
    source_file_path = tmp_path / "authorized.fit"
    source_file_path.write_bytes(b"original")
    source_file_identity = reading.read_source_fingerprint(source_file_path)
    with reading.open_verified_source(source_file_path, source_file_identity) as media_file_stream:
        assert media_file_stream.read() == b"original"
    source_file_path.write_bytes(b"replacement-content")
    with pytest.raises(ValueError, match="fingerprint"):
        with reading.open_verified_source(source_file_path, source_file_identity):
            pass


def test_copy_out_verifies_and_never_overwrites(managed_media_paths, tmp_path):
    create_test_asset_directory(managed_media_paths, "video", "Jupiter")
    source_file_path = managed_media_paths.resolve_asset_directory("video", "Jupiter") / "Jupiter.ser"
    source_file_path.write_bytes(b"video")
    storage_relative_key = managed_media_paths.build_asset_relative_key("video", "Jupiter", "Jupiter.ser")
    media_file_identity = reading.read_managed_file_identity(managed_media_paths, storage_relative_key)
    export_destination_dir = tmp_path / "export"
    export_destination_dir.mkdir()

    export_copy_result = reading.copy_managed_file(
        managed_media_paths, storage_relative_key, export_destination_dir, "Jupiter.ser", media_file_identity
    )
    assert export_copy_result.export_file_name == "Jupiter.ser"
    assert export_copy_result.media_size_bytes == media_file_identity.media_size_bytes
    assert (export_destination_dir / export_copy_result.export_file_name).read_bytes() == b"video"
    with pytest.raises(FileExistsError):
        reading.copy_managed_file(managed_media_paths, storage_relative_key, export_destination_dir, "Jupiter.ser", media_file_identity)


def test_verify_export_directory_is_read_only_and_requires_the_exact_file_manifest(managed_media_paths, tmp_path):
    create_test_asset_directory(managed_media_paths, "video", "Jupiter")
    source_file_path = managed_media_paths.resolve_asset_directory("video", "Jupiter") / "Jupiter.ser"
    source_file_path.write_bytes(b"video")
    media_file_identity = reading.read_managed_file_identity(
        managed_media_paths, managed_media_paths.build_asset_relative_key("video", "Jupiter", "Jupiter.ser")
    )
    export_destination_dir = tmp_path / "export-verification"
    exported_asset_dir = export_destination_dir / "Jupiter"
    exported_asset_dir.mkdir(parents=True)
    published_export_result = reading.copy_managed_file(
        managed_media_paths, "storage/videos/Jupiter/Jupiter.ser", exported_asset_dir, "Jupiter.ser", media_file_identity
    )
    assert (
        reading.verify_export_directory(managed_media_paths, export_destination_dir, "Jupiter", {"Jupiter.ser": media_file_identity})
        is None
    )
    media_file_identity = published_export_result.exported_file_identity

    assert reading.verify_export_directory(
        managed_media_paths, export_destination_dir, "Jupiter", {"Jupiter.ser": media_file_identity}
    ) == len(b"video")
    replacement_file_path = export_destination_dir / "replacement.ser"
    replacement_file_path.write_bytes(b"video")
    replacement_file_path.replace(exported_asset_dir / "Jupiter.ser")
    assert (
        reading.verify_export_directory(managed_media_paths, export_destination_dir, "Jupiter", {"Jupiter.ser": media_file_identity})
        is None
    )
    media_file_identity = reading.read_source_fingerprint(exported_asset_dir / "Jupiter.ser")
    (exported_asset_dir / "extra.txt").write_bytes(b"outside result")
    assert (
        reading.verify_export_directory(managed_media_paths, export_destination_dir, "Jupiter", {"Jupiter.ser": media_file_identity})
        is None
    )
    assert (exported_asset_dir / "extra.txt").read_bytes() == b"outside result"


def test_scan_rejects_hard_links(managed_media_paths, tmp_path):
    media_directory_path = create_test_asset_directory(managed_media_paths, "image", "Ha")
    source_file_path = tmp_path / "other.fits"
    source_file_path.write_bytes(b"original")
    (media_directory_path / "frame.fits").hardlink_to(source_file_path)
    with pytest.raises(ValueError, match="owned regular file"):
        reading.list_asset_entries(managed_media_paths, "image", "Ha")
