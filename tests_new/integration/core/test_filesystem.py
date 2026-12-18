import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock

import pytest

from astrophoto_new.core import files
from astrophoto_new.core.paths import checked_path, safe_join


def test_create_and_replace_complete_files(tmp_path):
    target = tmp_path / "state"
    files.write_bytes_atomic(target, b"original", replace=False)
    with pytest.raises(FileExistsError):
        files.write_bytes_atomic(target, b"conflict", replace=False)
    assert target.read_bytes() == b"original"
    files.write_bytes_atomic(target, b"replacement")
    assert target.read_bytes() == b"replacement"
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("step", ["fsync", "replace"])
def test_failure_before_publication_preserves_original_and_cleans_stage(tmp_path, monkeypatch, step):
    target = tmp_path / "state"
    target.write_bytes(b"old")
    monkeypatch.setattr(os, step, Mock(side_effect=OSError("failed")))
    with pytest.raises(OSError, match="failed"):
        files.write_bytes_atomic(target, b"new")
    assert target.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [target]


def test_cleanup_failure_does_not_hide_publish_failure(tmp_path, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", Mock(side_effect=OSError("publish failed")))
        patch.setattr(Path, "unlink", Mock(side_effect=PermissionError("cleanup failed")))
        with pytest.raises(OSError, match="publish failed") as caught:
            files.write_bytes_atomic(tmp_path / "state", b"new")
    assert "cleanup failed" in caught.value.__notes__[0]


def test_concurrent_creation_has_a_single_winner(tmp_path):
    target = tmp_path / "state.json"
    barrier = Barrier(2, timeout=10)

    def create(index):
        barrier.wait()
        try:
            files.write_json_atomic(target, {"index": index}, replace=False)
        except FileExistsError:
            return None
        return index

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(create, (1, 2)))
    (winner,) = [result for result in results if result is not None]
    assert files.read_json(target) == {"index": winner}
    assert list(tmp_path.iterdir()) == [target]


def test_directory_publication_never_replaces_existing_directory(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    files.rename_noreplace(source, target)
    assert target.is_dir() and not source.exists()
    source.mkdir()
    with pytest.raises(FileExistsError):
        files.rename_noreplace(source, target)
    assert source.is_dir()


def test_large_manifest_round_trips_with_caller_budget(tmp_path):
    target = tmp_path / "omitted.json"
    data = {"names": [f"exposure-{i}.fit" for i in range(5000)]}
    files.write_json_atomic(target, data, max_bytes=128 * 1024)
    assert target.stat().st_size > 65536
    assert files.read_json(target, max_bytes=128 * 1024) == data


def test_join_and_write_do_not_create_parent_directories(tmp_path):
    target = safe_join(tmp_path, "new/frame.fit")
    assert target == tmp_path / "new" / "frame.fit"
    with pytest.raises(FileNotFoundError):
        files.write_bytes_atomic(target, b"data")
    assert not target.parent.exists()


def test_reject_link_at_leaf_and_in_ancestors(tmp_path):
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    link = root / "link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows symlink privilege unavailable")
        raise
    with pytest.raises(ValueError):
        checked_path(link)
    with pytest.raises(ValueError):
        safe_join(root, "link/missing")


def test_reject_junction_to_sibling(tmp_path):
    import _winapi

    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    link = root / "junction"
    _winapi.CreateJunction(str(outside), str(link))
    try:
        with pytest.raises(ValueError):
            checked_path(link)
        with pytest.raises(ValueError):
            safe_join(root, "junction/frame.fit")
    finally:
        link.rmdir()
