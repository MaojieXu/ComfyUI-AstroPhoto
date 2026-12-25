"""Shared asset query, update and public result models."""

from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import MISSING, AfterValidator, Field, NonNegativeInt, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from ..core.constants import DEFAULT_PAGE_ITEM_COUNT, MAX_PAGE_ITEM_COUNT
from ..domain.assets import AssetMediaType, AssetOriginKind, AssetRoleKind, FrameTypeKind, PixelRepresentationKind
from ..domain.equipment import EquipmentTypeKind
from .equipment_common import (
    CursorPageResponse,
    EquipmentNotesValue,
    EquipmentProductNameValue,
    OpaqueCursorTokenValue,
    RecordRowVersionValue,
    UtcTimestampValue,
)
from .schema_models import ProtocolInputModel, ProtocolOutputModel, ResourceIdentifierValue, SortDirectionValue


def _validate_single_line_text(declared_text_value: str) -> str:
    """Require one line of text without embedded line breaks.

    Args:
        declared_text_value: Text value supplied to the schema field.
    """
    if len(declared_text_value.splitlines()) != 1:
        raise ValueError("Expected a single line")
    return declared_text_value


def _validate_optional_single_line_text(declared_text_value: str) -> str:
    """Allow empty text or require exactly one line.

    Args:
        declared_text_value: Optional text value supplied to the schema field.
    """
    if declared_text_value and len(declared_text_value.splitlines()) != 1:
        raise ValueError("Expected a single line")
    return declared_text_value


def _normalize_offset_timestamp(declared_timestamp_text: str) -> str:
    """Normalize an offset-aware ISO timestamp to UTC.

    Args:
        declared_timestamp_text: Timestamp text containing an explicit UTC offset.
    """
    try:
        parsed_datetime_value = datetime.fromisoformat(declared_timestamp_text.replace("Z", "+00:00"))
    except ValueError as invalid_timestamp_error:
        raise ValueError("Expected an ISO timestamp with a UTC offset") from invalid_timestamp_error
    if parsed_datetime_value.utcoffset() is None:
        raise ValueError("Expected an ISO timestamp with a UTC offset")
    return parsed_datetime_value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _validate_nonempty_unique_values(declared_value_collection: list[object]) -> list[object]:
    """Require at least one value and reject duplicates.

    Args:
        declared_value_collection: Values supplied to one list-valued filter.
    """
    if not declared_value_collection:
        raise ValueError("Expected at least one value")
    if len(set(declared_value_collection)) != len(declared_value_collection):
        raise ValueError("Duplicate values are not allowed")
    return declared_value_collection


type AssetCalibrationStateKind = Literal["calibrated", "uncalibrated", "undeclared"]
type AssetSortFieldName = Literal["name", "captured", "created", "updated", "exposure_s", "gain", "temperature_c"]
type AssetSearchViewMode = Literal["compact", "summary"]
type AssetFileReadStateKind = Literal["unchecked", "readable", "partial", "missing", "unavailable", "changed"]
type AssetRelationshipKind = Literal["derived_result"]
type AssetStatisticsGroupKind = Literal["filter", "frame_type_role"]
type PixelSampleTypeName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
type AssetDisplayNameValue = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=256),
    AfterValidator(_validate_single_line_text),
]
type AssetSearchTextValue = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=256),
    AfterValidator(_validate_optional_single_line_text),
]
type CaptureTargetNameValue = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=256),
    AfterValidator(_validate_single_line_text),
]
type RecordVersionValue = Annotated[int, Field(strict=True, gt=0)]
type NonNegativeIndexValue = Annotated[int, Field(strict=True, ge=0)]
type PositiveCountValue = Annotated[int, Field(strict=True, gt=0)]
type FiniteNumberValue = Annotated[float, Field(strict=True)]
type PositiveFiniteValue = Annotated[float, Field(strict=True, gt=0)]
type NonNegativeFiniteValue = Annotated[float, Field(strict=True, ge=0)]
type OffsetTimestampValue = Annotated[str, AfterValidator(_normalize_offset_timestamp)]
type ConfirmationTokenValue = Annotated[str, Field(pattern=r"\S")]
type OperationIdempotencyKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,128}$")]


class AssetFilterInput(ProtocolInputModel):
    """Normalized shared filters. Protocol adapters parse their wire formats first."""

    exposure_duration_seconds: PositiveFiniteValue | MISSING = Field(default=MISSING, alias="exposure_s")
    sensor_gain_value: FiniteNumberValue | MISSING = Field(default=MISSING, alias="gain")
    sensor_temperature_celsius: FiniteNumberValue | MISSING = Field(default=MISSING, alias="temperature_c")
    pixel_binning_factor: PositiveCountValue | MISSING = Field(default=MISSING, alias="bin")
    asset_identifier_values: list[ResourceIdentifierValue] | MISSING = Field(default=MISSING, alias="asset_ids")

    media_type_values: list[AssetMediaType] | MISSING = Field(default=MISSING, alias="media_type")
    frame_type_values: list[FrameTypeKind] | MISSING = Field(default=MISSING, alias="frame_type")
    asset_role_values: list[AssetRoleKind] | MISSING = Field(default=MISSING, alias="role")
    asset_origin_kind: AssetOriginKind | MISSING = Field(default=MISSING, alias="origin")
    calibration_state_values: list[AssetCalibrationStateKind] | MISSING = Field(
        default=MISSING,
        alias="calibration_state",
    )
    search_query_text: AssetSearchTextValue = Field(default="", alias="q")
    camera_profile_identifier: ResourceIdentifierValue | MISSING = Field(default=MISSING, alias="camera_id")
    primary_optics_id: ResourceIdentifierValue | MISSING = MISSING
    equipment_setup_id: ResourceIdentifierValue | MISSING = MISSING
    filter_profile_identifiers: list[ResourceIdentifierValue] | MISSING = Field(default=MISSING, alias="filter_id")
    captured_from_timestamp: OffsetTimestampValue | MISSING = Field(default=MISSING, alias="captured_from")
    captured_before_timestamp: OffsetTimestampValue | MISSING = Field(default=MISSING, alias="captured_before")

    @model_validator(mode="after")
    def validate_asset_filters(self) -> Self:
        """Require nonempty, unique values for list-valued asset filters."""
        for validated_filter_field in (
            "asset_identifier_values",
            "media_type_values",
            "frame_type_values",
            "asset_role_values",
            "calibration_state_values",
            "filter_profile_identifiers",
        ):
            filter_field_values = getattr(self, validated_filter_field)
            if filter_field_values is not MISSING:
                _validate_nonempty_unique_values(filter_field_values)
        if self.captured_from_timestamp is not MISSING and self.captured_before_timestamp is not MISSING:
            if self.captured_from_timestamp >= self.captured_before_timestamp:
                raise PydanticCustomError(
                    "invalid_capture_range",
                    "captured_from must be earlier than captured_before",
                    {"related_fields": ("captured_from", "captured_before")},
                )
        return self


class AssetPageQueryInput(AssetFilterInput):
    """Add asset ordering and pagination to shared asset filters."""

    sort_field_name: AssetSortFieldName = Field(default="created", alias="sort")
    sort_direction_value: SortDirectionValue = Field(default="desc", alias="direction")
    after_page_cursor: OpaqueCursorTokenValue | MISSING = Field(default=MISSING, alias="after")
    maximum_item_count: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT, alias="limit")


class AssetSearchPageQueryInput(AssetPageQueryInput):
    """MCP search projection, whose default page is intentionally compact."""

    search_view_mode: AssetSearchViewMode = Field(default="compact", alias="view")
    maximum_item_count: int = Field(default=10, ge=1, le=MAX_PAGE_ITEM_COUNT, alias="limit")


class AssetStatisticsQueryInput(AssetFilterInput):
    """Group asset statistics by a supported aggregate dimension."""

    statistics_grouping_kind: AssetStatisticsGroupKind | MISSING = Field(default=MISSING, alias="group_by")


class AssetFilePageQueryInput(ProtocolInputModel):
    """Select one page of managed files for a versioned asset."""

    expected_asset_version: RecordRowVersionValue = Field(alias="expected_version")
    after_page_cursor: OpaqueCursorTokenValue | MISSING = Field(default=MISSING, alias="after")
    start_file_position: NonNegativeIndexValue | MISSING = Field(default=MISSING, alias="start_position")
    maximum_item_count: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT, alias="limit")

    @model_validator(mode="after")
    def validate_exclusive_position(self) -> Self:
        """Reject simultaneous cursor and absolute start positions."""
        if self.after_page_cursor is not MISSING and self.start_file_position is not MISSING:
            raise PydanticCustomError("exclusive_position", "Use after or start_position, not both")
        return self


class AssetRelationPageQueryInput(ProtocolInputModel):
    """Select one page of asset-to-asset relationships."""

    relationship_kind_filter: AssetRelationshipKind | MISSING = Field(default=MISSING, alias="relation")
    after_page_cursor: OpaqueCursorTokenValue | MISSING = Field(default=MISSING, alias="after")
    maximum_item_count: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT, alias="limit")


class AssetSourcePageQueryInput(ProtocolInputModel):
    """Select one page of direct asset sources."""

    after_page_cursor: OpaqueCursorTokenValue | MISSING = Field(default=MISSING, alias="after")
    maximum_item_count: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT, alias="limit")


class CaptureMetadataInput(ProtocolInputModel):
    """Accept optional captured image metadata fields."""

    capture_target_name: CaptureTargetNameValue | None | MISSING = Field(default=MISSING, alias="target")
    captured_at_timestamp: OffsetTimestampValue | None | MISSING = Field(default=MISSING, alias="captured_at")
    exposure_duration_seconds: PositiveFiniteValue | None | MISSING = Field(default=MISSING, alias="exposure_s")
    sensor_gain_value: FiniteNumberValue | None | MISSING = Field(default=MISSING, alias="gain")
    sensor_offset_value: FiniteNumberValue | None | MISSING = Field(default=MISSING, alias="offset")
    sensitivity_iso_value: PositiveCountValue | None | MISSING = Field(default=MISSING, alias="iso")
    sensor_temperature_celsius: FiniteNumberValue | None | MISSING = Field(default=MISSING, alias="temperature_c")
    pixel_binning_factor: PositiveCountValue | None | MISSING = Field(default=MISSING, alias="bin")
    focal_length_millimeters: PositiveFiniteValue | None | MISSING = Field(default=MISSING, alias="focal_length_mm")
    relative_aperture_number: PositiveFiniteValue | None | MISSING = Field(default=MISSING, alias="f_number")


class CaptureMetadataRecord(ProtocolOutputModel):
    """Expose known captured image metadata fields."""

    capture_target_name: CaptureTargetNameValue | MISSING = Field(default=MISSING, alias="target")
    captured_at_timestamp: UtcTimestampValue | MISSING = Field(default=MISSING, alias="captured_at")
    exposure_duration_seconds: PositiveFiniteValue | MISSING = Field(default=MISSING, alias="exposure_s")
    sensor_gain_value: FiniteNumberValue | MISSING = Field(default=MISSING, alias="gain")
    sensor_offset_value: FiniteNumberValue | MISSING = Field(default=MISSING, alias="offset")
    sensitivity_iso_value: PositiveCountValue | MISSING = Field(default=MISSING, alias="iso")
    sensor_temperature_celsius: FiniteNumberValue | MISSING = Field(default=MISSING, alias="temperature_c")
    pixel_binning_factor: PositiveCountValue | MISSING = Field(default=MISSING, alias="bin")
    focal_length_millimeters: PositiveFiniteValue | MISSING = Field(default=MISSING, alias="focal_length_mm")
    relative_aperture_number: PositiveFiniteValue | MISSING = Field(default=MISSING, alias="f_number")


class EquipmentDeviceVersionReference(ProtocolInputModel):
    """Identify one versioned equipment device."""

    equipment_profile_identifier: ResourceIdentifierValue = Field(alias="id")
    equipment_row_version: RecordRowVersionValue = Field(alias="row_version")


class EquipmentAssociationBasisInput(ProtocolInputModel):
    """Record the setup and device versions used for an association change."""

    setup_row_version: RecordRowVersionValue | MISSING = Field(default=MISSING, alias="setup_version")
    device_version_references: list[EquipmentDeviceVersionReference] = Field(alias="devices")

    @model_validator(mode="after")
    def validate_unique_devices(self) -> Self:
        """Reject duplicate equipment references in one basis snapshot."""
        device_identifier_values = [
            device_reference_item.equipment_profile_identifier
            for device_reference_item in self.device_version_references
        ]
        if len(device_identifier_values) != len(set(device_identifier_values)):
            raise ValueError("Device references must be unique")
        return self


class AssetMetadataPatchInput(ProtocolInputModel):
    """Validate an asset metadata update with revision protection."""

    expected_asset_version: RecordRowVersionValue = Field(alias="expected_version")
    asset_display_name: AssetDisplayNameValue | MISSING = Field(default=MISSING, alias="name")
    asset_notes_text: EquipmentNotesValue | MISSING = Field(default=MISSING, alias="notes")
    asset_frame_type: FrameTypeKind | None | MISSING = Field(default=MISSING, alias="frame_type")
    asset_role_kind: AssetRoleKind | MISSING = Field(default=MISSING, alias="role")
    is_asset_calibrated: bool | None | MISSING = Field(default=MISSING, alias="is_calibrated")
    capture_metadata_fields: CaptureMetadataInput | MISSING = Field(default=MISSING, alias="capture_fields")
    camera_profile_identifier: ResourceIdentifierValue | None | MISSING = Field(default=MISSING, alias="camera_id")
    primary_optics_id: ResourceIdentifierValue | None | MISSING = MISSING
    equipment_setup_id: ResourceIdentifierValue | None | MISSING = MISSING
    filter_profile_identifier: ResourceIdentifierValue | None | MISSING = Field(default=MISSING, alias="filter_id")
    equipment_association_basis: EquipmentAssociationBasisInput | MISSING = Field(
        default=MISSING,
        alias="equipment_basis",
    )
    is_historical_capture: bool = Field(default=False, alias="historical")

    @model_validator(mode="after")
    def validate_asset_changes(self) -> Self:
        """Validate declared changes and equipment-basis requirements."""
        declared_asset_change_fields = self.model_fields_set.intersection(
            AssetMetadataPatchInput.model_fields
        ) - {
            "expected_asset_version",
            "equipment_association_basis",
            "is_historical_capture",
        }
        if (
            self.capture_metadata_fields is not MISSING
            and not self.capture_metadata_fields.model_fields_set
        ):
            declared_asset_change_fields.discard("capture_metadata_fields")
        if not declared_asset_change_fields:
            raise PydanticCustomError("empty_patch", "Provide an asset change")
        equipment_association_fields = {
            "camera_profile_identifier",
            "primary_optics_id",
            "equipment_setup_id",
            "filter_profile_identifier",
        }
        if (
            declared_asset_change_fields.intersection(equipment_association_fields)
            and self.equipment_association_basis is MISSING
        ):
            raise PydanticCustomError("equipment_basis_required", "Changing equipment associations requires equipment_basis")
        if (
            self.equipment_association_basis is not MISSING
            and not declared_asset_change_fields.intersection(equipment_association_fields)
        ):
            raise PydanticCustomError("unexpected_equipment_basis", "equipment_basis requires an equipment change")
        if self.is_historical_capture and self.equipment_association_basis is MISSING:
            raise PydanticCustomError("equipment_basis_required", "Historical selection requires equipment_basis")
        return self


class AssetFramePatchInput(ProtocolInputModel):
    """Update the exclusion flag for one sequence frame."""

    expected_asset_version: RecordRowVersionValue = Field(alias="expected_version")
    is_frame_excluded: bool = Field(alias="excluded")


class AssetDeletionInput(ProtocolInputModel):
    """Confirm deletion of one versioned asset."""

    expected_asset_version: RecordRowVersionValue = Field(alias="expected_version")
    deletion_confirmation_token: ConfirmationTokenValue = Field(alias="confirmation")
    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")


class AssetFileMatchRecord(ProtocolOutputModel):
    """Identify the first managed file matching an asset search."""

    matched_file_identifier: ResourceIdentifierValue = Field(alias="file_id")
    file_position_index: NonNegativeIndexValue = Field(alias="position")
    matched_file_name: str = Field(alias="name")
    stored_file_name: str = Field(alias="stored_filename")


class AssetSummaryRecord(ProtocolOutputModel):
    """Summarize one asset and its aggregated file metadata."""

    asset_record_identifier: ResourceIdentifierValue = Field(alias="id")
    asset_display_name: AssetDisplayNameValue = Field(alias="name")
    asset_media_type: AssetMediaType = Field(alias="media_type")
    asset_role_kind: AssetRoleKind = Field(alias="role")
    is_asset_calibrated: bool | None = Field(alias="is_calibrated")
    asset_frame_type: FrameTypeKind | None = Field(alias="frame_type")
    asset_origin_kind: AssetOriginKind = Field(alias="origin")
    asset_row_version: RecordRowVersionValue = Field(alias="row_version")
    asset_file_count: NonNegativeInt = Field(alias="file_count")
    source_node_type: Literal["AstroPhotoImageSource"] | MISSING = MISSING
    excluded_file_count: NonNegativeInt = Field(alias="excluded_count")
    created_at_utc: UtcTimestampValue
    updated_at_utc: UtcTimestampValue
    capture_target_name: CaptureTargetNameValue | None = Field(alias="target")
    captured_at_timestamp: UtcTimestampValue | None = Field(alias="captured_at")
    filter_profile_identifier: ResourceIdentifierValue | None = Field(alias="filter_id")
    sensor_gain_value: FiniteNumberValue | None = Field(alias="gain")
    sensor_temperature_celsius: FiniteNumberValue | None = Field(alias="temperature_c")
    pixel_binning_factor: PositiveCountValue | None = Field(alias="bin")
    primary_optics_name: str | None
    camera_profile_name: str | None = Field(alias="camera_name")
    filter_profile_name: str | None = Field(alias="filter_name")
    exposure_duration_seconds: PositiveFiniteValue | None = Field(alias="exposure_s")
    total_exposure_seconds: FiniteNumberValue | None = Field(alias="total_exposure_s")
    unexcluded_exposure_seconds: FiniteNumberValue | None = Field(alias="unexcluded_exposure_s")
    file_match_record: AssetFileMatchRecord | None = Field(alias="match")


class AssetPageResponse(CursorPageResponse[AssetSummaryRecord]):
    """Return one cursor-paginated page of asset summaries."""


class AssetSetupSnapshotRecord(ProtocolOutputModel):
    """Identify one setup version captured by an asset."""

    setup_profile_identifier: ResourceIdentifierValue = Field(alias="id")
    setup_display_name: AssetDisplayNameValue = Field(alias="name")
    setup_row_version: RecordRowVersionValue = Field(alias="row_version")


class EquipmentMemberSnapshotRecord(ProtocolOutputModel):
    """Describe one setup member version captured by an asset."""

    equipment_profile_identifier: ResourceIdentifierValue = Field(alias="id")
    equipment_type_kind: EquipmentTypeKind = Field(alias="equipment_type")
    equipment_display_name: AssetDisplayNameValue = Field(alias="name")
    product_name_text: EquipmentProductNameValue = Field(alias="product_name")
    equipment_row_version: RecordRowVersionValue = Field(alias="row_version")
    member_position_index: NonNegativeIndexValue = Field(alias="position")
    color_filter_array_pattern: str | MISSING = Field(default=MISSING, alias="cfa_pattern")


class AssetEquipmentSnapshotRecord(ProtocolOutputModel):
    """Capture the equipment setup and members associated with an asset."""

    setup_snapshot_record: AssetSetupSnapshotRecord | None = Field(alias="setup")
    member_snapshot_records: list[EquipmentMemberSnapshotRecord] = Field(alias="members")


class AssetDetailRecord(AssetSummaryRecord):
    """Expose full asset metadata, capture fields, and stored-file state."""

    asset_notes_text: EquipmentNotesValue = Field(alias="notes")
    camera_profile_identifier: ResourceIdentifierValue | None = Field(alias="camera_id")
    primary_optics_id: ResourceIdentifierValue | None
    equipment_setup_id: ResourceIdentifierValue | None
    capture_metadata_record: CaptureMetadataRecord = Field(alias="capture_fields")
    equipment_association_snapshot: AssetEquipmentSnapshotRecord | None = Field(alias="equipment_snapshot")
    file_read_state_kind: AssetFileReadStateKind = Field(alias="read_state")
    total_size_bytes: NonNegativeInt = Field(alias="size_bytes")


class ManagedFileMediaMetadata(ProtocolOutputModel):
    """Expose decoded media properties for one managed file."""

    image_width_pixels: PositiveCountValue | None = Field(alias="width")
    image_height_pixels: PositiveCountValue | None = Field(alias="height")
    image_channel_count: PositiveCountValue | None = Field(alias="channels")
    sample_bit_depth: PositiveCountValue | None = Field(alias="bit_depth")
    pixel_representation_kind: PixelRepresentationKind = Field(alias="pixel_representation")
    pixel_sample_type_name: PixelSampleTypeName | None = Field(alias="sample_type")


class FileConversionRecord(ProtocolOutputModel):
    """Describe how a managed file was converted to its stored format."""

    source_file_format: str = Field(alias="source_format")
    conversion_method_name: str = Field(alias="conversion_method")
    decoder_program_name: str | None = Field(default=None, alias="decoder_name")
    decoder_program_version: str | None = Field(default=None, alias="decoder_version")


class ManagedFileSummaryRecord(ProtocolOutputModel):
    """Summarize one managed file owned by an asset."""

    managed_file_identifier: ResourceIdentifierValue = Field(alias="file_id")
    file_position_index: NonNegativeIndexValue = Field(alias="position")
    file_display_name: str = Field(alias="name")
    stored_file_name: str = Field(alias="stored_filename")
    stored_file_format: str = Field(alias="file_format")
    file_size_bytes: PositiveCountValue = Field(alias="size_bytes")
    file_read_state_kind: AssetFileReadStateKind = Field(alias="read_state")
    media_metadata_record: ManagedFileMediaMetadata = Field(alias="media_properties")
    file_conversion_record: FileConversionRecord = Field(alias="conversion")
    is_frame_excluded: bool | MISSING = Field(default=MISSING, alias="excluded")


class ManagedFilePageResponse(ProtocolOutputModel):
    """Return one cursor-paginated page of managed files."""

    asset_record_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    asset_row_version: RecordRowVersionValue = Field(alias="row_version")
    total_file_count: NonNegativeInt = Field(alias="total")
    excluded_file_count: NonNegativeInt = Field(alias="excluded_count")
    managed_file_records: list[ManagedFileSummaryRecord] = Field(alias="items")
    next_page_cursor: OpaqueCursorTokenValue | None = Field(alias="next_cursor")


class AssetReferenceRecord(ProtocolOutputModel):
    """Identify one asset referenced by another object."""

    asset_relationship_kind: Literal["derived_result"] = Field(alias="relation")
    asset_record_identifier: ResourceIdentifierValue = Field(alias="id")
    asset_display_name: AssetDisplayNameValue = Field(alias="name")


class AssetReferencePageResponse(ProtocolOutputModel):
    """Return grouped counts and one page of asset references."""

    asset_record_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    asset_row_version: RecordRowVersionValue = Field(alias="row_version")
    reference_counts_by_relationship: dict[AssetRelationshipKind, NonNegativeInt] = Field(alias="counts")
    asset_reference_records: list[AssetReferenceRecord] = Field(alias="items")
    total_reference_count: NonNegativeInt = Field(alias="total")
    next_page_cursor: OpaqueCursorTokenValue | None = Field(alias="next_cursor")


class AssetSourceSummaryRecord(ProtocolOutputModel):
    """Describe one direct source contributing to an asset."""

    source_position_index: NonNegativeIndexValue = Field(alias="position")
    source_asset_id: ResourceIdentifierValue
    source_display_name: AssetDisplayNameValue = Field(alias="name")
    source_media_type: AssetMediaType = Field(alias="media_type")
    source_row_version: RecordRowVersionValue = Field(alias="row_version")
    is_source_deleted: bool = Field(alias="source_deleted")
    source_file_id: ResourceIdentifierValue | MISSING = MISSING
    source_frame_index: NonNegativeIndexValue | MISSING = Field(default=MISSING, alias="frame_index")
    time_offset_seconds: NonNegativeFiniteValue | MISSING = Field(default=MISSING, alias="time_offset_s")
    workflow_reference_key: str | MISSING = Field(default=MISSING, alias="workflow_ref")
    external_reference_text: str | MISSING = Field(default=MISSING, alias="external_reference")


class AssetSourcePageResponse(ProtocolOutputModel):
    """Return one cursor-paginated page of asset sources."""

    asset_record_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    asset_source_records: list[AssetSourceSummaryRecord] = Field(alias="items")
    total_source_count: NonNegativeInt = Field(alias="total")
    next_page_cursor: OpaqueCursorTokenValue | None = Field(alias="next_cursor")


class AssetStatisticsTotalsRecord(ProtocolOutputModel):
    """Aggregate inventory and exposure facts for asset statistics."""

    registered_asset_count: NonNegativeInt = Field(alias="asset_count")
    managed_file_count: NonNegativeInt = Field(alias="file_count")
    excluded_file_count: NonNegativeInt = Field(alias="excluded_count")
    total_size_bytes: NonNegativeInt = Field(alias="size_bytes")
    total_exposure_seconds: FiniteNumberValue | None = Field(alias="total_exposure_s")
    unexcluded_exposure_seconds: FiniteNumberValue | None = Field(alias="unexcluded_exposure_s")
    unknown_exposure_count: NonNegativeInt


class FilterStatisticsGroupRecord(AssetStatisticsTotalsRecord):
    """Aggregate statistics for one filter group."""

    filter_profile_identifier: ResourceIdentifierValue | None = Field(alias="filter_id")
    filter_profile_name: AssetDisplayNameValue | None = Field(alias="filter_name")


class FrameRoleStatisticsRecord(AssetStatisticsTotalsRecord):
    """Aggregate statistics for one frame-type and role group."""

    asset_frame_type: FrameTypeKind | None = Field(alias="frame_type")
    asset_role_kind: AssetRoleKind = Field(alias="role")


class AssetStatisticsResponse(ProtocolOutputModel):
    """Return overall and grouped asset statistics."""

    statistics_totals_record: AssetStatisticsTotalsRecord = Field(alias="totals")
    statistics_group_records: list[FilterStatisticsGroupRecord | FrameRoleStatisticsRecord] = Field(alias="groups")


class AssetDeletionImpactRecord(ProtocolOutputModel):
    """Report blockers and dependencies before deleting an asset."""

    asset_record_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    asset_row_version: RecordRowVersionValue = Field(alias="row_version")
    is_deletion_allowed: bool = Field(alias="allowed")
    managed_file_count: NonNegativeInt
    estimated_release_bytes: NonNegativeInt = Field(alias="estimated_bytes")
    deletion_blocker_reasons: list[str] = Field(alias="blockers")
    affected_result_identifiers: list[ResourceIdentifierValue] = Field(alias="affected_results")
    asset_reference_records: list[AssetReferenceRecord] = Field(alias="references")
    missing_file_ids: list[ResourceIdentifierValue]
    deletion_confirmation_token: ConfirmationTokenValue | MISSING = Field(default=MISSING, alias="confirmation")


class FrameDeletionImpactRecord(ProtocolOutputModel):
    """Report blockers and remaining frames before deleting a file."""

    asset_record_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    managed_file_identifier: ResourceIdentifierValue = Field(alias="file_id")
    asset_row_version: RecordRowVersionValue = Field(alias="row_version")
    remaining_file_count: NonNegativeInt = Field(alias="remaining_count")
    is_asset_deletion_required: bool = Field(alias="requires_asset_delete")
    is_file_missing: bool = Field(alias="missing")
    is_deletion_allowed: bool = Field(alias="allowed")
    deletion_blocker_reasons: list[str] = Field(alias="blockers")
    deletion_confirmation_token: ConfirmationTokenValue | MISSING = Field(default=MISSING, alias="confirmation")


class FrameExclusionChangeRecord(ProtocolOutputModel):
    """Report the resulting exclusion state of one frame."""

    asset_record_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    managed_file_identifier: ResourceIdentifierValue = Field(alias="file_id")
    asset_row_version: RecordRowVersionValue = Field(alias="row_version")
    is_frame_excluded: bool = Field(alias="excluded")
    excluded_file_count: NonNegativeInt = Field(alias="excluded_count")


class FrameDeletionReceiptRecord(ProtocolOutputModel):
    """Report completion state for deleting one sequence frame."""

    media_operation_identifier: ResourceIdentifierValue = Field(alias="operation_id")
    asset_record_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    managed_file_identifier: ResourceIdentifierValue = Field(alias="file_id")
    asset_row_version: RecordRowVersionValue = Field(alias="row_version")
    asset_file_count: NonNegativeInt = Field(alias="file_count")
    excluded_file_count: NonNegativeInt = Field(alias="excluded_count")
    is_cleanup_pending: bool = Field(alias="cleanup_pending")
    released_storage_bytes: NonNegativeInt | MISSING = Field(default=MISSING, alias="released_bytes")


class AssetDeletionReceiptRecord(ProtocolOutputModel):
    """Report completion state for deleting one asset."""

    media_operation_identifier: ResourceIdentifierValue = Field(alias="operation_id")
    asset_record_identifier: ResourceIdentifierValue = Field(alias="id")
    is_asset_deleted: bool = Field(alias="deleted")
    managed_file_count: NonNegativeInt
    is_cleanup_pending: bool = Field(alias="cleanup_pending")
    released_storage_bytes: NonNegativeInt | MISSING = Field(default=MISSING, alias="released_bytes")


class ResolvedManagedFileRecord(ProtocolOutputModel):
    """Identify one resolved managed file and its sequence position."""

    managed_file_identifier: ResourceIdentifierValue = Field(alias="file_id")
    file_position_index: NonNegativeInt = Field(alias="position")
    file_name_text: str = Field(alias="filename")


class ResolvedAssetFilesRecord(ProtocolOutputModel):
    """Resolve all owned files of one asset to a host directory."""

    asset_record_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    asset_row_version: RecordRowVersionValue = Field(alias="row_version")
    resolved_directory_path: str = Field(alias="directory")
    resolved_file_records: list[ResolvedManagedFileRecord] = Field(alias="files")


class OpenFolderResult(ProtocolOutputModel):
    """Report whether an asset folder was opened."""

    asset_record_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    is_folder_opened: bool = Field(alias="opened")
