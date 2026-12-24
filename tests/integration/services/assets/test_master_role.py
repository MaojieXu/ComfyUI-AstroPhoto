"""Media import validation keeps the established master-only-image error."""

import pytest
from pydantic import ValidationError

from astrophoto.schemas.media import HostPathsSource, MediaImportInput


def _import_input(media_type: str, role: str = "master") -> MediaImportInput:
    """Build the smallest import request that exercises master-frame validation."""
    return MediaImportInput(
        media_type=media_type,
        role=role,
        source=HostPathsSource(kind="host_paths", paths=["/tmp/frame.fit"]),
    )


def test_master_import_accepts_single_image():
    data = _import_input("image")

    assert (data.media_type, data.role) == ("image", "master")


@pytest.mark.parametrize("media_type", ["sequence", "video"])
def test_master_import_rejects_non_image_assets(media_type):
    with pytest.raises(ValidationError) as caught:
        _import_input(media_type)

    error = caught.value.errors()[0]
    assert error["type"] == "master_image_only"
    assert error["msg"] == "Master frames must be single images"
