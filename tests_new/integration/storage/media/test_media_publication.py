import pytest

from astrophoto_new.storage.media import deletions, directories, publication, reading, staging


def test_stage_and_publish_are_exclusive_and_preserve_identity(media_files, tmp_path):
    source = tmp_path / "input.fit"
    source.write_bytes(b"fits-payload")
    stage_key = media_files.new_operation_stage_key(12, 0)
    staged = staging.stage_copy(media_files, source, stage_key=stage_key, max_bytes=100)
    assert staged.relative_key == stage_key
    assert staged.fingerprint == reading.source_fingerprint(media_files.layout.root / stage_key).as_json()

    directories.create_asset_directory(media_files, "image", "M42")
    published = publication.publish(media_files, staged, media_type="image", asset_name="M42", stored_filename="M42.fits")
    assert published.relative_key == "storage/images/M42/M42.fits"
    assert published.size_bytes == len(b"fits-payload")
    assert reading.inspect(media_files, published.relative_key).as_json() == staged.fingerprint == published.fingerprint
    with reading.open_read(media_files, published.relative_key) as stream:
        assert stream.read() == b"fits-payload"
    with pytest.raises(FileExistsError):
        publication.publish(media_files, staged, media_type="image", asset_name="M42", stored_filename="M42.fits")


def test_directory_rename_requires_exact_registered_file_manifest(media_files):
    directories.create_asset_directory(media_files, "sequence", "Ha")
    directory = media_files.asset_directory("sequence", "Ha")
    (directory / "001.fits").write_bytes(b"frame")
    key = media_files.asset_relative_key("sequence", "Ha", "001.fits")
    identity = reading.inspect(media_files, key)

    with pytest.raises(ValueError, match="contents changed"):
        directories.rename_asset_directory(media_files, "sequence", "Ha", "Ha Renamed", expected_entries={})
    assert directory.is_dir()
    assert not media_files.asset_directory("sequence", "Ha Renamed").exists()

    renamed = directories.rename_asset_directory(media_files, "sequence", "Ha", "Ha Renamed", expected_entries={"001.fits": identity})
    assert renamed == ("storage/sequences/Ha", "storage/sequences/Ha Renamed")
    assert (media_files.asset_directory("sequence", "Ha Renamed") / "001.fits").read_bytes() == b"frame"


def test_sequence_directory_is_published_as_one_complete_unit(media_files, tmp_path):
    first = tmp_path / "001.fit"
    second = tmp_path / "002.fit"
    first.write_bytes(b"frame-1")
    second.write_bytes(b"frame-2")
    stage = publication.create_asset_stage(media_files, 31, 0, "sequence", "Ha")
    first_stage = staging.stage_copy(media_files, first, stage_key=media_files.new_operation_stage_key(31, 0), max_bytes=100)
    stage = publication.add_staged_file(media_files, stage, first_stage, "001.fits")
    second_stage = staging.stage_copy(media_files, second, stage_key=media_files.new_operation_stage_key(31, 1), max_bytes=100)
    stage = publication.add_staged_file(media_files, stage, second_stage, "002.fits")
    expected = dict(stage.entries)
    publication.verify_asset_stage(media_files, stage, expected)
    assert not media_files.asset_directory("sequence", "Ha").exists()

    published = publication.publish_asset_stage(media_files, stage, expected)
    target = media_files.asset_directory("sequence", "Ha")
    assert published.relative_key == "storage/sequences/Ha"
    assert set(path.name for path in target.iterdir()) == set(expected)
    assert all(reading.inspect(media_files, f"storage/sequences/Ha/{name}") == identity for name, identity in expected.items())

    restored = deletions.stage_asset_removal(media_files, "sequence", "Ha", 32, expected)
    assert not target.exists()
    deletions.restore_asset_removal(media_files, restored)
    assert target.is_dir()
    removed = deletions.stage_asset_removal(media_files, "sequence", "Ha", 33, expected)
    assert deletions.purge_asset_removal(media_files, removed) == sum(item.size_bytes for item in expected.values())
    assert not target.exists()


def test_asset_directory_publication_and_delete_reject_unknown_entries(media_files, tmp_path):
    source = tmp_path / "001.fit"
    source.write_bytes(b"frame")
    stage = publication.create_asset_stage(media_files, 41, 0, "sequence", "Ha")
    staged = staging.stage_copy(media_files, source, stage_key=media_files.new_operation_stage_key(41, 0), max_bytes=100)
    stage = publication.add_staged_file(media_files, stage, staged, "001.fits")
    expected = dict(stage.entries)
    staging_dir = media_files.layout.root / stage.stage_key
    (staging_dir / "unknown.txt").write_bytes(b"unknown")
    with pytest.raises(ValueError, match="contents changed"):
        publication.publish_asset_stage(media_files, stage, expected)
    assert not media_files.asset_directory("sequence", "Ha").exists()

    directories.create_asset_directory(media_files, "sequence", "Raw")
    raw = media_files.asset_directory("sequence", "Raw")
    (raw / "001.fits").write_bytes(b"registered")
    (raw / "unknown.txt").write_bytes(b"unregistered")
    with pytest.raises(ValueError, match="contents changed"):
        deletions.stage_asset_removal(
            media_files, "sequence", "Raw", 42, {"001.fits": reading.inspect(media_files, "storage/sequences/Raw/001.fits")}
        )
    assert (raw / "unknown.txt").exists()
