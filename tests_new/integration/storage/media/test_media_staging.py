import pytest

from astrophoto_new.storage.media import deletions, publication, staging


def test_discard_staged_removes_only_the_original_verified_candidate(media_files, tmp_path):
    source = tmp_path / "input.fit"
    source.write_bytes(b"candidate")
    stage_key = media_files.new_operation_stage_key(22, 0)
    staged = staging.stage_copy(media_files, source, stage_key=stage_key, max_bytes=100)
    staging.discard_staged(media_files, staged)
    assert not (media_files.layout.root / stage_key).exists()

    replacement = staging.stage_copy(media_files, source, stage_key=media_files.new_operation_stage_key(22, 1), max_bytes=100)
    staged_path = media_files.layout.root / replacement.relative_key
    source.write_bytes(b"different")
    source.replace(staged_path)
    with pytest.raises(ValueError, match="identity changed"):
        staging.discard_staged(media_files, replacement)
    assert staged_path.read_bytes() == b"different"


def test_stage_copy_enforces_budget_and_cleans_its_partial_file(media_files, tmp_path):
    source = tmp_path / "large.fit"
    source.write_bytes(b"more-than-budget")
    stage_key = media_files.new_operation_stage_key(3, 0)
    with pytest.raises(ValueError, match="byte budget"):
        staging.stage_copy(media_files, source, stage_key=stage_key, max_bytes=3)
    assert not (media_files.layout.root / stage_key).exists()


def test_interrupted_import_stages_can_be_discarded_by_verified_identity(media_files, tmp_path):
    source = tmp_path / "frame.fit"
    source.write_bytes(b"frame-data")
    operation_file_key = media_files.new_operation_stage_key(61, 0)
    staged_file = staging.stage_copy(media_files, source, stage_key=operation_file_key, max_bytes=100)
    staging.discard_staged(media_files, staged_file)
    assert not deletions.staged_file_exists(media_files, operation_file_key)

    asset_stage_key = media_files.new_asset_stage_key(62, 0)
    asset_stage = publication.create_asset_stage(media_files, 62, 0, "sequence", "Ha", stage_key=asset_stage_key)
    asset_stage_path = media_files.layout.root / asset_stage_key
    asset_file_stage = staging.stage_copy(
        media_files,
        source,
        stage_key=media_files.new_operation_stage_key(62, 0),
        max_bytes=100,
    )
    asset_stage = publication.add_staged_file(media_files, asset_stage, asset_file_stage, "frame.fits")
    identity = dict(asset_stage.entries)["frame.fits"]
    assert (
        publication.discard_interrupted_asset_stage(
            media_files,
            asset_stage_key,
            {"frame.fits": identity},
            directory_identity=asset_stage.directory_identity,
        )
        == identity.size_bytes
    )
    assert not asset_stage_path.exists()
    assert not deletions.staged_file_exists(media_files, asset_file_stage.relative_key)
    assert not deletions.asset_directory_stage_exists(media_files, asset_stage_key)


def test_converter_stage_writer_enforces_output_budget(media_files):
    key = media_files.new_operation_stage_key(14, 0)
    staged = staging.write_stage(media_files, key, lambda output: output.write(b"fits-output"), max_bytes=20)
    assert staged.size_bytes == len(b"fits-output")
    assert (media_files.layout.root / key).read_bytes() == b"fits-output"

    other = media_files.new_operation_stage_key(14, 1)

    def too_large(output):
        output.write(b"over")
        output.write(b"budget")

    with pytest.raises(ValueError, match="budget"):
        staging.write_stage(media_files, other, too_large, max_bytes=5)
    assert not (media_files.layout.root / other).exists()


def test_staging_rejects_truncated_output_and_removes_partial(media_files):
    key = media_files.new_operation_stage_key(14, 0)

    def truncated(output):
        output.write(b"payload")
        output.truncate(3)

    with pytest.raises(OSError, match="Stage length"):
        staging.write_stage(media_files, key, truncated, max_bytes=20)
    assert not (media_files.layout.root / key).exists()


def test_stage_copy_preserves_replacement_after_failed_write(media_files):
    key = media_files.new_operation_stage_key(14, 0)
    path = media_files.layout.root / key

    def fail(output):
        output.write(b"payload")
        output.close()
        other = path.with_suffix(".other")
        other.write_bytes(b"replacement")
        other.replace(path)
        raise OSError("Conversion failed")

    with pytest.raises(OSError, match="Conversion failed"):
        staging.write_stage(media_files, key, fail, max_bytes=20)
    assert path.read_bytes() == b"replacement"
