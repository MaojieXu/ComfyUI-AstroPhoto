"""Media import validation keeps the established master-only-image error."""

import pytest
from pydantic import ValidationError

from astrophoto.schemas.media import HostPathsSource, MediaImportInput


def _create_import_input(asset_media_type: str, asset_role_name: str = "master") -> MediaImportInput:
    """Build the smallest import request that exercises master-frame validation."""
    return MediaImportInput(
        media_type=asset_media_type,
        role=asset_role_name,
        source=HostPathsSource(kind="host_paths", paths=["/tmp/frame.fit"]),
    )


def test_master_import_accepts_single_image():
    """Accept a master role for a single-image import request."""
    media_import_input = _create_import_input("image")

    assert (media_import_input.imported_media_type, media_import_input.asset_role_kind) == ("image", "master")


@pytest.mark.parametrize("asset_media_type", ["sequence", "video"])
def test_master_import_rejects_non_image_assets(asset_media_type):
    """Reject a master role for sequences and videos at schema validation."""
    with pytest.raises(ValidationError) as raised_validation_error:
        _create_import_input(asset_media_type)

    first_validation_error = raised_validation_error.value.errors()[0]
    assert first_validation_error["type"] == "master_image_only"
    assert first_validation_error["msg"] == "Master frames must be single images"
