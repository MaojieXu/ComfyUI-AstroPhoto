"""HTTP/MCP-neutral contracts for media source plans and durable operations."""

from __future__ import annotations

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import MISSING, AfterValidator, ConfigDict, Field, NonNegativeInt, StringConstraints, field_validator, model_validator
from pydantic_core import PydanticCustomError

from ..core.config.media import MAX_MEDIA_PLAN_ITEMS
from ..domain.assets import AssetMediaType, AssetRole, FrameType, PixelRepresentation
from ..domain.operations import MediaOperationKind, OperationPhase, OperationStatus
from .assets import CaptureFieldsInput, CaptureFieldsOutput, Confirmation, Notes
from .common import InputModel, OutputModel, QueryModel, ResourceId

SourceFilename = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]
SourcePath = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=32767)]
PreviewId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
IdempotencyKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,128}$")]


def _uuid(value: str) -> str:
    if str(UUID(value)) != value.lower():
        raise ValueError("Expected a UUID")
    return value.lower()


UploadId = Annotated[str, AfterValidator(_uuid)]


class UploadSourceItem(InputModel):
    upload_id: UploadId
    name: SourceFilename


class UploadSource(InputModel):
    kind: Literal["uploads"]
    items: list[UploadSourceItem] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)


class HostPathsSource(InputModel):
    kind: Literal["host_paths"]
    paths: list[SourcePath] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)


class HostDirectorySource(InputModel):
    kind: Literal["host_directory"]
    directory: SourcePath


class LibraryImagesSource(InputModel):
    kind: Literal["images"]
    items: list[LibraryAssetInput] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)


class LibraryAssetInput(InputModel):
    asset_id: ResourceId
    expected_version: Annotated[int, Field(strict=True, gt=0)]


class SequenceFrameSource(InputModel):
    kind: Literal["sequence_frame"]
    asset_id: ResourceId
    expected_version: Annotated[int, Field(strict=True, gt=0)]
    file_id: ResourceId


class PlanSelectionSource(InputModel):
    kind: Literal["plan"]
    preview_id: PreviewId
    indices: list[NonNegativeInt] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)

    @model_validator(mode="after")
    def unique_indices(self) -> Self:
        if len(self.indices) != len(set(self.indices)):
            raise ValueError("Plan indices must be unique")
        return self


MediaSource = Annotated[
    UploadSource | HostPathsSource | HostDirectorySource | LibraryImagesSource | SequenceFrameSource | PlanSelectionSource,
    Field(discriminator="kind"),
]


class NamedSourceItem(InputModel):
    source_index: NonNegativeInt
    name: DisplayName


class AppendTarget(InputModel):
    asset_id: ResourceId
    expected_version: Annotated[int, Field(strict=True, gt=0)]


class RetryTarget(InputModel):
    operation_id: ResourceId
    unit_index: NonNegativeInt


class ProjectTarget(InputModel):
    project_id: ResourceId
    folder_id: ResourceId


class MediaImportInput(InputModel):
    project_target: ProjectTarget | None = None
    retry_for: RetryTarget | None = None
    media_type: AssetMediaType
    source: MediaSource
    name: DisplayName | None = None
    names: list[NamedSourceItem] | None = Field(default=None, max_length=MAX_MEDIA_PLAN_ITEMS)
    directory_name: DisplayName | None = None
    order: Literal["natural", "explicit"] = "natural"
    keep_duplicates: bool = False
    frame_type: FrameType | None = None
    role: AssetRole = "unknown"
    is_calibrated: bool | None | MISSING = MISSING
    notes: Notes = None
    capture_fields: CaptureFieldsInput | None = None
    camera_id: ResourceId | None | MISSING = MISSING
    primary_optics_id: ResourceId | None | MISSING = MISSING
    equipment_setup_id: ResourceId | None | MISSING = MISSING
    filter_id: ResourceId | None | MISSING = MISSING
    historical: bool = False
    append_to: AppendTarget | None = None

    @model_validator(mode="after")
    def validate_target_shape(self) -> Self:
        if self.role == "master" and self.media_type != "image":
            raise PydanticCustomError("master_image_only", "Master frames must be single images")
        if self.name is not None and self.names is not None:
            raise PydanticCustomError("name_exclusive", "Use name or names, not both", {"related_fields": ("name", "names")})
        if self.append_to is not None:
            if self.project_target is not None:
                raise ValueError("Append cannot change project membership")
            if self.media_type != "sequence" or self.name is not None or self.names is not None or self.directory_name is not None:
                raise PydanticCustomError("append_target_shape", "Append is only for an existing sequence and cannot rename it")
            if (
                self.capture_fields is not None
                or self.role != "unknown"
                or self.notes is not None
                or (self.is_calibrated is not MISSING and not isinstance(self.source, (LibraryImagesSource, PlanSelectionSource)))
                or any(
                    value is not None and value is not MISSING
                    for value in (self.frame_type, self.camera_id, self.primary_optics_id, self.equipment_setup_id, self.filter_id)
                )
            ):
                raise PydanticCustomError("append_target_shape", "Append uses the sequence's existing shared metadata")
        if isinstance(self.source, (LibraryImagesSource, SequenceFrameSource)) and self.media_type == "video":
            raise PydanticCustomError("source_type_mismatch", "Library image sources cannot create videos")
        if isinstance(self.source, LibraryImagesSource) and self.media_type != "sequence":
            raise PydanticCustomError("source_type_mismatch", "Image composition creates a sequence")
        if isinstance(self.source, SequenceFrameSource) and self.media_type != "image":
            raise PydanticCustomError("source_type_mismatch", "Sequence frame copy creates an image")
        return self


class MediaCapability(OutputModel):
    model_config = ConfigDict(validate_by_name=True)

    source_format: str
    media_type: AssetMediaType
    probe: bool
    import_: Literal["supported", "conditional", "unsupported"] = Field(alias="import")
    internal_format: str | None
    representations: list[PixelRepresentation]
    limitations: list[str]


class MediaCapabilities(OutputModel):
    items: list[MediaCapability]


class UploadReceipt(OutputModel):
    upload_id: UploadId
    size_bytes: Annotated[int, Field(strict=True, gt=0)]
    expires_at_utc: str


class ExportDestinationInput(InputModel):
    directory: SourcePath


class ExportDestination(OutputModel):
    destination: str
    display_name: str
    expires_at_utc: str


class ImportPlanItem(OutputModel):
    source_index: NonNegativeInt
    unit_index: NonNegativeInt
    name: SourceFilename
    asset_name: DisplayName | None
    stored_filename: SourceFilename | None
    duplicate_of: NonNegativeInt | None
    source_format: str | None
    action: Literal["checking", "copy", "to_fits", "to_ser", "blocked"]
    internal_format: str | None
    estimated_output_bytes: NonNegativeInt | None
    warnings: list[str]
    blockers: list[str]
    pixel_representation: PixelRepresentation | None = None
    source_bit_depth: NonNegativeInt | None = None
    linearity: Literal["linear", "nonlinear", "unknown"] | None = None
    processing_evidence: list[str] = Field(default_factory=list)


class ImportDefaults(OutputModel):
    """Known values copied from registered source Assets, never inferred."""

    frame_type: FrameType | None | MISSING = MISSING
    role: AssetRole | MISSING = MISSING
    is_calibrated: bool | None | MISSING = MISSING
    notes: Notes | MISSING = MISSING
    capture_fields: CaptureFieldsOutput | None | MISSING = MISSING
    camera_id: ResourceId | None | MISSING = MISSING
    primary_optics_id: ResourceId | None | MISSING = MISSING
    equipment_setup_id: ResourceId | None | MISSING = MISSING
    filter_id: ResourceId | None | MISSING = MISSING


class ImportPrefillSource(OutputModel):
    asset_id: ResourceId
    row_version: Annotated[int, Field(strict=True, gt=0)]


class ImportPlan(OutputModel):
    project_target: ProjectTarget | None = None
    preview_id: PreviewId
    state: Literal["checking", "ready", "blocked"]
    media_type: AssetMediaType
    ignored_count: NonNegativeInt
    input_file_count: NonNegativeInt
    planned_asset_count: NonNegativeInt
    estimated_peak_bytes: NonNegativeInt | None
    available_bytes: NonNegativeInt | None
    allowed: bool
    blockers: list[str]
    warnings: list[str]
    expires_at_utc: str | None
    equipment_basis: dict[str, object] | None
    items: list[ImportPlanItem]
    total: NonNegativeInt
    next_cursor: str | None
    append_to: dict[str, object] | None = None
    initial_values: ImportDefaults | None | MISSING = MISSING
    prefill_sources: list[ImportPrefillSource] | MISSING = MISSING


class AcceptedOperation(OutputModel):
    operation_id: ResourceId
    kind: MediaOperationKind
    status: OperationStatus


class OperationError(OutputModel):
    code: str
    stage: str | None
    reason_code: str | None
    request_id: str | None


class OperationSummary(OutputModel):
    operation_id: ResourceId
    kind: MediaOperationKind
    status: OperationStatus
    phase: OperationPhase
    processed: NonNegativeInt
    total: NonNegativeInt | None
    cancel_requested: bool
    cancellable: bool
    can_verify_export: bool = False
    cleanup_pending: bool
    created_at_utc: str
    updated_at_utc: str
    error: OperationError | None


class OperationPage(OutputModel):
    items: list[OperationSummary]
    total: NonNegativeInt
    active_count: NonNegativeInt
    next_cursor: str | None


class OperationDetail(OperationSummary):
    resource_id: ResourceId | None
    retryable_units: list[NonNegativeInt]
    result: dict[str, object] | None


class CancelReceipt(OutputModel):
    operation_id: ResourceId
    status: OperationStatus
    cancel_requested: bool


class ImportUnitResult(OutputModel):
    unit_index: NonNegativeInt
    asset_id: ResourceId | None
    media_type: AssetMediaType | None
    file_count: NonNegativeInt | None
    row_version: Annotated[int, Field(strict=True, gt=0)] | None
    source_index: NonNegativeInt | None
    code: str | None
    stage: str | None
    reason_code: str | None
    request_id: str | None
    retryable: bool | None


class ImportReceipt(OperationSummary):
    project_skipped_count: NonNegativeInt = 0
    retryable_units: list[NonNegativeInt] = Field(default_factory=list)
    planned_asset_count: NonNegativeInt
    created_count: NonNegativeInt
    failed_count: NonNegativeInt
    remaining_count: NonNegativeInt
    created: list[ImportUnitResult]
    failed: list[ImportUnitResult]
    remaining: list[NonNegativeInt]
    next_cursor: str | None


class AppendReceipt(OperationSummary):
    retryable_units: list[NonNegativeInt] = Field(default_factory=list)
    expected_version: int | None = None
    asset_id: ResourceId
    added_count: NonNegativeInt | None
    file_count: NonNegativeInt | None
    row_version: Annotated[int, Field(strict=True, gt=0)] | None


class ExportReceipt(OperationSummary):
    asset_id: ResourceId
    file_count: NonNegativeInt
    copied_count: NonNegativeInt
    verified_bytes: NonNegativeInt
    output_name: SourceFilename | None


class MediaPageQuery(QueryModel):
    after: str | None = None
    limit: int = Field(default=50, ge=1, le=200)

    @field_validator("limit", mode="before")
    @classmethod
    def decimal_limit(cls, value: object) -> int:
        if isinstance(value, str) and value.isascii() and value.isdecimal():
            return int(value)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        raise ValueError("Expected a decimal page size")


class OperationListQuery(MediaPageQuery):
    kind: MediaOperationKind | None = None
    view: Literal["active", "attention", "all"] = "all"


class OperationLookupInput(InputModel):
    original_operation_id: ResourceId | None = None
    kind: MediaOperationKind
    idempotency_key: IdempotencyKey


class ImportCommitInput(InputModel):
    preview_id: PreviewId
    idempotency_key: IdempotencyKey


class RetryImportInput(InputModel):
    unit_indices: list[NonNegativeInt] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)
    idempotency_key: IdempotencyKey
    preview_id: PreviewId | None = None

    @model_validator(mode="after")
    def unique_indices(self) -> Self:
        if len(self.unit_indices) != len(set(self.unit_indices)):
            raise ValueError("Retry unit indices must be unique")
        return self


class ExportInput(InputModel):
    expected_version: Annotated[int, Field(strict=True, gt=0)]
    destination: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    idempotency_key: IdempotencyKey


class ExportVerifyInput(InputModel):
    destination: Annotated[str, StringConstraints(min_length=1, max_length=2048)]


class RepairPreview(OutputModel):
    asset_id: ResourceId
    file_id: ResourceId
    expected_version: ResourceId
    filename: SourceFilename
    width: ResourceId
    height: ResourceId
    channels: ResourceId
    bit_depth: ResourceId
    sample_type: str
    frame_count: ResourceId | None = None
    confirmation: Confirmation


class RepairInput(InputModel):
    confirmation: Confirmation | None = None
    expected_version: Annotated[int, Field(strict=True, gt=0)]
    source: HostPathsSource
    idempotency_key: IdempotencyKey

    @model_validator(mode="after")
    def single_host_file(self) -> Self:
        if len(self.source.paths) != 1:
            raise PydanticCustomError("single_repair_source", "Repair requires exactly one host file")
        return self


class FileOpenResult(OutputModel):
    opened: bool
