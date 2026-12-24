"""Verify managed media publication and staged Asset directory behavior."""

import pytest
from tests.support.media import create_test_asset_directory

from astrophoto.storage.media import deletions, directories, publication, reading, staging


def test_staged_file_publication_is_exclusive_and_preserves_identity(managed_media_paths, tmp_path):

    source_file_path = tmp_path / "input.fit"
    source_file_path.write_bytes(b"fits-payload")
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(12, 0)
    staged_media_file = staging.stage_source_copy(
        managed_media_paths,
        source_file_path,
        operation_stage_key=operation_stage_key,
        stage_budget_bytes=100,
    )
    assert staged_media_file.storage_relative_key == operation_stage_key
    assert (
        staged_media_file.staged_file_fingerprint
        == reading.read_source_fingerprint(managed_media_paths.library_storage_root / operation_stage_key).encode_file_identity()
    )

    create_test_asset_directory(managed_media_paths, "image", "M42")
    published_media_file = publication.publish_staged_file(
        managed_media_paths,
        staged_media_file,
        asset_media_type="image",
        media_asset_name="M42",
        stored_media_filename="M42.fits",
    )
    assert published_media_file.published_relative_key == "storage/images/M42/M42.fits"
    assert published_media_file.published_size_bytes == len(b"fits-payload")
    assert (
        reading.read_managed_file_identity(managed_media_paths, published_media_file.published_relative_key).encode_file_identity()
        == staged_media_file.staged_file_fingerprint
        == published_media_file.published_file_fingerprint
    )
    with reading.open_managed_file(
        managed_media_paths,
        published_media_file.published_relative_key,
    ) as media_read_stream:
        assert media_read_stream.read() == b"fits-payload"
    with pytest.raises(FileExistsError):
        publication.publish_staged_file(
            managed_media_paths,
            staged_media_file,
            asset_media_type="image",
            media_asset_name="M42",
            stored_media_filename="M42.fits",
        )


def test_asset_directory_rename_requires_exact_registered_manifest(managed_media_paths):

    asset_directory_path = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    (asset_directory_path / "001.fits").write_bytes(b"frame")
    asset_file_key = managed_media_paths.build_asset_relative_key("sequence", "Ha", "001.fits")
    registered_file_identity = reading.read_managed_file_identity(managed_media_paths, asset_file_key)

    with pytest.raises(ValueError, match="contents changed"):
        directories.rename_asset_directory(managed_media_paths, "sequence", "Ha", "Ha Renamed", expected_files_by_name={})
    assert asset_directory_path.is_dir()
    assert not managed_media_paths.resolve_asset_directory("sequence", "Ha Renamed").exists()

    renamed_relative_keys = directories.rename_asset_directory(
        managed_media_paths,
        "sequence",
        "Ha",
        "Ha Renamed",
        expected_files_by_name={"001.fits": registered_file_identity},
    )
    assert renamed_relative_keys == ("storage/sequences/Ha", "storage/sequences/Ha Renamed")
    assert (managed_media_paths.resolve_asset_directory("sequence", "Ha Renamed") / "001.fits").read_bytes() == b"frame"


def test_sequence_directory_publishes_complete_unit_and_removes_verified_manifest(managed_media_paths, tmp_path):

    first_source_path = tmp_path / "001.fit"
    second_source_path = tmp_path / "002.fit"
    first_source_path.write_bytes(b"frame-1")
    second_source_path.write_bytes(b"frame-2")
    staged_asset_directory = publication.create_asset_stage(managed_media_paths, 31, 0, "sequence", "Ha")
    first_staged_file = staging.stage_source_copy(
        managed_media_paths,
        first_source_path,
        operation_stage_key=managed_media_paths.allocate_operation_stage_key(31, 0),
        stage_budget_bytes=100,
    )
    staged_asset_directory = publication.add_staged_file(
        managed_media_paths,
        staged_asset_directory,
        first_staged_file,
        "001.fits",
    )
    second_staged_file = staging.stage_source_copy(
        managed_media_paths,
        second_source_path,
        operation_stage_key=managed_media_paths.allocate_operation_stage_key(31, 1),
        stage_budget_bytes=100,
    )
    staged_asset_directory = publication.add_staged_file(
        managed_media_paths,
        staged_asset_directory,
        second_staged_file,
        "002.fits",
    )
    expected_file_entry_map = dict(staged_asset_directory.staged_file_entries)
    assert not managed_media_paths.resolve_asset_directory("sequence", "Ha").exists()

    published_asset_record = publication.publish_asset_stage(
        managed_media_paths,
        staged_asset_directory,
        expected_file_entry_map,
    )
    published_asset_directory = managed_media_paths.resolve_asset_directory("sequence", "Ha")
    assert published_asset_record.published_relative_key == "storage/sequences/Ha"
    assert {asset_entry_path.name for asset_entry_path in published_asset_directory.iterdir()} == set(expected_file_entry_map)
    assert all(
        reading.read_managed_file_identity(managed_media_paths, f"storage/sequences/Ha/{stored_media_filename}") == expected_file_identity
        for stored_media_filename, expected_file_identity in expected_file_entry_map.items()
    )

    staged_asset_removal = deletions.stage_asset_removal(
        managed_media_paths,
        "sequence",
        "Ha",
        32,
        expected_file_entry_map,
    )
    assert not published_asset_directory.exists()
    deletions.restore_asset_removal(managed_media_paths, staged_asset_removal)
    assert published_asset_directory.is_dir()
    removed_asset_record = deletions.stage_asset_removal(
        managed_media_paths,
        "sequence",
        "Ha",
        33,
        expected_file_entry_map,
    )
    assert deletions.remove_staged_asset(managed_media_paths, removed_asset_record) == sum(
        expected_file_identity.media_size_bytes for expected_file_identity in expected_file_entry_map.values()
    )
    assert not published_asset_directory.exists()


def test_asset_directory_publication_rejects_unknown_staged_entry(managed_media_paths, tmp_path):

    source_media_path = tmp_path / "001.fit"
    source_media_path.write_bytes(b"frame")
    staged_asset_directory = publication.create_asset_stage(managed_media_paths, 41, 0, "sequence", "Ha")
    staged_source_file = staging.stage_source_copy(
        managed_media_paths,
        source_media_path,
        operation_stage_key=managed_media_paths.allocate_operation_stage_key(41, 0),
        stage_budget_bytes=100,
    )
    staged_asset_directory = publication.add_staged_file(
        managed_media_paths,
        staged_asset_directory,
        staged_source_file,
        "001.fits",
    )
    expected_file_entry_map = dict(staged_asset_directory.staged_file_entries)
    staged_directory_path = managed_media_paths.library_storage_root / staged_asset_directory.directory_stage_key
    (staged_directory_path / "unknown.txt").write_bytes(b"unknown")
    with pytest.raises(ValueError, match="contents changed"):
        publication.publish_asset_stage(
            managed_media_paths,
            staged_asset_directory,
            expected_file_entry_map,
        )
    assert not managed_media_paths.resolve_asset_directory("sequence", "Ha").exists()

    raw_asset_directory = create_test_asset_directory(managed_media_paths, "sequence", "Raw")
    (raw_asset_directory / "001.fits").write_bytes(b"registered")
    (raw_asset_directory / "unknown.txt").write_bytes(b"unregistered")
    registered_file_identity = reading.read_managed_file_identity(
        managed_media_paths,
        "storage/sequences/Raw/001.fits",
    )
    with pytest.raises(ValueError, match="contents changed"):
        deletions.stage_asset_removal(
            managed_media_paths,
            "sequence",
            "Raw",
            42,
            {"001.fits": registered_file_identity},
        )
    assert (raw_asset_directory / "unknown.txt").exists()
