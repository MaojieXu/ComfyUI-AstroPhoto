"""Check storage keys and operation boundaries without creating a library."""

import pytest

from astrophoto.core.filesystem.paths import parse_storage_key
from astrophoto.storage.media.paths import ManagedMediaPaths, validate_operation_id, validate_operation_stage_parts


@pytest.mark.parametrize("invalid_storage_key", ["", "../frame", "a/./b", "a//b", "a/b/", "/a", r"a\b", "C:/b", "NUL.fit", "a/file."])
def test_storage_key_rejects_unsafe_components(invalid_storage_key):
    with pytest.raises(ValueError):
        parse_storage_key(invalid_storage_key)


@pytest.mark.parametrize("invalid_operation_id", [False, True, -1, 0, 1.5, 2**53])
def test_operation_id_rejects_invalid_values(invalid_operation_id):
    with pytest.raises(ValueError):
        validate_operation_id(invalid_operation_id)


@pytest.mark.parametrize("operation_id_text", ["01", "+1", "-1", "0", "3.5", " 1"])
def test_stage_key_rejects_noncanonical_identifiers(operation_id_text):
    stage_key_components = parse_storage_key(f"runtime/staging/operations/{operation_id_text}/file.part")

    with pytest.raises(ValueError):
        validate_operation_stage_parts(stage_key_components)


def test_storage_name_collisions_preserve_stem_and_target_extension():
    assert ManagedMediaPaths.allocate_asset_directory_name("M42", occupied_storage_names={"m42", "m42 (2)"}) == "M42 (3)"
    assert ManagedMediaPaths.allocate_stored_filename("Light_1.fit", target_file_extension=".fits") == "Light_1.fits"
    assert (
        ManagedMediaPaths.allocate_stored_filename("Light_1.fit", target_file_extension=".fits", occupied_storage_names={"light_1.fits"})
        == "Light_1 (2).fits"
    )


@pytest.mark.parametrize(
    ("source_file_name", "target_file_extension", "occupied_storage_names", "expected_file_name"),
    [
        ("Light.001.FIT", None, {"light.001.fit", "light.001 (2).fit"}, "Light.001 (3).FIT"),
        ("Light.001.FIT", ".FITS", {"light.001.fits", "light.001 (3).fits"}, "Light.001 (2).fits"),
        ("Light.001.FIT", ".FITS", {"light.001.fit"}, "Light.001.fits"),
        (".hidden", None, {".hidden"}, ".hidden (2)"),
        ("frame", None, {"frame"}, "frame (2)"),
        ("Frame", ".fits", {"frame.fits"}, "Frame (2).fits"),
    ],
)
def test_file_name_allocation_uses_first_gap_after_conversion(
    source_file_name, target_file_extension, occupied_storage_names, expected_file_name
):
    assert (
        ManagedMediaPaths.allocate_stored_filename(
            source_file_name, target_file_extension=target_file_extension, occupied_storage_names=occupied_storage_names
        )
        == expected_file_name
    )


@pytest.mark.parametrize("invalid_file_extension", ["fits", ".", ".a/b", ".x.", ".x ", ".file:stream"])
def test_import_extension_cannot_create_unsafe_storage_names(invalid_file_extension):
    with pytest.raises(ValueError):
        ManagedMediaPaths.allocate_stored_filename("Light.fit", target_file_extension=invalid_file_extension)


def test_directory_allocation_keeps_dots_in_the_name():
    assert ManagedMediaPaths.allocate_asset_directory_name("  M42.R  ", occupied_storage_names={"m42.r"}) == "M42.R (2)"
