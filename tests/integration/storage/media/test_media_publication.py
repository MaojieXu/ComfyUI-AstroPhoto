"""Verify managed media publication and staged Asset directory behavior."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy
import pytest
from tests.support.media import create_test_asset_directory, read_fixture_pixels, remove_fixture_image

from astrophoto.storage.media import (
    ManagedMediaPaths,
    MediaFileIdentity,
    StagedAssetDirectoryRecord,
    deletions,
    directories,
    publication,
    reading,
    staging,
)


def test_staged_file_publication_is_exclusive_and_preserves_identity(managed_media_paths):
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(12, 0)
    staged_media_file = staging.write_staged_file(
        managed_media_paths, operation_stage_key, lambda stage_output_stream: stage_output_stream.write(b"video"), stage_budget_bytes=100
    )
    assert staged_media_file.storage_relative_key == operation_stage_key
    assert staged_media_file.staged_file_identity == reading.read_source_fingerprint(
        managed_media_paths.library_storage_root / operation_stage_key
    )

    create_test_asset_directory(managed_media_paths, "video", "M42")
    published_media_file = publication.publish_staged_file(
        managed_media_paths,
        staged_media_file,
        asset_media_type="video",
        media_asset_name="M42",
        stored_media_filename="M42.ser",
    )
    assert published_media_file.published_relative_key == "storage/videos/M42/M42.ser"
    assert published_media_file.published_file_identity.media_size_bytes == len(b"video")
    assert (
        reading.read_managed_file_identity(managed_media_paths, published_media_file.published_relative_key)
        == staged_media_file.staged_file_identity
        == published_media_file.published_file_identity
    )
    with reading.open_managed_file(
        managed_media_paths,
        published_media_file.published_relative_key,
    ) as media_read_stream:
        assert media_read_stream.read() == b"video"
    with pytest.raises(FileExistsError):
        publication.publish_staged_file(
            managed_media_paths,
            staged_media_file,
            asset_media_type="video",
            media_asset_name="M42",
            stored_media_filename="M42.ser",
        )


def test_asset_directory_rename_requires_exact_registered_manifest(managed_media_paths):
    asset_directory_path = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    staging.write_image_directory(asset_directory_path / "001.zarr", numpy.ones((2, 2), dtype=numpy.uint16), None)
    asset_file_key = managed_media_paths.build_asset_relative_key("sequence", "Ha", "001.zarr")
    registered_file_identity = reading.read_managed_file_identity(managed_media_paths, asset_file_key)

    with pytest.raises(ValueError, match="contents changed"):
        directories.rename_asset_directory(managed_media_paths, "sequence", "Ha", "Ha Renamed", expected_files_by_name={})
    assert asset_directory_path.is_dir()
    assert not managed_media_paths.resolve_asset_directory("sequence", "Ha Renamed").exists()

    assert directories.rename_asset_directory(
        managed_media_paths, "sequence", "Ha", "Ha", expected_files_by_name={"001.zarr": registered_file_identity}
    ) == ("storage/sequences/Ha", "storage/sequences/Ha")

    renamed_relative_keys = directories.rename_asset_directory(
        managed_media_paths,
        "sequence",
        "Ha",
        "Ha Renamed",
        expected_files_by_name={"001.zarr": registered_file_identity},
    )
    assert renamed_relative_keys == ("storage/sequences/Ha", "storage/sequences/Ha Renamed")
    assert (read_fixture_pixels(managed_media_paths.resolve_asset_directory("sequence", "Ha Renamed") / "001.zarr") == 1).all()


def test_internal_file_publication_preserves_identity_without_serialization(managed_media_paths):
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(12, 1)
    with patch.object(
        MediaFileIdentity, "encode_file_identity", autospec=True, side_effect=MediaFileIdentity.encode_file_identity
    ) as encode_file_probe:
        staged_media_file = staging.write_staged_file(
            managed_media_paths, operation_stage_key, lambda stage_output_stream: stage_output_stream.write(b"frame"), stage_budget_bytes=5
        )
        original_file_identity = reading.read_source_fingerprint(managed_media_paths.library_storage_root / operation_stage_key)
        published_media_file = publication.publish_staged_file(
            managed_media_paths,
            staged_media_file,
            asset_media_type="video",
            media_asset_name="M42",
            stored_media_filename="frame.ser",
            should_create_asset_directory=True,
        )
    assert reading.read_managed_file_identity(managed_media_paths, published_media_file.published_relative_key) == original_file_identity
    assert encode_file_probe.call_count == 0


def test_publication_rejects_file_growth_after_stage_close(managed_media_paths):
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(13, 0)
    staged_media_file = staging.write_staged_file(
        managed_media_paths, operation_stage_key, lambda stage_output_stream: stage_output_stream.write(b"frame"), stage_budget_bytes=5
    )
    staged_file_path = managed_media_paths.resolve_operation_stage_path(operation_stage_key)
    with staged_file_path.open("ab") as competing_file_stream:
        competing_file_stream.write(b"extra")
    destination_asset_dir = create_test_asset_directory(managed_media_paths, "video", "M42")
    with pytest.raises(ValueError, match="Staged file identity changed"):
        publication.publish_staged_file(
            managed_media_paths, staged_media_file, asset_media_type="video", media_asset_name="M42", stored_media_filename="frame.ser"
        )
    assert staged_file_path.read_bytes() == b"frameextra"
    assert not (destination_asset_dir / "frame.ser").exists()


@pytest.mark.parametrize("has_competing_file", [False, True])
def test_case_only_rename_rolls_back_only_an_unchanged_stage(managed_media_paths, monkeypatch, has_competing_file):
    original_asset_dir = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    staging.write_image_directory(original_asset_dir / "001.zarr", numpy.ones((2, 2), dtype=numpy.uint16), None)
    registered_files_by_name = dict(reading.list_asset_entries(managed_media_paths, "sequence", "Ha"))
    temporary_asset_dir = original_asset_dir.with_name(".ap-rename-test")
    rename_without_replacement = directories.rename_without_replacement

    def stop_case_publication(source_asset_dir: Path, destination_asset_dir: Path) -> None:
        """Fail the second hop while leaving the recovery hop available.

        Args:
            source_asset_dir: Original directory or the reserved sibling.
            destination_asset_dir: Exact spelling requested for this hop.
        """
        if destination_asset_dir.name == "ha":
            assert source_asset_dir == temporary_asset_dir
            if has_competing_file:
                (source_asset_dir / "foreign.fits").write_bytes(b"foreign")
            raise PermissionError("Rename denied")
        rename_without_replacement(source_asset_dir, destination_asset_dir)

    monkeypatch.setattr(directories, "rename_without_replacement", stop_case_publication)
    with pytest.raises(PermissionError, match="Rename denied") as publication_rename_error:
        directories.rename_asset_directory(
            managed_media_paths,
            "sequence",
            "Ha",
            "ha",
            expected_files_by_name=registered_files_by_name,
            temporary_directory_name=temporary_asset_dir.name,
        )

    expected_asset_dir = temporary_asset_dir if has_competing_file else original_asset_dir
    assert [asset_parent_entry.name for asset_parent_entry in original_asset_dir.parent.iterdir()] == [expected_asset_dir.name]
    assert (read_fixture_pixels(expected_asset_dir / "001.zarr") == 1).all()
    if has_competing_file:
        assert (expected_asset_dir / "foreign.fits").read_bytes() == b"foreign"
        assert publication_rename_error.value.__notes__ == ["Case-only directory rename recovery failed (ValueError)"]


def _stage_sequence_frames(
    managed_media_paths: ManagedMediaPaths, source_frame_count: int
) -> tuple[StagedAssetDirectoryRecord, dict[str, MediaFileIdentity]]:
    """Encode each fixture frame directly into the reserved sequence directory.

    Args:
        managed_media_paths: Library bound to the current test.
        source_frame_count: Number of distinct frames required by the scenario.
    """
    staged_asset_directory = publication.create_asset_stage(managed_media_paths, 31, 0, "sequence", "Ha")
    expected_file_entry_map = {}
    for source_frame_number in range(1, source_frame_count + 1):
        stored_frame_name = f"{source_frame_number:03}.zarr"
        staged_frame_file = staging.write_image_array(
            managed_media_paths,
            f"{staged_asset_directory.directory_stage_key}/{stored_frame_name}",
            numpy.full((2, 2), source_frame_number, dtype=numpy.uint16),
            stage_directory_identity=staged_asset_directory.stage_directory_identity,
        )
        expected_file_entry_map[stored_frame_name] = staged_frame_file.staged_file_identity
    return replace(staged_asset_directory, staged_file_entries=tuple(expected_file_entry_map.items())), expected_file_entry_map


def test_sequence_directory_publishes_complete_unit_and_removes_verified_manifest(managed_media_paths):
    staged_asset_directory, expected_file_entry_map = _stage_sequence_frames(managed_media_paths, 2)
    assert not managed_media_paths.resolve_asset_directory("sequence", "Ha").exists()

    with pytest.raises(ValueError, match="stage manifest changed"):
        publication.publish_asset_stage(managed_media_paths, staged_asset_directory, {})
    published_asset_record = publication.publish_asset_stage(
        managed_media_paths,
        staged_asset_directory,
        expected_file_entry_map,
    )
    published_asset_directory = managed_media_paths.resolve_asset_directory("sequence", "Ha")
    assert published_asset_record.published_relative_key == "storage/sequences/Ha"
    assert published_asset_record.published_directory_identity == staged_asset_directory.stage_directory_identity
    assert (read_fixture_pixels(published_asset_directory / "001.zarr") == 1).all()
    assert (read_fixture_pixels(published_asset_directory / "002.zarr") == 2).all()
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
    staged_purge_record = deletions.stage_asset_removal(
        managed_media_paths,
        "sequence",
        "Ha",
        33,
        expected_file_entry_map,
    )
    assert deletions.remove_staged_asset(managed_media_paths, staged_purge_record) == sum(
        expected_file_identity.media_size_bytes for expected_file_identity in expected_file_entry_map.values()
    )
    assert not published_asset_directory.exists()


def test_asset_directory_publication_rejects_unknown_staged_entry(managed_media_paths):
    staged_asset_directory, expected_file_entry_map = _stage_sequence_frames(managed_media_paths, 1)
    staged_directory_path = managed_media_paths.library_storage_root / staged_asset_directory.directory_stage_key
    (staged_directory_path / "unknown.txt").write_bytes(b"unknown")
    with pytest.raises(ValueError, match="contents changed"):
        publication.publish_asset_stage(
            managed_media_paths,
            staged_asset_directory,
            expected_file_entry_map,
        )
    assert not managed_media_paths.resolve_asset_directory("sequence", "Ha").exists()
    with pytest.raises(ValueError, match="unknown file"):
        publication.remove_interrupted_asset_stage(
            managed_media_paths,
            staged_asset_directory.directory_stage_key,
            expected_file_entry_map,
            expected_directory_identity=staged_asset_directory.stage_directory_identity,
        )
    with pytest.raises(ValueError, match="not empty"):
        publication.remove_interrupted_asset_stage(
            managed_media_paths, staged_asset_directory.directory_stage_key, expected_file_entry_map, expected_directory_identity=None
        )
    assert (read_fixture_pixels(staged_directory_path / "001.zarr") == 1).all()
    assert (staged_directory_path / "unknown.txt").read_bytes() == b"unknown"

    raw_asset_directory = create_test_asset_directory(managed_media_paths, "sequence", "Raw")
    staging.write_image_directory(raw_asset_directory / "001.zarr", numpy.ones((2, 2), dtype=numpy.uint16), None)
    (raw_asset_directory / "unknown.txt").write_bytes(b"unregistered")
    registered_file_identity = reading.read_managed_file_identity(
        managed_media_paths,
        "storage/sequences/Raw/001.zarr",
    )
    with pytest.raises(ValueError, match="contents changed"):
        deletions.stage_asset_removal(
            managed_media_paths,
            "sequence",
            "Raw",
            42,
            {"001.zarr": registered_file_identity},
        )
    assert (raw_asset_directory / "unknown.txt").exists()


def test_asset_stage_cleanup_requires_identity_before_removing_remaining_frames(managed_media_paths):
    staged_asset_directory, expected_file_entry_map = _stage_sequence_frames(managed_media_paths, 2)
    asset_stage_key = staged_asset_directory.directory_stage_key
    staged_asset_dir = managed_media_paths.resolve_asset_stage_path(asset_stage_key)
    remove_fixture_image(staged_asset_dir / "001.zarr")
    with pytest.raises(ValueError, match="contents changed"):
        publication.remove_asset_stage(managed_media_paths, staged_asset_directory, expected_file_entry_map)
    with pytest.raises(ValueError, match="not empty"):
        publication.remove_interrupted_asset_stage(
            managed_media_paths, asset_stage_key, expected_file_entry_map, expected_directory_identity=None
        )
    assert (read_fixture_pixels(staged_asset_dir / "002.zarr") == 2).all()
    assert (
        publication.remove_interrupted_asset_stage(
            managed_media_paths,
            asset_stage_key,
            expected_file_entry_map,
            expected_directory_identity=staged_asset_directory.stage_directory_identity,
        )
        == expected_file_entry_map["002.zarr"].media_size_bytes
    )
    assert not staged_asset_dir.exists()


def test_recovery_without_directory_identity_can_discard_an_empty_stage(managed_media_paths):
    empty_asset_stage = publication.create_asset_stage(managed_media_paths, 33, 0, "sequence", "Ha")
    assert (
        publication.remove_interrupted_asset_stage(
            managed_media_paths, empty_asset_stage.directory_stage_key, {}, expected_directory_identity=None
        )
        == 0
    )
    assert not deletions.has_asset_directory_stage(managed_media_paths, empty_asset_stage.directory_stage_key)
