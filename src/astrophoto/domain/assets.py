"""Shared value vocabularies for asset records and their managed files."""

from typing import Literal, get_args

type AssetMediaType = Literal["image", "sequence", "video"]
type AssetOriginKind = Literal["imported", "workflow", "library_copy"]
type FrameTypeKind = Literal["light", "dark", "flat", "bias", "dark_flat", "unknown"]
type AssetRoleKind = Literal["capture", "master", "intermediate", "result", "unknown"]
type PixelRepresentationKind = Literal["mono", "cfa", "rgb", "other", "unknown"]

ASSET_MEDIA_TYPES = get_args(AssetMediaType.__value__)
ASSET_ORIGIN_KINDS = get_args(AssetOriginKind.__value__)
FRAME_TYPE_KINDS = get_args(FrameTypeKind.__value__)
ASSET_ROLE_KINDS = get_args(AssetRoleKind.__value__)
PIXEL_REPRESENTATION_KINDS = get_args(PixelRepresentationKind.__value__)

# Master eligibility is derived from an Image's role and frame type. It is not
# persisted as a second, independently mutable classification.


def is_master_role_allowed(declared_media_type: AssetMediaType, declared_asset_role: AssetRoleKind) -> bool:
    """Check whether an asset role is valid for its media type.

    Args:
        declared_media_type: Media kind assigned to the asset.
        declared_asset_role: Processing role assigned to the asset.
    """
    return declared_asset_role != "master" or declared_media_type == "image"


def calculate_sequence_exposure(
    declared_media_type: AssetMediaType,
    frame_exposure_seconds: float | None,
    declared_frame_count: int,
    excluded_frame_count: int,
) -> tuple[float | None, float | None]:
    """Calculate total and unexcluded exposure for a sequence.

    Args:
        declared_media_type: Media kind assigned to the asset.
        frame_exposure_seconds: Exposure duration of one frame, or None when unknown.
        declared_frame_count: Number of frames registered in the sequence.
        excluded_frame_count: Number of frames excluded from processing.
    """
    if declared_media_type != "sequence" or frame_exposure_seconds is None:
        return None, None
    return (
        frame_exposure_seconds * declared_frame_count,
        frame_exposure_seconds * (declared_frame_count - excluded_frame_count),
    )
