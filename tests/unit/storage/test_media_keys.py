"""Check storage keys and operation boundaries without creating a library."""

import pytest

from astrophoto.storage.media.paths import ManagedMediaPaths, parse_storage_key, validate_operation_id, validate_operation_stage_parts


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
