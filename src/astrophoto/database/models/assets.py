"""Asset identity, owned file records, and direct provenance."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Double,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    column,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...domain.assets import (
    ASSET_MEDIA_TYPES,
    ASSET_ORIGIN_KINDS,
    ASSET_ROLE_KINDS,
    FRAME_TYPE_KINDS,
    PIXEL_REPRESENTATION_KINDS,
    AssetMediaType,
    AssetOriginKind,
    AssetRoleKind,
    FrameTypeKind,
    PixelRepresentationKind,
)
from .base import DatabaseMappingBase, RecordTimestampMixin, generate_record_timestamp_utc


class MediaAssetRecord(RecordTimestampMixin, DatabaseMappingBase):
    """Represent a library asset and its current revision."""

    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("asset_media_type", "asset_name_key", name="uq_assets_media_type_name_key"),
        Index("ix_assets_storage_location", "storage_location_id"),
        CheckConstraint("media_asset_id BETWEEN 1 AND 9007199254740991", name="ck_assets_safe_id"),
        CheckConstraint("trim(media_asset_name) <> '' AND trim(asset_name_key) <> ''", name="ck_assets_nonempty_name"),
        CheckConstraint(column("asset_media_type").in_(ASSET_MEDIA_TYPES), name="ck_assets_media_type"),
        CheckConstraint(column("media_asset_origin").in_(ASSET_ORIGIN_KINDS), name="ck_assets_origin"),
        CheckConstraint(column("media_asset_role").in_(ASSET_ROLE_KINDS), name="ck_assets_role"),
        CheckConstraint(
            column("asset_frame_type").is_(None) | column("asset_frame_type").in_(FRAME_TYPE_KINDS),
            name="ck_assets_frame_type",
        ),
        CheckConstraint("media_asset_role <> 'master' OR asset_media_type = 'image'", name="ck_assets_master_image"),
        CheckConstraint(
            "asset_exposure_seconds IS NULL OR (asset_exposure_seconds > 0 AND asset_exposure_seconds <= 1.7976931348623157e308)",
            name="ck_assets_exposure_positive_finite",
        ),
        CheckConstraint(
            "media_asset_gain IS NULL OR (media_asset_gain >= -1.7976931348623157e308 AND media_asset_gain <= 1.7976931348623157e308)",
            name="ck_assets_gain_finite",
        ),
        CheckConstraint(
            '"media_asset_offset" IS NULL OR ("media_asset_offset" >= -1.7976931348623157e308 AND "media_asset_offset" <= 1.7976931348623157e308)',
            name="ck_assets_offset_finite",
        ),
        CheckConstraint(
            "sensor_temperature_celsius IS NULL OR (sensor_temperature_celsius >= -1.7976931348623157e308 AND sensor_temperature_celsius <= 1.7976931348623157e308)",
            name="ck_assets_temperature_finite",
        ),
        CheckConstraint(
            "focal_length_mm IS NULL OR (focal_length_mm > 0 AND focal_length_mm <= 1.7976931348623157e308)",
            name="ck_assets_focal_length_positive_finite",
        ),
        CheckConstraint(
            "lens_aperture_number IS NULL OR (lens_aperture_number > 0 AND lens_aperture_number <= 1.7976931348623157e308)",
            name="ck_assets_f_number_positive_finite",
        ),
        CheckConstraint("media_asset_iso IS NULL OR (media_asset_iso > 0)", name="ck_assets_iso_positive_integer"),
        CheckConstraint("sensor_binning_factor IS NULL OR (sensor_binning_factor > 0)", name="ck_assets_bin_positive_integer"),
        CheckConstraint("asset_row_version > 0", name="ck_assets_row_version"),
        CheckConstraint(
            "media_asset_equipment_snapshot IS NULL OR (jsonb_typeof(media_asset_equipment_snapshot) = 'object')",
            name="ck_assets_equipment_snapshot_object",
        ),
        CheckConstraint(
            "media_asset_result_reference IS NULL OR trim(media_asset_result_reference) <> ''", name="ck_assets_result_reference_nonempty"
        ),
        Index("ix_assets_created", "asset_media_type", "created_at_utc", "media_asset_id"),
        Index("ix_assets_name", "asset_media_type", "asset_name_key", "media_asset_id"),
        Index("ix_assets_camera", "media_asset_camera_id"),
        Index("ix_assets_primary_optics", "primary_optics_id"),
        Index("ix_assets_filter", "media_asset_filter_id"),
        Index("ix_assets_equipment_setup", "equipment_setup_id"),
    )

    media_asset_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    storage_location_id: Mapped[int] = mapped_column(ForeignKey("storage_locations.storage_location_id", name="fk_assets_storage_location"), default=1)
    asset_media_type: Mapped[AssetMediaType] = mapped_column(Text)
    media_asset_origin: Mapped[AssetOriginKind] = mapped_column(Text)
    media_asset_name: Mapped[str] = mapped_column(Text)
    asset_name_key: Mapped[str] = mapped_column(Text)
    media_asset_notes: Mapped[str | None] = mapped_column(Text)
    asset_frame_type: Mapped[FrameTypeKind | None] = mapped_column(Text)
    media_asset_role: Mapped[AssetRoleKind] = mapped_column(Text, server_default="unknown")
    is_asset_calibrated: Mapped[bool | None] = mapped_column(Boolean)
    media_asset_target: Mapped[str | None] = mapped_column(Text)
    captured_at_utc: Mapped[str | None] = mapped_column(Text)
    asset_exposure_seconds: Mapped[float | None] = mapped_column(Double)
    media_asset_gain: Mapped[float | None] = mapped_column(Double)
    media_asset_offset: Mapped[float | None] = mapped_column(Double)
    sensor_temperature_celsius: Mapped[float | None] = mapped_column(Double)
    focal_length_mm: Mapped[float | None] = mapped_column(Double)
    lens_aperture_number: Mapped[float | None] = mapped_column(Double)
    media_asset_iso: Mapped[int | None] = mapped_column(BigInteger)
    sensor_binning_factor: Mapped[int | None] = mapped_column(BigInteger)
    media_asset_camera_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.equipment_profile_id", ondelete="RESTRICT"))
    primary_optics_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.equipment_profile_id", ondelete="RESTRICT"))
    media_asset_filter_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.equipment_profile_id", ondelete="RESTRICT"))
    equipment_setup_id: Mapped[int | None] = mapped_column(ForeignKey("equipment_setups.equipment_profile_id", ondelete="RESTRICT"))
    media_asset_equipment_snapshot: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    media_asset_result_reference: Mapped[str | None] = mapped_column(Text)
    asset_row_version: Mapped[int] = mapped_column(BigInteger, server_default="1")
    asset_last_used_at_utc: Mapped[str] = mapped_column(Text, default=generate_record_timestamp_utc)


class ManagedFileRecord(RecordTimestampMixin, DatabaseMappingBase):
    """Track a file owned by the library."""

    __tablename__ = "managed_files"
    __table_args__ = (
        UniqueConstraint("media_asset_id", "managed_file_position", name="uq_managed_files_asset_position"),
        UniqueConstraint("media_asset_id", "stored_name_key", name="uq_managed_files_asset_stored_name"),
        CheckConstraint("managed_file_id BETWEEN 1 AND 9007199254740991", name="ck_managed_files_safe_id"),
        CheckConstraint("managed_file_position >= 0", name="ck_managed_files_position"),
        CheckConstraint(
            "trim(managed_file_original_filename) <> '' AND strpos(managed_file_original_filename, '/') = 0 AND strpos(managed_file_original_filename, chr(92)) = 0",
            name="ck_managed_files_original_basename",
        ),
        CheckConstraint(
            "trim(managed_file_stored_filename) <> '' AND strpos(managed_file_stored_filename, '/') = 0 AND strpos(managed_file_stored_filename, chr(92)) = 0",
            name="ck_managed_files_stored_basename",
        ),
        CheckConstraint("trim(stored_name_key) <> ''", name="ck_managed_files_stored_name_key"),
        CheckConstraint("trim(managed_file_format) <> ''", name="ck_managed_files_file_format"),
        CheckConstraint("managed_file_size_bytes > 0", name="ck_managed_files_size"),
        CheckConstraint("managed_file_generation > 0 AND pixel_content_generation > 0",name="ck_managed_files_generations"),
        CheckConstraint("image_width_pixels IS NULL OR (image_width_pixels > 0)", name="ck_managed_files_width"),
        CheckConstraint("image_height_pixels IS NULL OR (image_height_pixels > 0)", name="ck_managed_files_height"),
        CheckConstraint("image_channel_count IS NULL OR (image_channel_count > 0)", name="ck_managed_files_channels"),
        CheckConstraint(
            column("managed_file_pixel_representation").in_(PIXEL_REPRESENTATION_KINDS), name="ck_managed_files_pixel_representation"
        ),
        CheckConstraint("managed_file_bit_depth IS NULL OR (managed_file_bit_depth > 0)", name="ck_managed_files_bit_depth"),
        CheckConstraint("managed_file_sample_type IS NULL OR trim(managed_file_sample_type) <> ''", name="ck_managed_files_sample_type"),
        CheckConstraint(
            "jsonb_typeof(managed_file_registered_fingerprint) = 'object'",
            name="ck_managed_files_fingerprint_object",
        ),
        CheckConstraint("jsonb_typeof(managed_file_media_properties) = 'object'", name="ck_managed_files_properties_object"),
        CheckConstraint("jsonb_typeof(managed_file_conversion) = 'object'", name="ck_managed_files_conversion_object"),
    )

    managed_file_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    managed_file_generation: Mapped[int] = mapped_column(server_default="1")
    pixel_content_generation: Mapped[int] = mapped_column(server_default="1")
    is_file_missing: Mapped[bool] = mapped_column(server_default="false")
    is_frame_archived: Mapped[bool] = mapped_column(server_default="false")
    media_asset_id: Mapped[int] = mapped_column(ForeignKey("assets.media_asset_id", ondelete="CASCADE"))
    managed_file_position: Mapped[int] = mapped_column(BigInteger)
    managed_file_original_filename: Mapped[str] = mapped_column(Text)
    managed_file_stored_filename: Mapped[str] = mapped_column(Text)
    stored_name_key: Mapped[str] = mapped_column(Text)
    managed_file_format: Mapped[str] = mapped_column(Text)
    managed_file_size_bytes: Mapped[int] = mapped_column(BigInteger)
    image_width_pixels: Mapped[int | None] = mapped_column(BigInteger)
    image_height_pixels: Mapped[int | None] = mapped_column(BigInteger)
    image_channel_count: Mapped[int | None] = mapped_column(BigInteger)
    managed_file_pixel_representation: Mapped[PixelRepresentationKind] = mapped_column(Text)
    managed_file_bit_depth: Mapped[int | None] = mapped_column(BigInteger)
    managed_file_sample_type: Mapped[str | None] = mapped_column(Text)
    managed_file_registered_fingerprint: Mapped[dict[str, object]] = mapped_column(JSONB)
    managed_file_media_properties: Mapped[dict[str, object]] = mapped_column(JSONB)
    managed_file_conversion: Mapped[dict[str, object]] = mapped_column(JSONB)
    is_file_excluded: Mapped[bool] = mapped_column(Boolean, server_default="0")


class AssetSourceRecord(DatabaseMappingBase):
    """Record the import origin of an asset."""

    __tablename__ = "asset_sources"
    __table_args__ = (
        CheckConstraint("asset_source_position >= 0", name="ck_asset_sources_position"),
        CheckConstraint(
            "source_asset_id BETWEEN 1 AND 9007199254740991",
            name="ck_asset_sources_source_asset",
        ),
        CheckConstraint("result_asset_id <> source_asset_id", name="ck_asset_sources_not_self"),
        CheckConstraint(
            "source_file_id IS NULL OR (source_file_id BETWEEN 1 AND 9007199254740991)",
            name="ck_asset_sources_source_file",
        ),
        CheckConstraint("asset_source_frame_index IS NULL OR (asset_source_frame_index >= 0)", name="ck_asset_sources_frame_index"),
        CheckConstraint(
            "source_offset_seconds IS NULL OR (source_offset_seconds >= 0 AND source_offset_seconds <= 1.7976931348623157e308)",
            name="ck_asset_sources_time_offset",
        ),
        CheckConstraint("jsonb_typeof(asset_source_summary) = 'object'", name="ck_asset_sources_summary_object"),
        CheckConstraint("asset_source_workflow_ref IS NULL OR trim(asset_source_workflow_ref) <> ''", name="ck_asset_sources_workflow_ref"),
        CheckConstraint(
            "asset_source_external_reference IS NULL OR trim(asset_source_external_reference) <> ''",
            name="ck_asset_sources_external_reference",
        ),
        Index("ix_asset_sources_source", "source_asset_id", "result_asset_id"),
        Index("ix_asset_sources_source_file", "source_file_id", "result_asset_id"),
    )

    result_asset_id: Mapped[int] = mapped_column(ForeignKey("assets.media_asset_id", ondelete="CASCADE"), primary_key=True)
    asset_source_position: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_asset_id: Mapped[int] = mapped_column(BigInteger)
    asset_source_summary: Mapped[dict[str, object]] = mapped_column(JSONB)
    is_source_deleted: Mapped[bool] = mapped_column(Boolean, server_default="0")
    source_file_id: Mapped[int | None] = mapped_column(BigInteger)
    asset_source_frame_index: Mapped[int | None] = mapped_column(BigInteger)
    source_offset_seconds: Mapped[float | None] = mapped_column(Double)
    asset_source_workflow_ref: Mapped[str | None] = mapped_column(Text)
    asset_source_external_reference: Mapped[str | None] = mapped_column(Text)
