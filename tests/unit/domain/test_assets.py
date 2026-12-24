"""Exercise asset rules without a database or host."""

import pytest

from astrophoto.domain.assets import master_role_allowed, sequence_exposure


@pytest.mark.parametrize(
    ("media_type", "role", "allowed"),
    [
        ("image", "master", True),
        ("image", "capture", True),
        ("sequence", "master", False),
        ("video", "master", False),
        ("sequence", "result", True),
    ],
)
def test_master_role_is_limited_to_image_assets(media_type, role, allowed):
    assert master_role_allowed(media_type, role) is allowed


@pytest.mark.parametrize("media_type", ["image", "video"])
def test_sequence_exposure_ignores_non_sequence_assets(media_type):
    assert sequence_exposure(media_type, 30.0, 4, 1) == (None, None)


def test_sequence_exposure_includes_excluded_members_in_total():
    assert sequence_exposure("sequence", 30.0, 4, 1) == (120.0, 90.0)


def test_sequence_exposure_without_frame_duration_is_unknown():
    assert sequence_exposure("sequence", None, 4, 1) == (None, None)
