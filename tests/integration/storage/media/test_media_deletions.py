import pytest

from astrophoto.storage.media import deletions, directories, reading


def test_preallocated_asset_removal_stage_can_recover_after_interruption(media_files):
    directory = directories.create_asset_directory(media_files, "sequence", "Ha")
    (directory / "001.fits").write_bytes(b"frame")
    expected = dict(reading.list_asset_entries(media_files, "sequence", "Ha"))
    stage_key = media_files.new_asset_removal_stage_key(44)

    removal = deletions.stage_asset_removal(media_files, "sequence", "Ha", 44, expected, staged_key=stage_key)
    assert removal.staged_key == stage_key
    assert deletions.asset_directory_stage_exists(media_files, stage_key)
    assert reading.inspect_asset_entries(media_files, "sequence", "Ha") is None
    assert deletions.recover_asset_removal(media_files, stage_key, "sequence", "Ha", expected, restore=True) == 0
    assert not deletions.asset_directory_stage_exists(media_files, stage_key)
    assert dict(reading.list_asset_entries(media_files, "sequence", "Ha")) == expected

    stage_key = media_files.new_asset_removal_stage_key(45)
    deletions.stage_asset_removal(media_files, "sequence", "Ha", 45, expected, staged_key=stage_key)
    assert deletions.asset_directory_stage_exists(media_files, stage_key)
    assert deletions.recover_asset_removal(media_files, stage_key, "sequence", "Ha", expected, restore=False) == len(b"frame")
    assert not deletions.asset_directory_stage_exists(media_files, stage_key)
    assert reading.inspect_asset_entries(media_files, "sequence", "Ha") is None


def test_delete_stage_can_restore_or_purge_only_the_same_file(media_files):
    directories.create_asset_directory(media_files, "image", "M42")
    original = media_files.asset_directory("image", "M42") / "M42.fits"
    original.write_bytes(b"same-owned-file")
    key = media_files.asset_relative_key("image", "M42", "M42.fits")
    identity = reading.inspect(media_files, key)

    deletion = deletions.stage_delete(media_files, key, 7, identity)
    assert not original.exists()
    assert deletions.staged_file_exists(media_files, deletion.staged_key)
    deletions.restore_delete(media_files, deletion)
    assert reading.inspect(media_files, key) == identity

    deletion = deletions.stage_delete(media_files, key, 8, identity)
    assert deletions.purge_delete(media_files, deletion) == identity.size_bytes
    assert not original.exists()
    assert not media_files.asset_directory("image", "M42").exists()


def test_preallocated_file_delete_stage_can_recover_after_interruption(media_files):
    directories.create_asset_directory(media_files, "sequence", "Ha")
    original = media_files.asset_directory("sequence", "Ha") / "001.fits"
    original.write_bytes(b"frame")
    key = media_files.asset_relative_key("sequence", "Ha", "001.fits")
    identity = reading.inspect(media_files, key)
    stage_key = media_files.new_operation_stage_key(46, 0)

    deletion = deletions.stage_delete(media_files, key, 46, identity, staged_key=stage_key)
    assert deletion.staged_key == stage_key
    assert deletions.staged_file_exists(media_files, stage_key)
    assert deletions.recover_file_deletion(media_files, stage_key, key, identity, restore=True) == 0
    assert not deletions.staged_file_exists(media_files, stage_key)


def test_restore_refuses_to_replace_a_new_file(media_files):
    directories.create_asset_directory(media_files, "image", "M42")
    original = media_files.asset_directory("image", "M42") / "M42.fits"
    original.write_bytes(b"original")
    key = media_files.asset_relative_key("image", "M42", "M42.fits")
    deletion = deletions.stage_delete(media_files, key, 9, reading.inspect(media_files, key))
    original.write_bytes(b"new-owner")
    with pytest.raises(FileExistsError):
        deletions.restore_delete(media_files, deletion)
    assert original.read_bytes() == b"new-owner"


def test_delete_retry_does_not_move_a_replacement_after_sharing_violation(media_files, monkeypatch):
    directory = directories.create_asset_directory(media_files, "sequence", "Ha")
    original = directory / "001.fits"
    original.write_bytes(b"original")
    replacement = directory / "replacement.fits"
    replacement.write_bytes(b"new file")
    key = media_files.asset_relative_key("sequence", "Ha", original.name)
    expected = reading.inspect(media_files, key)
    stage_key = media_files.new_operation_stage_key(47, 0)
    rename = deletions.rename_without_replacement
    attempts = 0

    def fail_once(source, destination):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            replacement.replace(source)
            error = PermissionError("Sharing violation")
            error.winerror = 32
            raise error
        rename(source, destination)

    monkeypatch.setattr(deletions, "rename_without_replacement", fail_once)
    with pytest.raises(ValueError, match="identity changed before delete"):
        deletions.stage_delete(media_files, key, 47, expected, staged_key=stage_key)
    assert attempts == 1
    assert original.read_bytes() == b"new file"
    assert not (media_files.layout.root / stage_key).exists()


def test_delete_rejects_a_replacement_moved_after_the_last_identity_check(media_files, monkeypatch):
    directory = directories.create_asset_directory(media_files, "sequence", "Ha")
    original = directory / "001.fits"
    original.write_bytes(b"original")
    replacement = directory / "replacement.fits"
    replacement.write_bytes(b"new file")
    key = media_files.asset_relative_key("sequence", "Ha", original.name)
    expected = reading.inspect(media_files, key)
    stage_key = media_files.new_operation_stage_key(48, 0)
    rename = deletions.rename_without_replacement

    def replace_then_move(source, destination):
        replacement.replace(source)
        rename(source, destination)

    monkeypatch.setattr(deletions, "rename_without_replacement", replace_then_move)
    with pytest.raises(ValueError, match="Staged file identity changed"):
        deletions.stage_delete(media_files, key, 48, expected, staged_key=stage_key)
    with pytest.raises(ValueError, match="Staged file identity changed"):
        deletions.recover_file_deletion(media_files, stage_key, key, expected, restore=False)
    assert (media_files.layout.root / stage_key).read_bytes() == b"new file"
    assert not original.exists()
