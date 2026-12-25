"""Shared asset query, update and public result models."""

from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import MISSING, AfterValidator, Field, NonNegativeInt, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from ..core.constants import DEFAULT_PAGE_ITEM_COUNT, MAX_PAGE_ITEM_COUNT
from ..domain.assets import AssetMediaType, AssetOriginKind, AssetRoleKind, FrameTypeKind, PixelRepresentationKind
from ..domain.equipment import EquipmentTypeKind
from .schema_models import InputModel, OutputModel, ResourceId, SortDirection
from .equipment_common import Notes, OpaqueToken, Page, ProductName, RowVersion, UtcTimestamp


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


CalibrationState = Literal["calibrated", "uncalibrated", "undeclared"]
AssetSort = Literal["name", "captured", "created", "updated", "exposure_s", "gain", "temperature_c"]
AssetSearchView = Literal["compact", "summary"]
AssetReadState = Literal["unchecked", "readable", "partial", "missing", "unavailable", "changed"]
AssetRelation = Literal["derived_result"]
StatisticsGroup = Literal["filter", "frame_type_role"]
SampleType = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
AssetName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256), AfterValidator(_validate_single_line_text)]
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=256), AfterValidator(_validate_optional_single_line_text)]
AssetTarget = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256), AfterValidator(_validate_single_line_text)]
Version = Annotated[int, Field(strict=True, gt=0)]
NonNegativeIndex = Annotated[int, Field(strict=True, ge=0)]
PositiveCount = Annotated[int, Field(strict=True, gt=0)]
FiniteNumber = Annotated[float, Field(strict=True)]
PositiveFinite = Annotated[float, Field(strict=True, gt=0)]
NonNegativeFinite = Annotated[float, Field(strict=True, ge=0)]
OffsetTimestamp = Annotated[str, AfterValidator(_normalize_offset_timestamp)]
Confirmation = Annotated[str, Field(pattern=r"\S")]
IdempotencyKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,128}$")]


class AssetFilters(InputModel):
    """Normalized shared filters. Protocol adapters parse their wire formats first."""

    exposure_s: PositiveFinite | MISSING = MISSING
    gain: FiniteNumber | MISSING = MISSING
    temperature_c: FiniteNumber | MISSING = MISSING
    bin: PositiveCount | MISSING = MISSING
    asset_ids: list[ResourceId] | MISSING = MISSING

    media_type: list[AssetMediaType] | MISSING = MISSING
    frame_type: list[FrameTypeKind] | MISSING = MISSING
    role: list[AssetRoleKind] | MISSING = MISSING
    origin: AssetOriginKind | MISSING = MISSING
    calibration_state: list[CalibrationState] | MISSING = MISSING
    q: SearchText = ""
    camera_id: ResourceId | MISSING = MISSING
    primary_optics_id: ResourceId | MISSING = MISSING
    equipment_setup_id: ResourceId | MISSING = MISSING
    filter_id: list[ResourceId] | MISSING = MISSING
    captured_from: OffsetTimestamp | MISSING = MISSING
    captured_before: OffsetTimestamp | MISSING = MISSING

    @model_validator(mode="after")
    def validate_asset_filters(self) -> Self:
        """Require nonempty, unique values for list-valued asset filters."""
        for validated_filter_field in (
            "asset_ids",
            "media_type",
            "frame_type",
            "role",
            "calibration_state",
            "filter_id",
        ):
            filter_field_values = getattr(self, validated_filter_field)
            if filter_field_values is not MISSING:
                _validate_nonempty_unique_values(filter_field_values)
        if self.captured_from is not MISSING and self.captured_before is not MISSING:
            if self.captured_from >= self.captured_before:
                raise PydanticCustomError(
                    "invalid_capture_range",
                    "captured_from must be earlier than captured_before",
                    {"related_fields": ("captured_from", "captured_before")},
                )
        return self


class AssetQuery(AssetFilters):
    """Add asset ordering and pagination to shared asset filters."""

    sort: AssetSort = "created"
    direction: SortDirection = "desc"
    after: OpaqueToken | MISSING = MISSING
    limit: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT)


class AssetSearchQuery(AssetQuery):
    """MCP search projection, whose default page is intentionally compact."""

    view: AssetSearchView = "compact"
    limit: int = Field(default=10, ge=1, le=MAX_PAGE_ITEM_COUNT)


class AssetStatisticsQuery(AssetFilters):
    """Group asset statistics by a supported aggregate dimension."""

    group_by: StatisticsGroup | MISSING = MISSING


class FileQuery(InputModel):
    """Select one page of managed files for a versioned asset."""

    expected_version: RowVersion
    after: OpaqueToken | MISSING = MISSING
    start_position: NonNegativeIndex | MISSING = MISSING
    limit: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT)

    @model_validator(mode="after")
    def validate_exclusive_position(self) -> Self:
        """Reject simultaneous cursor and absolute start positions."""
        if self.after is not MISSING and self.start_position is not MISSING:
            raise PydanticCustomError("exclusive_position", "Use after or start_position, not both")
        return self


class RelationQuery(InputModel):
    """Select one page of asset-to-asset relationships."""

    relation: AssetRelation | MISSING = MISSING
    after: OpaqueToken | MISSING = MISSING
    limit: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT)


class SourceQuery(InputModel):
    """Select one page of direct asset sources."""

    after: OpaqueToken | MISSING = MISSING
    limit: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT)


class CaptureFieldsInput(InputModel):
    """Accept optional captured image metadata fields."""

    target: AssetTarget | None | MISSING = MISSING
    captured_at: OffsetTimestamp | None | MISSING = MISSING
    exposure_s: PositiveFinite | None | MISSING = MISSING
    gain: FiniteNumber | None | MISSING = MISSING
    offset: FiniteNumber | None | MISSING = MISSING
    iso: PositiveCount | None | MISSING = MISSING
    temperature_c: FiniteNumber | None | MISSING = MISSING
    bin: PositiveCount | None | MISSING = MISSING
    focal_length_mm: PositiveFinite | None | MISSING = MISSING
    f_number: PositiveFinite | None | MISSING = MISSING


class CaptureFieldsOutput(OutputModel):
    """Expose known captured image metadata fields."""

    target: AssetTarget | MISSING = MISSING
    captured_at: UtcTimestamp | MISSING = MISSING
    exposure_s: PositiveFinite | MISSING = MISSING
    gain: FiniteNumber | MISSING = MISSING
    offset: FiniteNumber | MISSING = MISSING
    iso: PositiveCount | MISSING = MISSING
    temperature_c: FiniteNumber | MISSING = MISSING
    bin: PositiveCount | MISSING = MISSING
    focal_length_mm: PositiveFinite | MISSING = MISSING
    f_number: PositiveFinite | MISSING = MISSING


class EquipmentDeviceVersion(InputModel):
    """Identify one versioned equipment device."""

    id: ResourceId
    row_version: RowVersion


class EquipmentBasis(InputModel):
    """Record the setup and device versions used for an association change."""

    setup_version: RowVersion | MISSING = MISSING
    devices: list[EquipmentDeviceVersion]

    @model_validator(mode="after")
    def validate_unique_devices(self) -> Self:
        """Reject duplicate equipment references in one basis snapshot."""
        device_identifier_values = [
            device_reference_item.id for device_reference_item in self.devices
        ]
        if len(device_identifier_values) != len(set(device_identifier_values)):
            raise ValueError("Device references must be unique")
        return self


class AssetPatch(InputModel):
    """Validate an asset metadata update with revision protection."""

    expected_version: RowVersion
    name: AssetName | MISSING = MISSING
    notes: Notes | MISSING = MISSING
    frame_type: FrameTypeKind | None | MISSING = MISSING
    role: AssetRoleKind | MISSING = MISSING
    is_calibrated: bool | None | MISSING = MISSING
    capture_fields: CaptureFieldsInput | MISSING = MISSING
    camera_id: ResourceId | None | MISSING = MISSING
    primary_optics_id: ResourceId | None | MISSING = MISSING
    equipment_setup_id: ResourceId | None | MISSING = MISSING
    filter_id: ResourceId | None | MISSING = MISSING
    equipment_basis: EquipmentBasis | MISSING = MISSING
    historical: bool = False

    @model_validator(mode="after")
    def validate_asset_changes(self) -> Self:
        """Validate declared changes and equipment-basis requirements."""
        declared_asset_change_fields = self.model_fields_set.intersection(
            AssetPatch.model_fields
        ) - {
            "expected_version",
            "equipment_basis",
            "historical",
        }
        if self.capture_fields is not MISSING and not self.capture_fields.model_fields_set:
            declared_asset_change_fields.discard("capture_fields")
        if not declared_asset_change_fields:
            raise PydanticCustomError("empty_patch", "Provide an asset change")
        equipment_association_fields = {
            "camera_id",
            "primary_optics_id",
            "equipment_setup_id",
            "filter_id",
        }
        if (
            declared_asset_change_fields.intersection(equipment_association_fields)
            and self.equipment_basis is MISSING
        ):
            raise PydanticCustomError("equipment_basis_required", "Changing equipment associations requires equipment_basis")
        if (
            self.equipment_basis is not MISSING
            and not declared_asset_change_fields.intersection(equipment_association_fields)
        ):
            raise PydanticCustomError("unexpected_equipment_basis", "equipment_basis requires an equipment change")
        if self.historical and self.equipment_basis is MISSING:
            raise PydanticCustomError("equipment_basis_required", "Historical selection requires equipment_basis")
        return self


class FramePatch(InputModel):
    """Update the exclusion flag for one sequence frame."""

    expected_version: RowVersion
    excluded: bool


class DeleteInput(InputModel):
    """Confirm deletion of one versioned asset."""

    expected_version: RowVersion
    confirmation: Confirmation
    idempotency_key: IdempotencyKey


class AssetMatch(OutputModel):
    """Identify the first managed file matching an asset search."""

    file_id: ResourceId
    position: NonNegativeIndex
    name: str
    stored_filename: str


class AssetSummary(OutputModel):
    """Summarize one asset and its aggregated file metadata."""

    id: ResourceId
    name: AssetName
    media_type: AssetMediaType
    role: AssetRoleKind
    is_calibrated: bool | None
    frame_type: FrameTypeKind | None
    origin: AssetOriginKind
    row_version: RowVersion
    file_count: NonNegativeInt
    source_node_type: Literal["AstroPhotoImageSource"] | MISSING = MISSING
    excluded_count: NonNegativeInt
    created_at_utc: UtcTimestamp
    updated_at_utc: UtcTimestamp
    target: AssetTarget | None
    captured_at: UtcTimestamp | None
    filter_id: ResourceId | None
    gain: FiniteNumber | None
    temperature_c: FiniteNumber | None
    bin: PositiveCount | None
    primary_optics_name: str | None
    camera_name: str | None
    filter_name: str | None
    exposure_s: PositiveFinite | None
    total_exposure_s: FiniteNumber | None
    unexcluded_exposure_s: FiniteNumber | None
    match: AssetMatch | None


AssetPage = Page[AssetSummary]


class SetupSnapshot(OutputModel):
    """Identify one setup version captured by an asset."""

    id: ResourceId
    name: AssetName
    row_version: RowVersion


class EquipmentMemberSnapshot(OutputModel):
    """Describe one setup member version captured by an asset."""

    id: ResourceId
    equipment_type: EquipmentTypeKind
    name: AssetName
    product_name: ProductName
    row_version: RowVersion
    position: NonNegativeIndex
    cfa_pattern: str | MISSING = MISSING


class EquipmentSnapshot(OutputModel):
    """Capture the equipment setup and members associated with an asset."""

    setup: SetupSnapshot | None
    members: list[EquipmentMemberSnapshot]


class AssetDetail(AssetSummary):
    """Expose full asset metadata, capture fields, and stored-file state."""

    notes: Notes
    camera_id: ResourceId | None
    primary_optics_id: ResourceId | None
    equipment_setup_id: ResourceId | None
    capture_fields: CaptureFieldsOutput
    equipment_snapshot: EquipmentSnapshot | None
    read_state: AssetReadState
    size_bytes: NonNegativeInt


class FileMediaProperties(OutputModel):
    """Expose decoded media properties for one managed file."""

    width: PositiveCount | None
    height: PositiveCount | None
    channels: PositiveCount | None
    bit_depth: PositiveCount | None
    pixel_representation: PixelRepresentationKind
    sample_type: SampleType | None


class ConversionInfo(OutputModel):
    """Describe how a managed file was converted to its stored format."""

    source_format: str
    conversion_method: str
    decoder_name: str | None = None
    decoder_version: str | None = None


class ManagedFileSummary(OutputModel):
    """Summarize one managed file owned by an asset."""

    file_id: ResourceId
    position: NonNegativeIndex
    name: str
    stored_filename: str
    file_format: str
    size_bytes: PositiveCount
    read_state: AssetReadState
    media_properties: FileMediaProperties
    conversion: ConversionInfo
    excluded: bool | MISSING = MISSING


class FilePage(OutputModel):
    """Return one cursor-paginated page of managed files."""

    asset_id: ResourceId
    row_version: RowVersion
    total: NonNegativeInt
    excluded_count: NonNegativeInt
    items: list[ManagedFileSummary]
    next_cursor: str | None


class AssetReference(OutputModel):
    """Identify one asset referenced by another object."""

    relation: Literal["derived_result"]
    id: ResourceId
    name: AssetName


class ReferencePage(OutputModel):
    """Return grouped counts and one page of asset references."""

    asset_id: ResourceId
    row_version: RowVersion
    counts: dict[AssetRelation, NonNegativeInt]
    items: list[AssetReference]
    total: NonNegativeInt
    next_cursor: str | None


class AssetSourceSummary(OutputModel):
    """Describe one direct source contributing to an asset."""

    position: NonNegativeIndex
    source_asset_id: ResourceId
    name: AssetName
    media_type: AssetMediaType
    row_version: RowVersion
    source_deleted: bool
    source_file_id: ResourceId | MISSING = MISSING
    frame_index: NonNegativeIndex | MISSING = MISSING
    time_offset_s: NonNegativeFinite | MISSING = MISSING
    workflow_ref: str | MISSING = MISSING
    external_reference: str | MISSING = MISSING


class SourcePage(OutputModel):
    """Return one cursor-paginated page of asset sources."""

    asset_id: ResourceId
    items: list[AssetSourceSummary]
    total: NonNegativeInt
    next_cursor: str | None


class AssetStatisticsTotal(OutputModel):
    """Aggregate inventory and exposure facts for asset statistics."""

    asset_count: NonNegativeInt
    file_count: NonNegativeInt
    excluded_count: NonNegativeInt
    size_bytes: NonNegativeInt
    total_exposure_s: FiniteNumber | None
    unexcluded_exposure_s: FiniteNumber | None
    unknown_exposure_count: NonNegativeInt


class AssetStatisticsGroup(AssetStatisticsTotal):
    """Aggregate statistics for one filter group."""

    filter_id: ResourceId | None
    filter_name: AssetName | None


class FrameRoleStatistics(AssetStatisticsTotal):
    """Aggregate statistics for one frame-type and role group."""

    frame_type: FrameTypeKind | None
    role: AssetRoleKind


class AssetStatistics(OutputModel):
    """Return overall and grouped asset statistics."""

    totals: AssetStatisticsTotal
    groups: list[AssetStatisticsGroup | FrameRoleStatistics]


class AssetDeletionImpact(OutputModel):
    """Report blockers and dependencies before deleting an asset."""

    asset_id: ResourceId
    row_version: RowVersion
    allowed: bool
    managed_file_count: NonNegativeInt
    estimated_bytes: NonNegativeInt
    blockers: list[str]
    affected_results: list[ResourceId]
    references: list[AssetReference]
    missing_file_ids: list[ResourceId]
    confirmation: Confirmation | MISSING = MISSING


class FrameDeletionImpact(OutputModel):
    """Report blockers and remaining frames before deleting a file."""

    asset_id: ResourceId
    file_id: ResourceId
    row_version: RowVersion
    remaining_count: NonNegativeInt
    requires_asset_delete: bool
    missing: bool
    allowed: bool
    blockers: list[str]
    confirmation: Confirmation | MISSING = MISSING


class FrameChange(OutputModel):
    """Report the resulting exclusion state of one frame."""

    asset_id: ResourceId
    file_id: ResourceId
    row_version: RowVersion
    excluded: bool
    excluded_count: NonNegativeInt


class FrameDeleteReceipt(OutputModel):
    """Report completion state for deleting one sequence frame."""

    operation_id: ResourceId
    asset_id: ResourceId
    file_id: ResourceId
    row_version: RowVersion
    file_count: NonNegativeInt
    excluded_count: NonNegativeInt
    cleanup_pending: bool
    released_bytes: NonNegativeInt | MISSING = MISSING


class DeleteReceipt(OutputModel):
    """Report completion state for deleting one asset."""

    operation_id: ResourceId
    id: ResourceId
    deleted: bool
    managed_file_count: NonNegativeInt
    cleanup_pending: bool
    released_bytes: NonNegativeInt | MISSING = MISSING


class ResolvedFile(OutputModel):
    """Identify one resolved managed file and its sequence position."""

    file_id: ResourceId
    position: NonNegativeInt
    filename: str


class ResolvedFiles(OutputModel):
    """Resolve all owned files of one asset to a host directory."""

    asset_id: ResourceId
    row_version: RowVersion
    directory: str
    files: list[ResolvedFile]


class OpenFolderResult(OutputModel):
    """Report whether an asset folder was opened."""

    asset_id: ResourceId
    opened: bool
