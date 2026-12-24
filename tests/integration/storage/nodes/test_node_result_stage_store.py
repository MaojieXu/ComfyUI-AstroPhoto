"""Exercise staged-result allocation, publication, cleanup and ownership checks."""

from pathlib import Path

import pytest

from astrophoto.storage.nodes.results import NodeResultStageStore


def test_result_stage_store_rejects_duplicate_result_port(tmp_path: Path) -> None:
    node_cache_directory = tmp_path / "cache" / "M31" / "Stretch #1"
    stage_directory_path = node_cache_directory / "temp" / "2"
    result_stage_store = NodeResultStageStore(node_cache_directory, stage_directory_path)
    first_output_path = result_stage_store.allocate_output_file_path("image", "first.fits")

    with pytest.raises(ValueError, match="Duplicate result port"):
        result_stage_store.allocate_output_file_path("image", "second.fits")

    assert result_stage_store.port_relative_file_keys == {"image": "first.fits"}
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
