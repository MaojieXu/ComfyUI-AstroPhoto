from pathlib import Path

import pytest

from astrophoto_new.core.paths import safe_join, validate_filename, validate_path


@pytest.mark.parametrize("name", ["NGC 7000.fit", "北美星云_R.fit", "COM10.fit", ".metadata"])
def test_accept_portable_names(name):
    assert validate_filename(name) == name


@pytest.mark.parametrize("name", ["NUL.fit", "con", "COM1.FITS", "LPT9", "aux.txt", "", ".", "..", "a.", "a ", "a:b", "a/b", "a\\b", "a\0"])
def test_reject_invalid_components(name):
    with pytest.raises(ValueError):
        validate_filename(name)


@pytest.mark.parametrize(
    "value",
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
def test_reject_nonlocal_or_relative_paths(value):
    with pytest.raises(ValueError):
        validate_path(value)


def test_absolute_path_checks_every_component(tmp_path):
    target = tmp_path / "new" / "frame.fit"
    assert validate_path(str(target)) == target
    for invalid in (Path(target.anchor), tmp_path / ".." / "file", tmp_path / "con" / "file", tmp_path / "a\0b"):
        with pytest.raises(ValueError):
            validate_path(invalid)


@pytest.mark.parametrize("key", ["", ".", "../file", "/file", "C:/file", "a//b", "a/../b", "a/./b", "a\\b/c", "a/"])
def test_reject_unsafe_relative_keys(tmp_path, key):
    with pytest.raises(ValueError):
        safe_join(tmp_path, key)
