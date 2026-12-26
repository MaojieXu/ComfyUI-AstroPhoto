"""Exercise disposable working-file publication, ownership and link boundaries."""

from pathlib import Path

import pytest

from astrophoto.storage.nodes.results import NodeWorkingFileStore


def test_working_store_publishes_and_removes_owned_file(tmp_path: Path) -> None:
    node_cache_directory = tmp_path / "cache" / "M31" / "Stretch #1"
    node_cache_directory.mkdir(parents=True)
    working_file_store = NodeWorkingFileStore(node_cache_directory)
    stage_file_path = working_file_store.allocate_working_stage_path(7)
    stage_file_path.write_bytes(b"converted")

    published_file_path = working_file_store.publish_working_file(stage_file_path, 11, "image")

    assert published_file_path == working_file_store.resolve_working_file_path(11, "image")
    assert published_file_path.read_bytes() == b"converted"
    assert not stage_file_path.exists()
    working_file_store.remove_working_file(11, "image")
    assert not published_file_path.exists()
    assert not (node_cache_directory / "working").exists()


def test_working_store_rejects_cross_node_stage_mutations(tmp_path: Path) -> None:
    cache_root_path = tmp_path / "cache"
    owner_node_directory = cache_root_path / "M31" / "Stretch #1"
    other_node_directory = cache_root_path / "M31" / "Crop #2"
    owner_working_store = NodeWorkingFileStore(owner_node_directory)
    other_working_store = NodeWorkingFileStore(other_node_directory)
    other_stage_file_path = other_working_store.allocate_working_stage_path(3)
    other_stage_file_path.write_bytes(b"other")

    with pytest.raises(ValueError, match="outside"):
        owner_working_store.remove_working_stage(other_stage_file_path)
    assert other_stage_file_path.read_bytes() == b"other"
    with pytest.raises(ValueError, match="outside"):
        owner_working_store.publish_working_file(other_stage_file_path, 1, "image")
    assert other_stage_file_path.read_bytes() == b"other"
    assert not (owner_node_directory / "working").exists()


def test_working_stage_cleanup_refuses_the_node_root(tmp_path: Path) -> None:
    owner_node_directory = tmp_path / "owner"
    owner_node_directory.mkdir()
    retained_file_path = owner_node_directory / "keep.fits"
    retained_file_path.write_bytes(b"keep")
    working_file_store = NodeWorkingFileStore(owner_node_directory)

    with pytest.raises(ValueError, match="outside"):
        working_file_store.remove_working_stage(owner_node_directory)
    assert retained_file_path.read_bytes() == b"keep"


def test_working_store_rejects_junction_working_target(tmp_path: Path) -> None:
    node_cache_directory = tmp_path / "cache" / "M31" / "Stretch #1"
    node_cache_directory.mkdir(parents=True)
    working_file_store = NodeWorkingFileStore(node_cache_directory)
    target_working_path = working_file_store.resolve_working_file_path(5, "image")
    target_working_path.parent.mkdir(parents=True)
    outside_directory_path = tmp_path / "outside"
    outside_directory_path.mkdir()
    outside_marker_path = outside_directory_path / "keep.fits"
    outside_marker_path.write_bytes(b"keep")
    import _winapi

    _winapi.CreateJunction(str(outside_directory_path), str(target_working_path))
    try:
        with pytest.raises(ValueError, match="Links"):
            working_file_store.remove_working_file(5, "image")
        assert outside_marker_path.read_bytes() == b"keep"
        assert target_working_path.is_junction()
    finally:
        if target_working_path.is_junction():
            target_working_path.rmdir()
