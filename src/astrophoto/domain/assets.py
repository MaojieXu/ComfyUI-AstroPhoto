"""Shared value vocabularies for asset records and their managed files."""

from typing import Literal, get_args

AssetMediaType = Literal["image", "sequence", "video"]
AssetOrigin = Literal["imported", "workflow", "library_copy"]
FrameType = Literal["light", "dark", "flat", "bias", "dark_flat", "unknown"]
AssetRole = Literal["capture", "master", "intermediate", "result", "unknown"]
PixelRepresentation = Literal["mono", "cfa", "rgb", "other", "unknown"]

ASSET_MEDIA_TYPES = get_args(AssetMediaType)
ASSET_ORIGINS = get_args(AssetOrigin)
FRAME_TYPES = get_args(FrameType)
ASSET_ROLES = get_args(AssetRole)
PIXEL_REPRESENTATIONS = get_args(PixelRepresentation)

# Master eligibility is derived from an Image's role and frame type. It is not
# persisted as a second, independently mutable classification.


def master_role_allowed(media_type: AssetMediaType, role: AssetRole) -> bool:
    """Apply master roles only to single-image assets."""
    return role != "master" or media_type == "image"


def sequence_exposure(media_type: AssetMediaType, seconds: float | None, count: int, excluded: int) -> tuple[float | None, float | None]:
    if media_type != "sequence" or seconds is None:
        return None, None
    return seconds * count, seconds * (count - excluded)
