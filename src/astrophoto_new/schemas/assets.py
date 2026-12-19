"""Shared asset query, update and public result models."""

from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import MISSING, AfterValidator, Field, NonNegativeInt, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from ..core.config.equipment import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from ..domain.assets import AssetMediaType, AssetOrigin, AssetRole, FrameType, PixelRepresentation
from ..domain.equipment import EquipmentType
from .common import InputModel, OutputModel, ResourceId, SortDirection
from .equipment_common import Notes, OpaqueToken, Page, ProductName, RowVersion, UtcTimestamp


def _single_line(value: str) -> str:
    if len(value.splitlines()) != 1:
        raise ValueError("Expected a single line")
    return value


def _single_line_or_empty(value: str) -> str:
    if value and len(value.splitlines()) != 1:
        raise ValueError("Expected a single line")
    return value


def _normalize_offset_timestamp(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Expected an ISO timestamp with a UTC offset") from exc
    if parsed.utcoffset() is None:
        raise ValueError("Expected an ISO timestamp with a UTC offset")
    return parsed.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _nonempty_unique(values: list[object]) -> list[object]:
    if not values:
        raise ValueError("Expected at least one value")
    if len(set(values)) != len(values):
        raise ValueError("Duplicate values are not allowed")
    return values


CalibrationState = Literal["calibrated", "uncalibrated", "undeclared"]
AssetSort = Literal["name", "captured", "created", "updated"]
AssetSearchView = Literal["compact", "summary"]
AssetReadState = Literal["unchecked", "readable", "partial", "missing", "unavailable", "changed"]
AssetRelation = Literal["derived_result"]
StatisticsGroup = Literal["filter"]
SampleType = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
AssetName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256), AfterValidator(_single_line)]
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=256), AfterValidator(_single_line_or_empty)]
AssetTarget = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256), AfterValidator(_single_line)]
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

    media_type: list[AssetMediaType] | MISSING = MISSING
    frame_type: list[FrameType] | MISSING = MISSING
    role: list[AssetRole] | MISSING = MISSING
    origin: AssetOrigin | MISSING = MISSING
    calibration_state: list[CalibrationState] | MISSING = MISSING
    q: SearchText = ""
    camera_id: ResourceId | MISSING = MISSING
    primary_optics_id: ResourceId | MISSING = MISSING
    equipment_setup_id: ResourceId | MISSING = MISSING
    filter_id: list[ResourceId] | MISSING = MISSING
    captured_from: OffsetTimestamp | MISSING = MISSING
    captured_before: OffsetTimestamp | MISSING = MISSING

    @model_validator(mode="after")
    def validate_filters(self) -> Self:
        for name in ("media_type", "frame_type", "role", "calibration_state", "filter_id"):
            values = getattr(self, name)
            if values is not MISSING:
                _nonempty_unique(values)
        if self.captured_from is not MISSING and self.captured_before is not MISSING:
            if self.captured_from >= self.captured_before:
                raise PydanticCustomError(
                    "invalid_capture_range",
                    "captured_from must be earlier than captured_before",
                    {"related_fields": ("captured_from", "captured_before")},
                )
        return self


class AssetQuery(AssetFilters):
    sort: AssetSort = "created"
    direction: SortDirection = "desc"
    after: OpaqueToken | MISSING = MISSING
    limit: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)


class AssetSearchQuery(AssetFilters):
    """MCP search projection, whose default page is intentionally compact."""

    sort: AssetSort = "created"
    direction: SortDirection = "desc"
    view: AssetSearchView = "compact"
    after: OpaqueToken | MISSING = MISSING
    limit: int = Field(default=10, ge=1, le=MAX_PAGE_SIZE)


class AssetStatisticsQuery(AssetFilters):
    group_by: StatisticsGroup | MISSING = MISSING


class FileQuery(InputModel):
    expected_version: RowVersion
    after: OpaqueToken | MISSING = MISSING
    start_position: NonNegativeIndex | MISSING = MISSING
    limit: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)

    @model_validator(mode="after")
    def exclusive_position(self) -> Self:
        if self.after is not MISSING and self.start_position is not MISSING:
            raise PydanticCustomError("exclusive_position", "Use after or start_position, not both")
        return self


class RelationQuery(InputModel):
    relation: AssetRelation | MISSING = MISSING
    after: OpaqueToken | MISSING = MISSING
    limit: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)


class SourceQuery(InputModel):
    after: OpaqueToken | MISSING = MISSING
    limit: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)


class CaptureFieldsInput(InputModel):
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
    id: ResourceId
    row_version: RowVersion


class EquipmentBasis(InputModel):
    setup_version: RowVersion | MISSING = MISSING
    devices: list[EquipmentDeviceVersion]

    @model_validator(mode="after")
    def unique_devices(self) -> Self:
        ids = [item.id for item in self.devices]
        if len(ids) != len(set(ids)):
            raise ValueError("Device references must be unique")
        return self


class AssetPatch(InputModel):
    expected_version: RowVersion
    name: AssetName | MISSING = MISSING
    notes: Notes | MISSING = MISSING
    frame_type: FrameType | None | MISSING = MISSING
    role: AssetRole | MISSING = MISSING
    is_calibrated: bool | None | MISSING = MISSING
    capture_fields: CaptureFieldsInput | MISSING = MISSING
    camera_id: ResourceId | None | MISSING = MISSING
    primary_optics_id: ResourceId | None | MISSING = MISSING
    equipment_setup_id: ResourceId | None | MISSING = MISSING
    filter_id: ResourceId | None | MISSING = MISSING
    equipment_basis: EquipmentBasis | MISSING = MISSING
    historical: bool = False
    confirmation: Confirmation | MISSING = MISSING

    @model_validator(mode="after")
    def validate_changes(self) -> Self:
        changes = self.model_fields_set.intersection(AssetPatch.model_fields) - {
            "expected_version",
            "equipment_basis",
            "historical",
            "confirmation",
        }
        if self.capture_fields is not MISSING and not self.capture_fields.model_fields_set:
            changes.discard("capture_fields")
        if not changes:
            raise PydanticCustomError("empty_patch", "Provide an asset change")
        association_fields = {"camera_id", "primary_optics_id", "equipment_setup_id", "filter_id"}
        if changes.intersection(association_fields) and self.equipment_basis is MISSING:
            raise PydanticCustomError("equipment_basis_required", "Changing equipment associations requires equipment_basis")
        if self.equipment_basis is not MISSING and not changes.intersection(association_fields):
            raise PydanticCustomError("unexpected_equipment_basis", "equipment_basis requires an equipment change")
        if self.historical and self.equipment_basis is MISSING:
            raise PydanticCustomError("equipment_basis_required", "Historical selection requires equipment_basis")
        if self.confirmation is not MISSING and not changes.intersection({"frame_type", "role", "is_calibrated"}):
            raise PydanticCustomError("unexpected_confirmation", "confirmation requires a classification change")
        return self


class ClassificationInput(InputModel):
    expected_version: RowVersion
    frame_type: FrameType | None | MISSING = MISSING
    role: AssetRole | MISSING = MISSING
    is_calibrated: bool | None | MISSING = MISSING

    @model_validator(mode="after")
    def require_classification_change(self) -> Self:
        if not self.model_fields_set.intersection({"frame_type", "role", "is_calibrated"}):
            raise PydanticCustomError("empty_patch", "Provide a classification change")
        return self


class FramePatch(InputModel):
    expected_version: RowVersion
    excluded: bool


class DeleteInput(InputModel):
    expected_version: RowVersion
    confirmation: Confirmation
    idempotency_key: IdempotencyKey


class AssetMatch(OutputModel):
    file_id: ResourceId
    position: NonNegativeIndex
    name: str
    stored_filename: str


class AssetSummary(OutputModel):
    id: ResourceId
    name: AssetName
    media_type: AssetMediaType
    role: AssetRole
    is_calibrated: bool | None
    frame_type: FrameType | None
    origin: AssetOrigin
    row_version: RowVersion
    file_count: NonNegativeInt
    excluded_count: NonNegativeInt
    created_at_utc: UtcTimestamp
    updated_at_utc: UtcTimestamp
    target: AssetTarget | None
    captured_at: UtcTimestamp | None
    filter_id: ResourceId | None
    camera_name: str | None
    filter_name: str | None
    exposure_s: PositiveFinite | None
    total_exposure_s: FiniteNumber | None
    unexcluded_exposure_s: FiniteNumber | None
    match: AssetMatch | None


AssetPage = Page[AssetSummary]


class SetupSnapshot(OutputModel):
    id: ResourceId
    name: AssetName
    row_version: RowVersion


class EquipmentMemberSnapshot(OutputModel):
    id: ResourceId
    equipment_type: EquipmentType
    name: AssetName
    product_name: ProductName
    row_version: RowVersion
    position: NonNegativeIndex
    cfa_pattern: str | MISSING = MISSING


class EquipmentSnapshot(OutputModel):
    setup: SetupSnapshot | None
    members: list[EquipmentMemberSnapshot]


class AssetDetail(AssetSummary):
    calibration_enabled: bool | None
    notes: Notes
    camera_id: ResourceId | None
    primary_optics_id: ResourceId | None
    equipment_setup_id: ResourceId | None
    capture_fields: CaptureFieldsOutput
    equipment_snapshot: EquipmentSnapshot | None
    read_state: AssetReadState
    size_bytes: NonNegativeInt


class FileMediaProperties(OutputModel):
    width: PositiveCount | None
    height: PositiveCount | None
    channels: PositiveCount | None
    bit_depth: PositiveCount | None
    pixel_representation: PixelRepresentation
    cfa_pattern: str | None
    sample_type: SampleType | None


class ConversionInfo(OutputModel):
    source_format: str
    conversion_method: str
    decoder_name: str | None = None
    decoder_version: str | None = None


class ManagedFileSummary(OutputModel):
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
    asset_id: ResourceId
    row_version: RowVersion
    total: NonNegativeInt
    excluded_count: NonNegativeInt
    items: list[ManagedFileSummary]
    next_cursor: str | None


class AssetReference(OutputModel):
    relation: AssetRelation
    id: ResourceId
    name: AssetName


class ReferencePage(OutputModel):
    asset_id: ResourceId
    row_version: RowVersion
    counts: dict[AssetRelation, NonNegativeInt]
    items: list[AssetReference]
    total: NonNegativeInt
    next_cursor: str | None


class AssetSourceSummary(OutputModel):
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
    asset_id: ResourceId
    items: list[AssetSourceSummary]
    total: NonNegativeInt
    next_cursor: str | None


class AssetStatisticsTotal(OutputModel):
    asset_count: NonNegativeInt
    file_count: NonNegativeInt
    excluded_count: NonNegativeInt
    size_bytes: NonNegativeInt
    total_exposure_s: FiniteNumber | None
    unexcluded_exposure_s: FiniteNumber | None
    unknown_exposure_count: NonNegativeInt


class AssetStatisticsGroup(AssetStatisticsTotal):
    filter_id: ResourceId | None
    filter_name: AssetName | None


class AssetStatistics(OutputModel):
    totals: AssetStatisticsTotal
    groups: list[AssetStatisticsGroup]


class AssetDeletionImpact(OutputModel):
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
    asset_id: ResourceId
    file_id: ResourceId
    row_version: RowVersion
    excluded: bool
    excluded_count: NonNegativeInt


class FrameDeleteReceipt(OutputModel):
    operation_id: ResourceId
    asset_id: ResourceId
    file_id: ResourceId
    row_version: RowVersion
    file_count: NonNegativeInt
    excluded_count: NonNegativeInt
    cleanup_pending: bool
    released_bytes: NonNegativeInt | MISSING = MISSING


class DeleteReceipt(OutputModel):
    operation_id: ResourceId
    id: ResourceId
    deleted: bool
    managed_file_count: NonNegativeInt
    cleanup_pending: bool
    released_bytes: NonNegativeInt | MISSING = MISSING


class ResolvedFile(OutputModel):
    file_id: ResourceId
    position: NonNegativeInt
    filename: str


class ResolvedFiles(OutputModel):
    asset_id: ResourceId
    row_version: RowVersion
    directory: str
    files: list[ResolvedFile]


class OpenFolderResult(OutputModel):
    asset_id: ResourceId
    opened: bool


class ClassificationRelation(OutputModel):
    purpose: str
    master_asset_id: ResourceId
    row_version: RowVersion


class ClassificationImpact(OutputModel):
    asset_id: ResourceId
    row_version: RowVersion
    kept: list[ClassificationRelation]
    removed: list[ClassificationRelation]
    blockers: list[str]
    confirmation: Confirmation | MISSING = MISSING
