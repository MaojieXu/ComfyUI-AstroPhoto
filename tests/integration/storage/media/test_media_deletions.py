"""Verify staged media deletion, restoration, and cleanup safeguards."""

import pytest
from tests.support.media import create_test_asset_directory

from astrophoto.storage.media import deletions, reading


def test_preallocated_asset_removal_stage_restores_complete_directory(managed_media_paths):

    asset_directory_path = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    (asset_directory_path / "001.fits").write_bytes(b"frame")
    expected_file_entry_map = dict(reading.list_asset_entries(managed_media_paths, "sequence", "Ha"))
    removal_stage_key = managed_media_paths.allocate_removal_stage_key(44)

    asset_removal_record = deletions.stage_asset_removal(
        managed_media_paths,
        "sequence",
        "Ha",
        44,
        expected_file_entry_map,
        requested_stage_key=removal_stage_key,
    )
    assert asset_removal_record.removal_stage_key == removal_stage_key
    assert deletions.has_asset_directory_stage(managed_media_paths, removal_stage_key)
    assert reading.inspect_asset_entries(managed_media_paths, "sequence", "Ha") is None
    assert (
        deletions.recover_asset_removal(
            managed_media_paths,
            removal_stage_key,
            "sequence",
            "Ha",
            expected_file_entry_map,
            should_restore_directory=True,
        )
        == 0
    )
    assert not deletions.has_asset_directory_stage(managed_media_paths, removal_stage_key)
    assert dict(reading.list_asset_entries(managed_media_paths, "sequence", "Ha")) == expected_file_entry_map


def test_interrupted_asset_cleanup_removes_verified_remaining_subset(managed_media_paths):

    asset_directory_path = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    (asset_directory_path / "001.fits").write_bytes(b"first-frame")
    (asset_directory_path / "002.fits").write_bytes(b"second-frame")
    expected_file_entry_map = dict(reading.list_asset_entries(managed_media_paths, "sequence", "Ha"))
    removal_stage_key = managed_media_paths.allocate_removal_stage_key(45)
    deletions.stage_asset_removal(
        managed_media_paths,
        "sequence",
        "Ha",
        45,
        expected_file_entry_map,
        requested_stage_key=removal_stage_key,
    )
    staged_directory_path = managed_media_paths.library_storage_root / removal_stage_key
    (staged_directory_path / "001.fits").unlink()

    removed_media_bytes = deletions.recover_asset_removal(
        managed_media_paths,
        removal_stage_key,
        "sequence",
        "Ha",
        expected_file_entry_map,
        should_restore_directory=False,
    )
    assert removed_media_bytes == expected_file_entry_map["002.fits"].media_size_bytes
    assert not deletions.has_asset_directory_stage(managed_media_paths, removal_stage_key)
    assert reading.inspect_asset_entries(managed_media_paths, "sequence", "Ha") is None


def test_interrupted_asset_restore_rejects_partial_stage(managed_media_paths):

    asset_directory_path = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    (asset_directory_path / "001.fits").write_bytes(b"first-frame")
    (asset_directory_path / "002.fits").write_bytes(b"second-frame")
    expected_file_entry_map = dict(reading.list_asset_entries(managed_media_paths, "sequence", "Ha"))
    removal_stage_key = managed_media_paths.allocate_removal_stage_key(46)
    deletions.stage_asset_removal(
        managed_media_paths,
        "sequence",
        "Ha",
        46,
        expected_file_entry_map,
        requested_stage_key=removal_stage_key,
    )
    staged_directory_path = managed_media_paths.library_storage_root / removal_stage_key
    (staged_directory_path / "001.fits").unlink()

    with pytest.raises(ValueError, match="contents changed"):
        deletions.recover_asset_removal(
            managed_media_paths,
            removal_stage_key,
            "sequence",
            "Ha",
            expected_file_entry_map,
            should_restore_directory=True,
        )
    assert deletions.has_asset_directory_stage(managed_media_paths, removal_stage_key)
    assert reading.inspect_asset_entries(managed_media_paths, "sequence", "Ha") is None


def test_interrupted_asset_cleanup_rejects_unknown_entry(managed_media_paths):

    asset_directory_path = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    (asset_directory_path / "001.fits").write_bytes(b"frame")
    expected_file_entry_map = dict(reading.list_asset_entries(managed_media_paths, "sequence", "Ha"))
    removal_stage_key = managed_media_paths.allocate_removal_stage_key(47)
    deletions.stage_asset_removal(
        managed_media_paths,
        "sequence",
        "Ha",
        47,
        expected_file_entry_map,
        requested_stage_key=removal_stage_key,
    )
    staged_directory_path = managed_media_paths.library_storage_root / removal_stage_key
    unknown_file_path = staged_directory_path / "unknown.txt"
    unknown_file_path.write_bytes(b"unknown")

    with pytest.raises(ValueError, match="Asset cleanup manifest changed"):
        deletions.recover_asset_removal(
            managed_media_paths,
            removal_stage_key,
            "sequence",
            "Ha",
            expected_file_entry_map,
            should_restore_directory=False,
        )
    assert (staged_directory_path / "001.fits").exists()
    assert unknown_file_path.read_bytes() == b"unknown"
    assert deletions.has_asset_directory_stage(managed_media_paths, removal_stage_key)


def test_interrupted_asset_restore_rejects_replaced_staged_file(managed_media_paths):

    asset_directory_path = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    (asset_directory_path / "001.fits").write_bytes(b"frame")
    expected_file_entry_map = dict(reading.list_asset_entries(managed_media_paths, "sequence", "Ha"))
    removal_stage_key = managed_media_paths.allocate_removal_stage_key(48)
    deletions.stage_asset_removal(
        managed_media_paths,
        "sequence",
        "Ha",
        48,
        expected_file_entry_map,
        requested_stage_key=removal_stage_key,
    )
    staged_directory_path = managed_media_paths.library_storage_root / removal_stage_key
    staged_file_path = staged_directory_path / "001.fits"
    replacement_file_path = staged_directory_path / "replacement.tmp"
    replacement_file_path.write_bytes(b"replacement-payload")
    replacement_file_path.replace(staged_file_path)

    with pytest.raises(ValueError, match="contents changed"):
        deletions.recover_asset_removal(
            managed_media_paths,
            removal_stage_key,
            "sequence",
            "Ha",
            expected_file_entry_map,
            should_restore_directory=True,
        )
    with pytest.raises(ValueError, match="Asset cleanup manifest changed"):
        deletions.recover_asset_removal(
            managed_media_paths,
            removal_stage_key,
            "sequence",
            "Ha",
            expected_file_entry_map,
            should_restore_directory=False,
        )
    assert staged_file_path.read_bytes() == b"replacement-payload"
    assert deletions.has_asset_directory_stage(managed_media_paths, removal_stage_key)
    assert reading.inspect_asset_entries(managed_media_paths, "sequence", "Ha") is None


def test_staged_file_deletion_restores_or_removes_same_file(managed_media_paths):

    create_test_asset_directory(managed_media_paths, "image", "M42")
    original_file_path = managed_media_paths.resolve_asset_directory("image", "M42") / "M42.fits"
    original_file_path.write_bytes(b"same-owned-file")
    media_file_key = managed_media_paths.build_asset_relative_key("image", "M42", "M42.fits")
    original_file_identity = reading.read_managed_file_identity(managed_media_paths, media_file_key)

    file_deletion_record = deletions.stage_file_deletion(
        managed_media_paths,
        media_file_key,
        7,
        original_file_identity,
    )
    assert not original_file_path.exists()
    assert deletions.has_staged_file(
        managed_media_paths,
        file_deletion_record.deletion_stage_key,
    )
    deletions.restore_staged_file(
        managed_media_paths,
        file_deletion_record.deletion_stage_key,
        media_file_key,
        original_file_identity,
    )
    assert reading.read_managed_file_identity(managed_media_paths, media_file_key) == original_file_identity

    next_deletion_record = deletions.stage_file_deletion(
        managed_media_paths,
        media_file_key,
        8,
        original_file_identity,
    )
    assert (
        deletions.remove_staged_file(
            managed_media_paths,
            next_deletion_record.deletion_stage_key,
            media_file_key,
            original_file_identity,
        )
        == original_file_identity.media_size_bytes
    )
    assert not original_file_path.exists()
    assert not managed_media_paths.resolve_asset_directory("image", "M42").exists()


def test_preallocated_file_deletion_stage_restores_after_interruption(managed_media_paths):

    create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    original_file_path = managed_media_paths.resolve_asset_directory("sequence", "Ha") / "001.fits"
    original_file_path.write_bytes(b"frame")
    media_file_key = managed_media_paths.build_asset_relative_key("sequence", "Ha", "001.fits")
    original_file_identity = reading.read_managed_file_identity(managed_media_paths, media_file_key)
    deletion_stage_key = managed_media_paths.allocate_operation_stage_key(46, 0)

    file_deletion_record = deletions.stage_file_deletion(
        managed_media_paths,
        media_file_key,
        46,
        original_file_identity,
        requested_stage_key=deletion_stage_key,
    )
    assert file_deletion_record.deletion_stage_key == deletion_stage_key
    assert deletions.has_staged_file(managed_media_paths, deletion_stage_key)
    deletions.restore_staged_file(
        managed_media_paths,
        deletion_stage_key,
        media_file_key,
        original_file_identity,
    )
    assert not deletions.has_staged_file(managed_media_paths, deletion_stage_key)
    assert reading.read_managed_file_identity(managed_media_paths, media_file_key) == original_file_identity


def test_staged_file_restore_refuses_replacing_new_file(managed_media_paths):

    create_test_asset_directory(managed_media_paths, "image", "M42")
    original_file_path = managed_media_paths.resolve_asset_directory("image", "M42") / "M42.fits"
    original_file_path.write_bytes(b"original")
    media_file_key = managed_media_paths.build_asset_relative_key("image", "M42", "M42.fits")
    original_file_identity = reading.read_managed_file_identity(managed_media_paths, media_file_key)
    file_deletion_record = deletions.stage_file_deletion(
        managed_media_paths,
        media_file_key,
        9,
        original_file_identity,
    )
    original_file_path.write_bytes(b"new-owner")
    with pytest.raises(FileExistsError):
        deletions.restore_staged_file(
            managed_media_paths,
            file_deletion_record.deletion_stage_key,
            media_file_key,
            original_file_identity,
        )
    assert original_file_path.read_bytes() == b"new-owner"
    assert deletions.has_staged_file(
        managed_media_paths,
        file_deletion_record.deletion_stage_key,
    )


def test_file_deletion_retry_rejects_replacement_after_sharing_violation(managed_media_paths, monkeypatch):

    asset_directory_path = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    original_file_path = asset_directory_path / "001.fits"
    original_file_path.write_bytes(b"original")
    replacement_file_path = asset_directory_path / "replacement.fits"
    replacement_file_path.write_bytes(b"new file")
    media_file_key = managed_media_paths.build_asset_relative_key(
        "sequence",
        "Ha",
        original_file_path.name,
    )
    original_file_identity = reading.read_managed_file_identity(managed_media_paths, media_file_key)
    deletion_stage_key = managed_media_paths.allocate_operation_stage_key(47, 0)
    guarded_file_rename = deletions.rename_without_replacement
    rename_attempt_count = 0

    def replace_source_once(source_file_path, staged_file_path):
        """Replace the source before raising one sharing violation.

        Args:
            source_file_path: Source path requested by the guarded rename.
            staged_file_path: Destination path requested by the guarded rename.
        """
        nonlocal rename_attempt_count
        rename_attempt_count += 1
        if rename_attempt_count == 1:
            replacement_file_path.replace(source_file_path)
            sharing_failure_error = PermissionError("Sharing violation")
            sharing_failure_error.winerror = 32
            raise sharing_failure_error
        guarded_file_rename(source_file_path, staged_file_path)

    monkeypatch.setattr(deletions, "rename_without_replacement", replace_source_once)
    with pytest.raises(ValueError, match="identity changed before delete"):
        deletions.stage_file_deletion(
            managed_media_paths,
            media_file_key,
            47,
            original_file_identity,
            requested_stage_key=deletion_stage_key,
        )
    assert rename_attempt_count == 1
    assert original_file_path.read_bytes() == b"new file"
    assert not (managed_media_paths.library_storage_root / deletion_stage_key).exists()


def test_file_deletion_rejects_replacement_during_rename(managed_media_paths, monkeypatch):

    asset_directory_path = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    original_file_path = asset_directory_path / "001.fits"
    original_file_path.write_bytes(b"original")
    replacement_file_path = asset_directory_path / "replacement.fits"
    replacement_file_path.write_bytes(b"new file")
    media_file_key = managed_media_paths.build_asset_relative_key(
        "sequence",
        "Ha",
        original_file_path.name,
    )
    original_file_identity = reading.read_managed_file_identity(managed_media_paths, media_file_key)
    deletion_stage_key = managed_media_paths.allocate_operation_stage_key(48, 0)
    guarded_file_rename = deletions.rename_without_replacement

    def replace_before_rename(source_file_path, staged_file_path):
        """Replace the source before forwarding the requested guarded rename.

        Args:
            source_file_path: Source path requested by the guarded rename.
            staged_file_path: Destination path requested by the guarded rename.
        """
        replacement_file_path.replace(source_file_path)
        guarded_file_rename(source_file_path, staged_file_path)

    monkeypatch.setattr(deletions, "rename_without_replacement", replace_before_rename)
    with pytest.raises(ValueError, match="Staged file identity changed"):
        deletions.stage_file_deletion(
            managed_media_paths,
            media_file_key,
            48,
            original_file_identity,
            requested_stage_key=deletion_stage_key,
        )
    staged_file_path = managed_media_paths.library_storage_root / deletion_stage_key
    assert staged_file_path.read_bytes() == b"new file"
    assert not original_file_path.exists()
    with pytest.raises(ValueError, match="Staged file identity changed"):
        deletions.remove_staged_file(
            managed_media_paths,
            deletion_stage_key,
            media_file_key,
            original_file_identity,
        )
    assert staged_file_path.read_bytes() == b"new file"


def test_asset_purge_rejects_replaced_directory_even_with_original_file(managed_media_paths):
    asset_directory_path = create_test_asset_directory(managed_media_paths, "sequence", "Ha")
    (asset_directory_path / "001.fits").write_bytes(b"original")
    expected_file_entry_map = dict(reading.list_asset_entries(managed_media_paths, "sequence", "Ha"))
    asset_removal_record = deletions.stage_asset_removal(managed_media_paths, "sequence", "Ha", 81, expected_file_entry_map)
    staged_directory_path = managed_media_paths.library_storage_root / asset_removal_record.removal_stage_key
    original_directory_path = staged_directory_path.rename(staged_directory_path.with_name("displaced"))
    staged_directory_path.mkdir()
    (original_directory_path / "001.fits").rename(staged_directory_path / "001.fits")

    with pytest.raises(ValueError, match="directory identity changed"):
        deletions.remove_staged_asset(managed_media_paths, asset_removal_record)

    assert original_directory_path.is_dir()
    assert (staged_directory_path / "001.fits").read_bytes() == b"original"
