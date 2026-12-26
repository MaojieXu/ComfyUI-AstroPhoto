"""Verify local filesystem publication, replacement, and path safety."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock

import pytest

from astrophoto.core.filesystem import operations
from astrophoto.core.filesystem.paths import join_storage_key, resolve_checked_path


def test_create_and_replace_complete_files(tmp_path):
    atomic_target_path = tmp_path / "state"
    operations.write_atomic_bytes(atomic_target_path, b"original", should_replace_destination=False)
    with pytest.raises(FileExistsError):
        operations.write_atomic_bytes(atomic_target_path, b"conflict", should_replace_destination=False)
    assert atomic_target_path.read_bytes() == b"original"
    operations.write_atomic_bytes(atomic_target_path, b"replacement")
    assert atomic_target_path.read_bytes() == b"replacement"
    assert list(tmp_path.iterdir()) == [atomic_target_path]


@pytest.mark.parametrize("failed_operation_name", ["fsync", "replace"])
def test_failure_before_publication_preserves_original_and_cleans_stage(tmp_path, monkeypatch, failed_operation_name):
    publication_target_path = tmp_path / "state"
    publication_target_path.write_bytes(b"old")
    monkeypatch.setattr(os, failed_operation_name, Mock(side_effect=OSError("failed")))
    with pytest.raises(OSError, match="failed"):
        operations.write_atomic_bytes(publication_target_path, b"new")
    assert publication_target_path.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [publication_target_path]


def test_cleanup_failure_does_not_hide_publish_failure(tmp_path, monkeypatch):
    with monkeypatch.context() as filesystem_patch_context:
        filesystem_patch_context.setattr(os, "replace", Mock(side_effect=OSError("publish failed")))
        filesystem_patch_context.setattr(Path, "unlink", Mock(side_effect=PermissionError("cleanup failed")))
        with pytest.raises(OSError, match="publish failed") as captured_error_info:
            operations.write_atomic_bytes(tmp_path / "state", b"new")
    assert "cleanup failed" in captured_error_info.value.__notes__[0]


def test_concurrent_creation_has_single_winner(tmp_path):
    exclusive_target_path = tmp_path / "state.json"
    creation_sync_barrier = Barrier(2, timeout=10)

    def write_atomic_candidate(worker_attempt_index):
        """Attempt one exclusive JSON publication after all workers reach the barrier.

        Args:
            worker_attempt_index: Worker number used as the value of each candidate document.
        """
        creation_sync_barrier.wait()
        try:
            operations.write_atomic_json(
                exclusive_target_path,
                {"index": worker_attempt_index},
                should_replace_destination=False,
            )
        except FileExistsError:
            return None
        return worker_attempt_index

    with ThreadPoolExecutor(max_workers=2) as write_executor_pool:
        concurrent_write_results = list(write_executor_pool.map(write_atomic_candidate, (1, 2)))
    (winning_attempt_index,) = [
        write_attempt_result for write_attempt_result in concurrent_write_results if write_attempt_result is not None
    ]
    assert operations.read_json_document(exclusive_target_path) == {"index": winning_attempt_index}
    assert list(tmp_path.iterdir()) == [exclusive_target_path]


def test_directory_publication_never_replaces_existing_directory(tmp_path):
    source_directory_path, target_directory_path = tmp_path / "source", tmp_path / "target"
    source_directory_path.mkdir()
    operations.rename_without_replacement(source_directory_path, target_directory_path)
    assert target_directory_path.is_dir() and not source_directory_path.exists()
    source_directory_path.mkdir()
    with pytest.raises(FileExistsError):
        operations.rename_without_replacement(source_directory_path, target_directory_path)
    assert source_directory_path.is_dir()


def test_large_manifest_round_trips_with_caller_budget(tmp_path):
    manifest_file_path = tmp_path / "omitted.json"
    manifest_document_payload = {"names": [f"exposure-{i}.fit" for i in range(5000)]}
    operations.write_atomic_json(manifest_file_path, manifest_document_payload, maximum_document_bytes=128 * 1024)
    assert manifest_file_path.stat().st_size > 65536
    assert operations.read_json_document(manifest_file_path, maximum_document_bytes=128 * 1024) == manifest_document_payload


def test_join_and_write_do_not_create_parent_directories(tmp_path):
    joined_storage_file_path = join_storage_key(tmp_path, "new/frame.fit")
    assert joined_storage_file_path == tmp_path / "new" / "frame.fit"
    with pytest.raises(FileNotFoundError):
        operations.write_atomic_bytes(joined_storage_file_path, b"data")
    assert not joined_storage_file_path.parent.exists()


def test_reject_link_at_leaf_and_in_ancestors(tmp_path):
    storage_root_directory = tmp_path / "root"
    outside_directory_path = tmp_path / "outside"
    storage_root_directory.mkdir()
    outside_directory_path.mkdir()
    directory_symlink_path = storage_root_directory / "link"
    try:
        directory_symlink_path.symlink_to(outside_directory_path, target_is_directory=True)
    except OSError as symlink_creation_error:
        if getattr(symlink_creation_error, "winerror", None) == 1314:
            pytest.skip("Windows symlink privilege unavailable")
        raise
    with pytest.raises(ValueError):
        resolve_checked_path(directory_symlink_path)
    with pytest.raises(ValueError):
        join_storage_key(storage_root_directory, "link/missing")


def test_reject_junction_to_sibling(tmp_path):
    import _winapi

    storage_root_directory = tmp_path / "root"
    outside_directory_path = tmp_path / "outside"
    storage_root_directory.mkdir()
    outside_directory_path.mkdir()
    junction_link_path = storage_root_directory / "junction"
    _winapi.CreateJunction(str(outside_directory_path), str(junction_link_path))
    try:
        with pytest.raises(ValueError):
            resolve_checked_path(junction_link_path)
        with pytest.raises(ValueError):
            join_storage_key(storage_root_directory, "junction/frame.fit")
    finally:
        junction_link_path.rmdir()
