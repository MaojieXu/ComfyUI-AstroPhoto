"""Library-specific archive preferences and measured image statistics."""

from pydantic import Field

from .schema_models import ProtocolInputModel, ProtocolOutputModel


class ArchiveSettingsRequest(ProtocolInputModel):
    """Change only the per-library automatic processing policy."""

    expected_policy_version: int = Field(alias="expected_version", ge=0)
    archive_idle_days: int = Field(alias="idle_days", ge=1, le=365000)
    is_auto_archive_enabled: bool = Field(alias="automatic")
    is_idle_required: bool = Field(alias="idle_only")


class ArchiveStatusResponse(ProtocolOutputModel):
    """Report actual file encodings independently of the current write settings."""

    policy_row_version: int = Field(alias="version")
    archive_idle_days: int = Field(alias="idle_days")
    is_auto_archive_enabled: bool = Field(alias="automatic")
    is_idle_required: bool = Field(alias="idle_only")
    is_archive_available: bool = Field(alias="available")
    import_codec_name: str = Field(alias="codec")
    import_codec_level: int = Field(alias="level")
    import_shuffle_mode: str = Field(alias="shuffle")
    archive_codec_name: str = Field(alias="archive_codec")
    archive_codec_level: int = Field(alias="archive_level")
    registered_frame_count: int = Field(alias="frames")
    asset_bytes_by_location: dict[str, int] = Field(alias="location_bytes")
    missing_dimension_count: int = Field(alias="unknown_frames")
    uncompressed_pixel_bytes: int = Field(alias="pixel_bytes")
    fast_compressed_bytes: int = Field(alias="fast_bytes")
    archive_compressed_bytes: int = Field(alias="archive_bytes")
    is_cleanup_pending: bool = Field(alias="cleanup_pending")
