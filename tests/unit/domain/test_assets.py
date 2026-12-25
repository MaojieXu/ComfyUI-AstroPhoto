"""Exercise asset rules without a database or host."""

import pytest

from astrophoto.domain.assets import calculate_sequence_exposure, is_master_role_allowed


@pytest.mark.parametrize(
    ("declared_media_type", "declared_asset_role", "is_role_allowed"),
    [
        ("image", "master", True),
        ("image", "capture", True),
        ("sequence", "master", False),
        ("video", "master", False),
        ("sequence", "result", True),
    ],
)
def test_master_role_is_limited_to_image_assets(
    declared_media_type,
    declared_asset_role,
    is_role_allowed,
):
    assert is_master_role_allowed(declared_media_type, declared_asset_role) is is_role_allowed


@pytest.mark.parametrize("declared_media_type", ["image", "video"])
def test_sequence_exposure_ignores_non_sequence_assets(declared_media_type):
    assert calculate_sequence_exposure(declared_media_type, 30.0, 4, 1) == (None, None)


def test_sequence_exposure_includes_excluded_members_in_total():
    assert calculate_sequence_exposure("sequence", 30.0, 4, 1) == (120.0, 90.0)


def test_sequence_exposure_without_frame_duration_is_unknown():
    assert calculate_sequence_exposure("sequence", None, 4, 1) == (None, None)
