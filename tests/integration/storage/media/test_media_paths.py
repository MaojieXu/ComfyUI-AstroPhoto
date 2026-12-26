"""Exercise media paths in an isolated library."""

import numpy
import pytest
from tests.support.media import create_test_asset_directory, remove_fixture_image

from astrophoto.storage.media import reading, staging


def test_asset_paths_follow_storage_contract(managed_media_paths):
    assert managed_media_paths.resolve_asset_directory("image", "M42") == managed_media_paths.library_storage_root / "storage/images/M42"
    with pytest.raises(ValueError):
        managed_media_paths.resolve_asset_directory("image", "../escape")


def test_inspect_asset_entries_distinguishes_missing_directory_from_missing_parent(managed_media_paths):
    existing_asset_dir = create_test_asset_directory(managed_media_paths, "image", "Present")
    staging.write_image_directory(existing_asset_dir / "001.zarr", numpy.ones((2, 2), dtype=numpy.uint16), None)
    assert [stored_file_name for stored_file_name, _ in reading.inspect_asset_entries(managed_media_paths, "image", "Present")] == [
        "001.zarr"
    ]

    remove_fixture_image(existing_asset_dir / "001.zarr")
    existing_asset_dir.rmdir()
    # The parent still exists, so only the missing Asset directory is confirmed.
    assert reading.inspect_asset_entries(managed_media_paths, "image", "Present") is None

    with pytest.raises(NotADirectoryError):
        reading.inspect_asset_entries(managed_media_paths, "sequence", "MissingParent")


def test_managed_key_validation_rejects_other_storage_roots(managed_media_paths):
    with pytest.raises(ValueError):
        reading.read_managed_file_identity(managed_media_paths, "database/postgres/PG_VERSION")
    with pytest.raises(ValueError):
        reading.read_managed_file_identity(managed_media_paths, "storage/images/../escape/file.zarr")


def test_stage_paths_distinguish_single_items_from_private_asset_directories(managed_media_paths):
    maximum_operation_id = 2**53 - 1
    operation_stage_key = managed_media_paths.allocate_operation_stage_key(maximum_operation_id, 0)
    asset_stage_key = managed_media_paths.allocate_asset_stage_key(maximum_operation_id, 1)
    removal_stage_key = managed_media_paths.allocate_removal_stage_key(maximum_operation_id)
    operation_parent_path = managed_media_paths.library_storage_root / "runtime/staging/operations/9007199254740991"
    operation_file_path, needs_stage_parent = managed_media_paths.resolve_stage_destination(operation_stage_key)
    assert operation_file_path.parent == operation_parent_path
    assert operation_file_path.name.startswith("0-") and operation_file_path.suffix == ".part"
    assert needs_stage_parent
    staged_frame_path, needs_stage_parent = managed_media_paths.resolve_stage_destination(f"{asset_stage_key}/001.zarr")
    assert staged_frame_path.parent == managed_media_paths.resolve_asset_stage_path(asset_stage_key)
    assert staged_frame_path.parent.parent == operation_parent_path
    assert not needs_stage_parent
    assert managed_media_paths.resolve_asset_stage_path(removal_stage_key).parent == operation_parent_path
    with pytest.raises(ValueError):
        managed_media_paths.resolve_stage_destination(f"{removal_stage_key}/001.zarr")
    assert not operation_parent_path.exists()
