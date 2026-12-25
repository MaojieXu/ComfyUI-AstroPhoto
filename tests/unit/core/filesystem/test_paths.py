"""Check accepted local paths and reject unsafe filesystem targets."""

from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as hypothesis_strategies_module

from astrophoto.core.filesystem.paths import (
    join_storage_key,
    validate_storage_filename,
    validate_storage_path,
)


@settings(derandomize=True, max_examples=40)
@given(
    hypothesis_strategies_module.text(alphabet="abcABC012_-. ", max_size=36),
    hypothesis_strategies_module.sampled_from(list('<>:"/\\|?*\0\n')),
)
def test_storage_filename_rejects_unsafe_embedded_characters(generated_name_stem, unsafe_character_text):
    """Prevent separator or stream injection without blocking portable labels."""
    candidate_storage_filename = f"frame_{generated_name_stem}.fits"
    assert validate_storage_filename(candidate_storage_filename) == candidate_storage_filename

    with pytest.raises(ValueError):
        validate_storage_filename(f"frame_{generated_name_stem}{unsafe_character_text}.fits")


@pytest.mark.parametrize(
    "portable_storage_filename",
    ["NGC 7000.fit", "北美星云_R.fit", "COM10.fit", ".metadata"],
)
def test_validate_storage_filename_accepts_portable_names(
    portable_storage_filename,
):
    assert validate_storage_filename(portable_storage_filename) == portable_storage_filename


@pytest.mark.parametrize(
    "invalid_storage_filename",
    [
        "NUL.fit",
        "con",
        "COM1.FITS",
        "LPT9",
        "aux.txt",
        "",
        ".",
        "..",
        "a.",
        "a ",
        "a:b",
        "a/b",
        "a\\b",
        "a\0",
    ],
)
def test_validate_storage_filename_rejects_invalid_components(
    invalid_storage_filename,
):
    with pytest.raises(ValueError):
        validate_storage_filename(invalid_storage_filename)


@pytest.mark.parametrize(
    "invalid_storage_path_value",
    [
        "local/frame",
        "//server/share/file",
        r"\\?\C:\image",
        r"\\server\share\file",
        r"1:\frame.fit",
        r"?:\frame.fit",
        r"Å:\frame.fit",
        r"C:frame.fit",
    ],
)
def test_storage_path_rejects_relative_roots_and_non_drive_prefixes(
    invalid_storage_path_value,
):
    with pytest.raises(ValueError):
        validate_storage_path(invalid_storage_path_value)


def test_storage_filename_rejects_last_control_character_but_accepts_internal_space():
    with pytest.raises(ValueError):
        validate_storage_filename("a\x1fb.fit")
    assert validate_storage_filename("a b.fit") == "a b.fit"


def test_validate_storage_path_checks_every_component(tmp_path):
    target_storage_path = tmp_path / "new" / "frame.fit"
    assert validate_storage_path(str(target_storage_path)) == target_storage_path
    for invalid_storage_target in (
        Path(target_storage_path.anchor),
        tmp_path / ".." / "file",
        tmp_path / "con" / "file",
        tmp_path / "a\0b",
    ):
        with pytest.raises(ValueError):
            validate_storage_path(invalid_storage_target)


@pytest.mark.parametrize(
    "relative_storage_key",
    ["", ".", "../file", "/file", "C:/file", "a//b", "a/../b", "a/./b", "a\\b/c", "a/"],
)
def test_join_storage_key_rejects_unsafe_relative_keys(tmp_path, relative_storage_key):
    with pytest.raises(ValueError):
        join_storage_key(tmp_path, relative_storage_key)
