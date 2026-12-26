"""Exercise media staging in an isolated library."""

import io
import os
from functools import partial
from typing import BinaryIO

import pytest

from astrophoto.storage.media import deletions, publication, staging


def test_remove_staged_file_requires_original_file_identity(managed_media_paths, tmp_path):
    source_file_path = tmp_path / "input.fit"
    source_file_path.write_bytes(b"candidate")
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(22, 0)
    staged_media_file = staging.stage_source_copy(
        managed_media_paths, source_file_path, operation_stage_key=operation_stage_key, stage_budget_bytes=100
    )
    staging.remove_staged_file(managed_media_paths, staged_media_file)
    assert not (managed_media_paths.library_storage_root / operation_stage_key).exists()

    second_staged_file = staging.stage_source_copy(
        managed_media_paths,
        source_file_path,
        operation_stage_key=managed_media_paths.allocate_operation_stage_key(22, 1),
        stage_budget_bytes=100,
    )
    staged_file_path = managed_media_paths.library_storage_root / second_staged_file.storage_relative_key
    source_file_path.write_bytes(b"different")
    source_file_path.replace(staged_file_path)
    with pytest.raises(ValueError, match="identity changed"):
        staging.remove_staged_file(managed_media_paths, second_staged_file)
    assert staged_file_path.read_bytes() == b"different"


def test_stage_copy_enforces_budget_and_cleans_its_partial_file(managed_media_paths, tmp_path):
    source_file_path = tmp_path / "large.fit"
    source_file_path.write_bytes(b"more-than-budget")
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(3, 0)
    with pytest.raises(ValueError, match="byte budget"):
        staging.stage_source_copy(managed_media_paths, source_file_path, operation_stage_key=operation_stage_key, stage_budget_bytes=3)
    assert not (managed_media_paths.library_storage_root / operation_stage_key).exists()


@pytest.mark.parametrize("stage_budget_bytes", [3, 4])
def test_stage_copy_closes_consumed_stream_even_at_budget_failure(managed_media_paths, stage_budget_bytes):
    source_input_stream = io.BytesIO(b"abcd")
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(5, 0)
    staged_file_path = managed_media_paths.resolve_operation_stage_path(operation_stage_key)
    stage_stream_copy = partial(
        staging.stage_source_copy,
        managed_media_paths,
        source_input_stream,
        operation_stage_key=operation_stage_key,
        stage_budget_bytes=stage_budget_bytes,
    )
    if stage_budget_bytes < 4:
        with pytest.raises(ValueError, match="byte budget"):
            stage_stream_copy()
        assert not staged_file_path.exists()
    else:
        stage_stream_copy()
        assert staged_file_path.read_bytes() == b"abcd"
    assert source_input_stream.closed


def test_stage_writer_charges_multibyte_samples_by_bytes_and_bounds_relative_seeks(managed_media_paths):
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(6, 0)

    def write_word_samples(stage_output_stream: BinaryIO) -> None:
        """Check byte limits across a word write and a header correction.

        Args:
            stage_output_stream: Bounded writer accepting four bytes.
        """
        with memoryview(b"abcd").cast("H") as sample_word_view:
            assert len(sample_word_view) == 2
            assert stage_output_stream.write(sample_word_view) == 4
            assert stage_output_stream.seek(-2, os.SEEK_CUR) == 2
            with pytest.raises(ValueError, match="byte budget"):
                stage_output_stream.write(sample_word_view)
            assert stage_output_stream.write(b"ef") == 2
        with pytest.raises(ValueError, match="byte budget"):
            stage_output_stream.seek(-5, os.SEEK_END)
        with pytest.raises(ValueError, match="origin"):
            stage_output_stream.seek(0, 99)

    staged_media_file = staging.write_staged_file(managed_media_paths, operation_stage_key, write_word_samples, stage_budget_bytes=4)
    assert staged_media_file.staged_file_identity.media_size_bytes == 4
    assert managed_media_paths.resolve_operation_stage_path(operation_stage_key).read_bytes() == b"abef"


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
        operation_stage_key=f"{asset_stage_key}/frame.fits",
        stage_budget_bytes=100,
        stage_directory_identity=asset_directory_stage.stage_directory_identity,
    )
    media_file_identity = asset_file_stage.staged_file_identity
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
    assert not (managed_media_paths.library_storage_root / asset_file_stage.storage_relative_key).exists()
    assert not deletions.has_asset_directory_stage(managed_media_paths, asset_stage_key)


def test_converter_stage_writer_enforces_output_budget(managed_media_paths):
    storage_relative_key = managed_media_paths.allocate_operation_stage_key(14, 0)
    staged_media_file = staging.write_staged_file(
        managed_media_paths,
        storage_relative_key,
        lambda stage_output_stream: stage_output_stream.write(b"fits-output"),
        stage_budget_bytes=20,
    )
    assert staged_media_file.staged_file_identity.media_size_bytes == len(b"fits-output")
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


def test_stage_writer_preserves_replacement_after_failed_write(managed_media_paths):
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(14, 0)
    staged_file_path = managed_media_paths.library_storage_root / operation_stage_key

    def write_failing_output(stage_output_stream):
        """Replace the partial file before surfacing a converter failure.

        Args:
            stage_output_stream: Bounded stage writer under test.
        """
        stage_output_stream.write(b"payload")
        stage_output_stream.close()
        replacement_file_path = staged_file_path.with_suffix(".other")
        replacement_file_path.write_bytes(b"replacement")
        replacement_file_path.replace(staged_file_path)
        raise OSError("Conversion failed")

    with pytest.raises(OSError, match="Conversion failed"):
        staging.write_staged_file(managed_media_paths, operation_stage_key, write_failing_output, stage_budget_bytes=20)
    assert staged_file_path.read_bytes() == b"replacement"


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
        assert stage_output_stream.seek(0, os.SEEK_END) == 8
        with pytest.raises(ValueError, match="budget"):
            stage_output_stream.seek(9)

    staged_media_file = staging.write_staged_file(managed_media_paths, operation_stage_key, write_video_header, stage_budget_bytes=8)

    assert staged_media_file.staged_file_identity.media_size_bytes == 8
    assert (managed_media_paths.library_storage_root / operation_stage_key).read_bytes() == b"0001data"
