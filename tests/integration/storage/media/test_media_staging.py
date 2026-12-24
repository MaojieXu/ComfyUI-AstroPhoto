"""Exercise media staging in an isolated library."""

import pytest

from astrophoto.storage.media import deletions, publication, staging


def test_discard_staged_removes_only_the_original_verified_candidate(managed_media_paths, tmp_path):
    source_file_path = tmp_path / "input.fit"
    source_file_path.write_bytes(b"candidate")
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(22, 0)
    staged_media_file = staging.stage_source_copy(
        managed_media_paths, source_file_path, operation_stage_key=operation_stage_key, stage_budget_bytes=100
    )
    staging.remove_staged_file(managed_media_paths, staged_media_file)
    assert not (managed_media_paths.library_storage_root / operation_stage_key).exists()

    replacement_stage_file = staging.stage_source_copy(
        managed_media_paths,
        source_file_path,
        operation_stage_key=managed_media_paths.allocate_operation_stage_key(22, 1),
        stage_budget_bytes=100,
    )
    staged_file_path = managed_media_paths.library_storage_root / replacement_stage_file.storage_relative_key
    source_file_path.write_bytes(b"different")
    source_file_path.replace(staged_file_path)
    with pytest.raises(ValueError, match="identity changed"):
        staging.remove_staged_file(managed_media_paths, replacement_stage_file)
    assert staged_file_path.read_bytes() == b"different"


def test_stage_copy_enforces_budget_and_cleans_its_partial_file(managed_media_paths, tmp_path):
    source_file_path = tmp_path / "large.fit"
    source_file_path.write_bytes(b"more-than-budget")
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(3, 0)
    with pytest.raises(ValueError, match="byte budget"):
        staging.stage_source_copy(managed_media_paths, source_file_path, operation_stage_key=operation_stage_key, stage_budget_bytes=3)
    assert not (managed_media_paths.library_storage_root / operation_stage_key).exists()


def test_interrupted_import_stages_can_be_discarded_by_verified_identity(managed_media_paths, tmp_path):
    source_file_path = tmp_path / "frame.fit"
    source_file_path.write_bytes(b"frame-data")
    operation_file_key = managed_media_paths.allocate_operation_stage_key(61, 0)
    staged_media_file = staging.stage_source_copy(
        managed_media_paths, source_file_path, operation_stage_key=operation_file_key, stage_budget_bytes=100
    )
    staging.remove_staged_file(managed_media_paths, staged_media_file)
    assert not deletions.has_staged_file(managed_media_paths, operation_file_key)

    asset_stage_key = managed_media_paths.allocate_asset_stage_key(62, 0)
    asset_directory_stage = publication.create_asset_stage(
        managed_media_paths, 62, 0, "sequence", "Ha", requested_stage_key=asset_stage_key
    )
    asset_stage_dir = managed_media_paths.library_storage_root / asset_stage_key
    asset_file_stage = staging.stage_source_copy(
        managed_media_paths,
        source_file_path,
        operation_stage_key=managed_media_paths.allocate_operation_stage_key(62, 0),
        stage_budget_bytes=100,
    )
    asset_directory_stage = publication.add_staged_file(managed_media_paths, asset_directory_stage, asset_file_stage, "frame.fits")
    media_file_identity = dict(asset_directory_stage.staged_file_entries)["frame.fits"]
    assert (
        publication.remove_interrupted_asset_stage(
            managed_media_paths,
            asset_stage_key,
            {"frame.fits": media_file_identity},
            expected_directory_identity=asset_directory_stage.stage_directory_identity,
        )
        == media_file_identity.media_size_bytes
    )
    assert not asset_stage_dir.exists()
    assert not deletions.has_staged_file(managed_media_paths, asset_file_stage.storage_relative_key)
    assert not deletions.has_asset_directory_stage(managed_media_paths, asset_stage_key)


def test_converter_stage_writer_enforces_output_budget(managed_media_paths):
    storage_relative_key = managed_media_paths.allocate_operation_stage_key(14, 0)
    staged_media_file = staging.write_staged_file(
        managed_media_paths,
        storage_relative_key,
        lambda stage_output_stream: stage_output_stream.write(b"fits-output"),
        stage_budget_bytes=20,
    )
    assert staged_media_file.media_size_bytes == len(b"fits-output")
    assert (managed_media_paths.library_storage_root / storage_relative_key).read_bytes() == b"fits-output"

    overflow_stage_key = managed_media_paths.allocate_operation_stage_key(14, 1)

    def write_oversized_payload(stage_output_stream):
        """Exceed the stage budget with a second write.

        Args:
            stage_output_stream: Bounded stage writer under test.
        """
        stage_output_stream.write(b"over")
        stage_output_stream.write(b"budget")

    with pytest.raises(ValueError, match="budget"):
        staging.write_staged_file(managed_media_paths, overflow_stage_key, write_oversized_payload, stage_budget_bytes=5)
    assert not (managed_media_paths.library_storage_root / overflow_stage_key).exists()


def test_staging_rejects_truncated_output_and_removes_partial(managed_media_paths):
    storage_relative_key = managed_media_paths.allocate_operation_stage_key(14, 0)

    def write_truncated_payload(stage_output_stream):
        """Truncate after writing to simulate a converter losing output.

        Args:
            stage_output_stream: Bounded stage writer under test.
        """
        stage_output_stream.write(b"payload")
        stage_output_stream.truncate(3)

    with pytest.raises(OSError, match="Stage length"):
        staging.write_staged_file(managed_media_paths, storage_relative_key, write_truncated_payload, stage_budget_bytes=20)
    assert not (managed_media_paths.library_storage_root / storage_relative_key).exists()


def test_stage_copy_preserves_replacement_after_failed_write(managed_media_paths):
    storage_relative_key = managed_media_paths.allocate_operation_stage_key(14, 0)
    media_file_path = managed_media_paths.library_storage_root / storage_relative_key

    def write_failing_output(stage_output_stream):
        """Replace the partial file before surfacing a converter failure.

        Args:
            stage_output_stream: Bounded stage writer under test.
        """
        stage_output_stream.write(b"payload")
        stage_output_stream.close()
        replacement_file_path = media_file_path.with_suffix(".other")
        replacement_file_path.write_bytes(b"replacement")
        replacement_file_path.replace(media_file_path)
        raise OSError("Conversion failed")

    with pytest.raises(OSError, match="Conversion failed"):
        staging.write_staged_file(managed_media_paths, storage_relative_key, write_failing_output, stage_budget_bytes=20)
    assert media_file_path.read_bytes() == b"replacement"


def test_stage_writer_rewrites_header_without_growing_payload(managed_media_paths):
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(17, 0)

    def write_video_header(stage_output_stream):
        """Backfill a frame count at the start of a full stage.

        Args:
            stage_output_stream: Exclusive output limited to eight bytes.
        """
        stage_output_stream.write(b"0000data")
        stage_output_stream.seek(0)
        stage_output_stream.write(b"0001")
        assert stage_output_stream.seek(0, 2) == 8
        with pytest.raises(ValueError, match="budget"):
            stage_output_stream.seek(9)

    staged_media_file = staging.write_staged_file(managed_media_paths, operation_stage_key, write_video_header, stage_budget_bytes=8)

    assert staged_media_file.media_size_bytes == 8
    assert (managed_media_paths.library_storage_root / operation_stage_key).read_bytes() == b"0001data"
