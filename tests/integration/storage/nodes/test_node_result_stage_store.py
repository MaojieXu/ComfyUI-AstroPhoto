"""Exercise staged-result allocation, publication, cleanup and ownership checks."""

from pathlib import Path
from unittest.mock import patch

import pytest

from astrophoto.storage.nodes.results import NodeResultStageStore


def test_result_stage_store_rejects_duplicate_result_port(tmp_path: Path) -> None:
    node_cache_directory = tmp_path / "cache" / "M31" / "Stretch #1"
    stage_directory_path = node_cache_directory / "temp" / "2"
    result_stage_store = NodeResultStageStore(node_cache_directory, stage_directory_path)
    first_output_path = result_stage_store.allocate_output_file_path("image", "first.fits")

    with pytest.raises(ValueError, match="Duplicate result port"):
        result_stage_store.allocate_output_file_path("image", "second.fits")

    assert result_stage_store.relative_file_keys_by_port == {"image": "first.fits"}
    assert first_output_path.parent.is_dir()
    assert not (stage_directory_path / "files" / "second.fits").exists()


def test_result_stage_store_measures_outputs_and_preserves_siblings(tmp_path: Path) -> None:
    node_cache_directory = tmp_path / "cache" / "M31" / "Stretch #1"
    stage_directory_path = node_cache_directory / "temp" / "2"
    result_stage_store = NodeResultStageStore(node_cache_directory, stage_directory_path)
    with pytest.raises(ValueError, match="No result ports"):
        result_stage_store.measure_staged_output_bytes()
    first_output_path = result_stage_store.allocate_output_file_path("image", "image.fits")
    first_output_path.write_bytes(b"1234")
    second_output_path = result_stage_store.allocate_output_file_path("table", "table.fits")
    with pytest.raises(ValueError, match="Missing result file"):
        result_stage_store.measure_staged_output_bytes()
    second_output_path.write_bytes(b"56")
    sibling_stage_path = node_cache_directory / "temp" / "3"
    sibling_stage_path.mkdir()
    sibling_file_path = sibling_stage_path / "keep.fits"
    sibling_file_path.write_bytes(b"keep")

    assert result_stage_store.measure_staged_output_bytes() == 6
    result_stage_store.remove_staged_outputs()
    assert not stage_directory_path.exists()
    assert sibling_file_path.read_bytes() == b"keep"


def test_result_stage_store_publishes_complete_output_directory(tmp_path: Path) -> None:
    node_cache_directory = tmp_path / "cache" / "M31" / "Stretch #1"
    stage_directory_path = node_cache_directory / "temp" / "4"
    result_stage_store = NodeResultStageStore(node_cache_directory, stage_directory_path)
    staged_output_path = result_stage_store.allocate_output_file_path("image", "image.fits")
    staged_output_path.write_bytes(b"pixels")
    destination_directory_path = node_cache_directory / "output" / "4"

    result_stage_store.publish_staged_outputs(destination_directory_path)

    published_file_path = destination_directory_path / "image.fits"
    assert published_file_path.read_bytes() == b"pixels"
    assert not (stage_directory_path / "files").exists()
    result_stage_store.remove_staged_outputs()
    assert not stage_directory_path.exists()
    assert not (node_cache_directory / "temp").exists()


def test_result_measurement_reuses_checked_file_metadata(tmp_path: Path) -> None:
    node_cache_directory = tmp_path / "owner"
    result_stage_store = NodeResultStageStore(node_cache_directory, node_cache_directory / "temp" / "4")
    staged_output_path = result_stage_store.allocate_output_file_path("image", "nested/image.fits")
    staged_output_path.mkdir()
    with pytest.raises(ValueError, match="Missing result file"):
        result_stage_store.measure_staged_output_bytes()
    staged_output_path.rmdir()
    staged_output_path.write_bytes(b"pixels")

    with patch.object(Path, "stat", autospec=True, side_effect=Path.stat) as path_stat_probe:
        assert result_stage_store.measure_staged_output_bytes() == 6
    assert [
        path_stat_call.kwargs.get("follow_symlinks", True)
        for path_stat_call in path_stat_probe.call_args_list
        if path_stat_call.args[0] == staged_output_path
    ] == [False]


def test_result_stage_rechecks_ancestors_after_allocation(tmp_path: Path) -> None:
    import _winapi

    node_cache_directory = tmp_path / "owner"
    result_stage_store = NodeResultStageStore(node_cache_directory, node_cache_directory / "temp" / "4")
    with pytest.raises(ValueError, match="Invalid filename"):
        result_stage_store.allocate_output_file_path("image", "../outside.fits")
    staged_output_path = result_stage_store.allocate_output_file_path("image", "nested/image.fits")
    staged_output_path.parent.rmdir()
    outside_directory_path = tmp_path / "outside"
    outside_directory_path.mkdir()
    outside_file_path = outside_directory_path / "image.fits"
    outside_file_path.write_bytes(b"outside")
    _winapi.CreateJunction(str(outside_directory_path), str(staged_output_path.parent))
    try:
        with pytest.raises(ValueError, match="Links"):
            result_stage_store.measure_staged_output_bytes()
        with pytest.raises(ValueError, match="Links"):
            result_stage_store.allocate_output_file_path("table", "nested/table.fits")
        assert outside_file_path.read_bytes() == b"outside"
    finally:
        if staged_output_path.parent.is_junction():
            staged_output_path.parent.rmdir()


def test_result_stage_store_rejects_foreign_destination(tmp_path: Path) -> None:
    node_cache_directory = tmp_path / "cache" / "owner"
    other_node_directory = tmp_path / "cache" / "other"
    stage_directory_path = node_cache_directory / "temp" / "5"
    result_stage_store = NodeResultStageStore(node_cache_directory, stage_directory_path)
    staged_output_path = result_stage_store.allocate_output_file_path("image", "image.fits")
    staged_output_path.write_bytes(b"pixels")
    foreign_destination_path = other_node_directory / "output" / "5"

    with pytest.raises(ValueError, match="outside"):
        result_stage_store.publish_staged_outputs(foreign_destination_path)
    assert staged_output_path.read_bytes() == b"pixels"
    assert not other_node_directory.exists()


def test_result_stage_store_rejects_foreign_stage_directory(tmp_path: Path) -> None:
    node_cache_directory = tmp_path / "cache" / "owner"
    other_node_directory = tmp_path / "cache" / "other"
    other_node_directory.mkdir(parents=True)
    foreign_stage_path = other_node_directory / "temp" / "6"

    with pytest.raises(ValueError, match="outside"):
        NodeResultStageStore(node_cache_directory, foreign_stage_path)


def test_result_stage_and_publication_refuse_node_root(tmp_path: Path) -> None:
    node_cache_directory = tmp_path / "owner"
    with pytest.raises(ValueError, match="outside"):
        NodeResultStageStore(node_cache_directory, node_cache_directory)
    result_stage_store = NodeResultStageStore(node_cache_directory, node_cache_directory / "temp" / "7")
    staged_output_path = result_stage_store.allocate_output_file_path("image", "nested/image.fits")
    staged_output_path.write_bytes(b"pixels")
    with pytest.raises(ValueError, match="outside"):
        result_stage_store.publish_staged_outputs(node_cache_directory)
    assert staged_output_path.read_bytes() == b"pixels"
