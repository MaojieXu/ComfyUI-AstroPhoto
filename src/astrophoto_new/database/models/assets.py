"""Asset identity, owned file records, and direct provenance."""

from sqlalchemy import (
    JSON,
    REAL,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    column,
)
from sqlalchemy.orm import Mapped, mapped_column

from ...domain.assets import (
    ASSET_MEDIA_TYPES,
    ASSET_ORIGINS,
    ASSET_ROLES,
    CALIBRATION_MASTER_FRAME_TYPES,
    FRAME_TYPES,
    PIXEL_REPRESENTATIONS,
    AssetMediaType,
    AssetOrigin,
    AssetRole,
    FrameType,
    PixelRepresentation,
)
from .base import Base, TimestampMixin


class Asset(TimestampMixin, Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("media_type", "name_key", name="uq_assets_media_type_name_key"),
        CheckConstraint("id BETWEEN 1 AND 9007199254740991", name="ck_assets_safe_id"),
        CheckConstraint("trim(name) <> '' AND trim(name_key) <> ''", name="ck_assets_nonempty_name"),
        CheckConstraint(column("media_type").in_(ASSET_MEDIA_TYPES), name="ck_assets_media_type"),
        CheckConstraint(column("origin").in_(ASSET_ORIGINS), name="ck_assets_origin"),
        CheckConstraint(column("role").in_(ASSET_ROLES), name="ck_assets_role"),
        CheckConstraint(
            column("frame_type").is_(None) | column("frame_type").in_(FRAME_TYPES),
            name="ck_assets_frame_type",
        ),
        CheckConstraint("role <> 'master' OR media_type = 'image'", name="ck_assets_master_image"),
        CheckConstraint("is_calibrated IS NULL OR is_calibrated IN (0, 1)", name="ck_assets_is_calibrated"),
        CheckConstraint("calibration_enabled IS NULL OR calibration_enabled IN (0, 1)", name="ck_assets_calibration_enabled"),
        CheckConstraint(
            "NOT (media_type = 'image' AND role = 'master' AND frame_type IN ("
            + ", ".join(f"'{value}'" for value in CALIBRATION_MASTER_FRAME_TYPES)
            + ")) OR calibration_enabled IS NOT NULL",
            name="ck_assets_master_preference",
        ),
        CheckConstraint(
            "exposure_s IS NULL OR (exposure_s > 0 AND exposure_s <= 1.7976931348623157e308)", name="ck_assets_exposure_positive_finite"
        ),
        CheckConstraint(
            "gain IS NULL OR (gain >= -1.7976931348623157e308 AND gain <= 1.7976931348623157e308)", name="ck_assets_gain_finite"
        ),
        CheckConstraint(
            "offset IS NULL OR (offset >= -1.7976931348623157e308 AND offset <= 1.7976931348623157e308)", name="ck_assets_offset_finite"
        ),
        CheckConstraint(
            "temperature_c IS NULL OR (temperature_c >= -1.7976931348623157e308 AND temperature_c <= 1.7976931348623157e308)",
            name="ck_assets_temperature_finite",
        ),
        CheckConstraint(
            "focal_length_mm IS NULL OR (focal_length_mm > 0 AND focal_length_mm <= 1.7976931348623157e308)",
            name="ck_assets_focal_length_positive_finite",
        ),
        CheckConstraint(
            "f_number IS NULL OR (f_number > 0 AND f_number <= 1.7976931348623157e308)", name="ck_assets_f_number_positive_finite"
        ),
        CheckConstraint("iso IS NULL OR (typeof(iso) = 'integer' AND iso > 0)", name="ck_assets_iso_positive_integer"),
        CheckConstraint("bin IS NULL OR (typeof(bin) = 'integer' AND bin > 0)", name="ck_assets_bin_positive_integer"),
        CheckConstraint("typeof(row_version) = 'integer' AND row_version > 0", name="ck_assets_row_version"),
        CheckConstraint(
            "equipment_snapshot IS NULL OR (json_valid(equipment_snapshot) AND json_type(equipment_snapshot) = 'object')",
            name="ck_assets_equipment_snapshot_object",
        ),
        CheckConstraint("result_reference IS NULL OR trim(result_reference) <> ''", name="ck_assets_result_reference_nonempty"),
        Index("ix_assets_created", "media_type", "created_at_utc", "id"),
        Index("ix_assets_name", "media_type", "name_key", "id"),
        Index("ix_assets_camera", "camera_id"),
        Index("ix_assets_primary_optics", "primary_optics_id"),
        Index("ix_assets_filter", "filter_id"),
        Index("ix_assets_equipment_setup", "equipment_setup_id"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    media_type: Mapped[AssetMediaType] = mapped_column(Text)
    origin: Mapped[AssetOrigin] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    name_key: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    frame_type: Mapped[FrameType | None] = mapped_column(Text)
    role: Mapped[AssetRole] = mapped_column(Text, server_default="unknown")
    is_calibrated: Mapped[bool | None] = mapped_column(Boolean)
    calibration_enabled: Mapped[bool | None] = mapped_column(Boolean)
    target: Mapped[str | None] = mapped_column(Text)
    captured_at_utc: Mapped[str | None] = mapped_column(Text)
    exposure_s: Mapped[float | None] = mapped_column(REAL)
    gain: Mapped[float | None] = mapped_column(REAL)
    offset: Mapped[float | None] = mapped_column(REAL)
    temperature_c: Mapped[float | None] = mapped_column(REAL)
    focal_length_mm: Mapped[float | None] = mapped_column(REAL)
    f_number: Mapped[float | None] = mapped_column(REAL)
    iso: Mapped[int | None] = mapped_column(Integer)
    bin: Mapped[int | None] = mapped_column(Integer)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.id", ondelete="RESTRICT"))
    primary_optics_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.id", ondelete="RESTRICT"))
    filter_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.id", ondelete="RESTRICT"))
    equipment_setup_id: Mapped[int | None] = mapped_column(ForeignKey("equipment_setups.id", ondelete="RESTRICT"))
    equipment_snapshot: Mapped[dict[str, object] | None] = mapped_column(JSON(none_as_null=True))
    result_reference: Mapped[str | None] = mapped_column(Text)
    row_version: Mapped[int] = mapped_column(Integer, server_default="1")


class ManagedFile(TimestampMixin, Base):
    __tablename__ = "managed_files"
    __table_args__ = (
        UniqueConstraint("asset_id", "position", name="uq_managed_files_asset_position"),
        UniqueConstraint("asset_id", "stored_name_key", name="uq_managed_files_asset_stored_name"),
        CheckConstraint("id BETWEEN 1 AND 9007199254740991", name="ck_managed_files_safe_id"),
        CheckConstraint("typeof(position) = 'integer' AND position >= 0", name="ck_managed_files_position"),
        CheckConstraint(
            "trim(original_filename) <> '' AND instr(original_filename, '/') = 0 AND instr(original_filename, char(92)) = 0",
            name="ck_managed_files_original_basename",
        ),
        CheckConstraint(
            "trim(stored_filename) <> '' AND instr(stored_filename, '/') = 0 AND instr(stored_filename, char(92)) = 0",
            name="ck_managed_files_stored_basename",
        ),
        CheckConstraint("trim(stored_name_key) <> ''", name="ck_managed_files_stored_name_key"),
        CheckConstraint("trim(file_format) <> ''", name="ck_managed_files_file_format"),
        CheckConstraint("typeof(size_bytes) = 'integer' AND size_bytes > 0", name="ck_managed_files_size"),
        CheckConstraint("length(content_sha256) = 64 AND content_sha256 NOT GLOB '*[^0-9a-f]*'", name="ck_managed_files_sha256"),
        CheckConstraint("width IS NULL OR (typeof(width) = 'integer' AND width > 0)", name="ck_managed_files_width"),
        CheckConstraint("height IS NULL OR (typeof(height) = 'integer' AND height > 0)", name="ck_managed_files_height"),
        CheckConstraint("channels IS NULL OR (typeof(channels) = 'integer' AND channels > 0)", name="ck_managed_files_channels"),
        CheckConstraint(column("pixel_representation").in_(PIXEL_REPRESENTATIONS), name="ck_managed_files_pixel_representation"),
        CheckConstraint("bit_depth IS NULL OR (typeof(bit_depth) = 'integer' AND bit_depth > 0)", name="ck_managed_files_bit_depth"),
        CheckConstraint("sample_type IS NULL OR trim(sample_type) <> ''", name="ck_managed_files_sample_type"),
        CheckConstraint(
            "json_valid(registered_fingerprint) AND json_type(registered_fingerprint) = 'object'",
            name="ck_managed_files_fingerprint_object",
        ),
        CheckConstraint(
            "json_valid(media_properties) AND json_type(media_properties) = 'object'", name="ck_managed_files_properties_object"
        ),
        CheckConstraint("json_valid(conversion) AND json_type(conversion) = 'object'", name="ck_managed_files_conversion_object"),
        CheckConstraint("typeof(excluded) = 'integer' AND excluded IN (0, 1)", name="ck_managed_files_excluded"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    original_filename: Mapped[str] = mapped_column(Text)
    stored_filename: Mapped[str] = mapped_column(Text)
    stored_name_key: Mapped[str] = mapped_column(Text)
    file_format: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    content_sha256: Mapped[str] = mapped_column(Text)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    channels: Mapped[int | None] = mapped_column(Integer)
    pixel_representation: Mapped[PixelRepresentation] = mapped_column(Text)
    cfa_pattern: Mapped[str | None] = mapped_column(Text)
    bit_depth: Mapped[int | None] = mapped_column(Integer)
    sample_type: Mapped[str | None] = mapped_column(Text)
    registered_fingerprint: Mapped[dict[str, object]] = mapped_column(JSON)
    media_properties: Mapped[dict[str, object]] = mapped_column(JSON)
    conversion: Mapped[dict[str, object]] = mapped_column(JSON)
    excluded: Mapped[bool] = mapped_column(Boolean, server_default="0")


class AssetSource(Base):
    __tablename__ = "asset_sources"
    __table_args__ = (
        CheckConstraint("typeof(position) = 'integer' AND position >= 0", name="ck_asset_sources_position"),
        CheckConstraint(
            "typeof(source_asset_id) = 'integer' AND source_asset_id BETWEEN 1 AND 9007199254740991",
            name="ck_asset_sources_source_asset",
        ),
        CheckConstraint("result_asset_id <> source_asset_id", name="ck_asset_sources_not_self"),
        CheckConstraint(
            "source_file_id IS NULL OR (typeof(source_file_id) = 'integer' AND source_file_id BETWEEN 1 AND 9007199254740991)",
            name="ck_asset_sources_source_file",
        ),
        CheckConstraint(
            "frame_index IS NULL OR (typeof(frame_index) = 'integer' AND frame_index >= 0)", name="ck_asset_sources_frame_index"
        ),
        CheckConstraint(
            "time_offset_s IS NULL OR (time_offset_s >= 0 AND time_offset_s <= 1.7976931348623157e308)", name="ck_asset_sources_time_offset"
        ),
        CheckConstraint("json_valid(source_summary) AND json_type(source_summary) = 'object'", name="ck_asset_sources_summary_object"),
        CheckConstraint("typeof(source_deleted) = 'integer' AND source_deleted IN (0, 1)", name="ck_asset_sources_deleted"),
        CheckConstraint("workflow_ref IS NULL OR trim(workflow_ref) <> ''", name="ck_asset_sources_workflow_ref"),
        CheckConstraint("external_reference IS NULL OR trim(external_reference) <> ''", name="ck_asset_sources_external_reference"),
        Index("ix_asset_sources_source", "source_asset_id", "result_asset_id"),
        Index("ix_asset_sources_source_file", "source_file_id", "result_asset_id"),
    )

    result_asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_asset_id: Mapped[int] = mapped_column(Integer)
    source_summary: Mapped[dict[str, object]] = mapped_column(JSON)
    source_deleted: Mapped[bool] = mapped_column(Boolean, server_default="0")
    source_file_id: Mapped[int | None] = mapped_column(Integer)
    frame_index: Mapped[int | None] = mapped_column(Integer)
    time_offset_s: Mapped[float | None] = mapped_column(REAL)
    workflow_ref: Mapped[str | None] = mapped_column(Text)
    external_reference: Mapped[str | None] = mapped_column(Text)
