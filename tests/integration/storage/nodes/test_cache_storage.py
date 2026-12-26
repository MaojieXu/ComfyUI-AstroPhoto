"""Exercise cache label mapping, directory ownership and link rejection."""

from pathlib import Path
from unittest.mock import patch

import pytest

from astrophoto.storage.nodes.cache import (
    decode_node_cache_label,
    encode_cache_label,
    inspect_cache_inventory,
    map_node_directories,
    remove_cache_tree,
)


@pytest.mark.parametrize(
    ("logical_cache_name", "expected_cache_label"),
    [
        ("AUX.fits", "%41UX.fits"),
        ("R/G:B", "R%2FG%3AB"),
        ("Ha #5%2F", "Ha #5%252F"),
        ("M31. ", "M31%2E%20"),
        ("\u730e\u6237\u5ea7", "\u730e\u6237\u5ea7"),
    ],
)
def test_cache_label_round_trip_preserves_embedded_suffixes_and_escapes(
    tmp_path: Path, logical_cache_name: str, expected_cache_label: str
) -> None:
    encoded_cache_label = encode_cache_label(logical_cache_name)
    assert encoded_cache_label == expected_cache_label
    assert decode_node_cache_label(tmp_path / f"{encoded_cache_label} #3.4") == logical_cache_name


def test_cache_inventory_decodes_canvas_and_node_names(tmp_path: Path) -> None:
    cache_root_path = tmp_path / "cache"
    canvas_directory_path = cache_root_path / "%43ON"
    node_directory_path = canvas_directory_path / "Stretch #2.1"
    node_directory_path.mkdir(parents=True)

    assert map_node_directories(canvas_directory_path) == {"2.1": node_directory_path}
    assert inspect_cache_inventory(cache_root_path) == {"CON": {"2.1": "Stretch"}}


def test_cache_inventory_rejects_duplicate_node_directories(tmp_path: Path) -> None:
    cache_root_path = tmp_path / "cache"
    canvas_directory_path = cache_root_path / "M31"
    first_node_directory = canvas_directory_path / "Stretch #1"
    second_node_directory = canvas_directory_path / "Crop #1"
    first_node_directory.mkdir(parents=True)
    second_node_directory.mkdir()

    with pytest.raises(ValueError, match="Ambiguous cache node identifier"):
        inspect_cache_inventory(cache_root_path)
    assert first_node_directory.is_dir()
    assert second_node_directory.is_dir()


def test_cache_removal_rejects_nested_junction_without_partial_deletion(tmp_path: Path) -> None:
    cache_root_path = tmp_path / "cache"
    canvas_directory_path = cache_root_path / "M31"
    canvas_directory_path.mkdir(parents=True)
    retained_file_path = canvas_directory_path / "retained.fits"
    retained_file_path.write_bytes(b"retain")
    outside_directory_path = tmp_path / "outside"
    outside_directory_path.mkdir()
    outside_file_path = outside_directory_path / "outside.fits"
    outside_file_path.write_bytes(b"outside")
    junction_directory_path = canvas_directory_path / "linked-node"
    import _winapi

    _winapi.CreateJunction(str(outside_directory_path), str(junction_directory_path))
    try:
        with pytest.raises(ValueError, match="Links and reparse points"):
            remove_cache_tree(cache_root_path, cache_root_path)
        assert retained_file_path.read_bytes() == b"retain"
        assert outside_file_path.read_bytes() == b"outside"
        assert junction_directory_path.is_junction()
    finally:
        if junction_directory_path.is_junction():
            junction_directory_path.rmdir()


def test_cache_removal_rejects_entry_outside_owned_root(tmp_path: Path) -> None:
    cache_root_path = tmp_path / "cache"
    foreign_directory_path = tmp_path / "foreign"
    cache_root_path.mkdir()
    foreign_directory_path.mkdir()
    foreign_file_path = foreign_directory_path / "keep.fits"
    foreign_file_path.write_bytes(b"keep")

    with pytest.raises(ValueError, match="outside"):
        remove_cache_tree(cache_root_path, foreign_directory_path)
    assert foreign_file_path.read_bytes() == b"keep"


def test_cache_removal_retains_files_when_directory_scan_fails(tmp_path: Path) -> None:
    cache_root_path = tmp_path / "cache"
    cache_root_path.mkdir()
    retained_file_path = cache_root_path / "frame.fits"
    retained_file_path.write_bytes(b"retain")

    with patch("os.scandir", side_effect=PermissionError("scan denied")), pytest.raises(PermissionError, match="scan denied"):
        remove_cache_tree(cache_root_path, cache_root_path)

    assert retained_file_path.read_bytes() == b"retain"
