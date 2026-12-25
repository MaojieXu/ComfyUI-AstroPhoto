"""HTTP/MCP-neutral contracts for media source plans and durable operations."""

from __future__ import annotations

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import MISSING, AfterValidator, ConfigDict, Field, NonNegativeInt, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from ..core.constants import MAX_MEDIA_PLAN_ITEMS
from ..domain.assets import AssetMediaType, AssetRoleKind, FrameTypeKind, PixelRepresentationKind, is_master_role_allowed
from ..domain.operations import MediaOperationKind, OperationPhaseKind, OperationStatusKind
from .assets import CaptureFieldsInput, CaptureFieldsOutput, Confirmation, Notes
from .schema_models import InputModel, OutputModel, ResourceId

SourceFilename = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]
SourcePath = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=32767)]
PreviewId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
IdempotencyKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,128}$")]


def _validate_upload_identifier(declared_upload_identifier: str) -> str:
    """Validate one canonical lowercase upload identifier.

    Args:
        declared_upload_identifier: Upload identifier supplied by the client.
    """
    if str(UUID(declared_upload_identifier)) != declared_upload_identifier.lower():
        raise ValueError("Expected a UUID")
    return declared_upload_identifier.lower()


UploadId = Annotated[str, AfterValidator(_validate_upload_identifier)]


class UploadSourceItem(InputModel):
    """Reference one uploaded file and its original display name."""

    upload_id: UploadId
    name: SourceFilename


class UploadSource(InputModel):
    """Import media from one or more uploaded temporary files."""

    kind: Literal["uploads"]
    items: list[UploadSourceItem] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)


class HostPathsSource(InputModel):
    """Import media from selected host filesystem paths."""

    kind: Literal["host_paths"]
    paths: list[SourcePath] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)


class HostDirectorySource(InputModel):
    """Import every supported media file in one host directory."""

    kind: Literal["host_directory"]
    directory: SourcePath


class LibraryImagesSource(InputModel):
    """Compose a sequence from registered library images."""

    kind: Literal["images"]
    items: list[LibraryAssetInput] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)


class LibraryAssetInput(InputModel):
    """Reference one version of a registered library asset."""

    asset_id: ResourceId
    expected_version: Annotated[int, Field(strict=True, gt=0)]


class SequenceFrameSource(InputModel):
    """Copy one frame from an existing registered sequence."""

    kind: Literal["sequence_frame"]
    asset_id: ResourceId
    expected_version: Annotated[int, Field(strict=True, gt=0)]
    file_id: ResourceId


class PlanSelectionSource(InputModel):
    """Select checked files from an existing import preview."""

    kind: Literal["plan"]
    preview_id: PreviewId
    indices: list[NonNegativeInt] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)

    @model_validator(mode="after")
    def validate_unique_indices(self) -> Self:
        """Reject duplicate selected plan indices."""
        if len(self.indices) != len(set(self.indices)):
            raise ValueError("Plan indices must be unique")
        return self


MediaSource = Annotated[
    UploadSource | HostPathsSource | HostDirectorySource | LibraryImagesSource | SequenceFrameSource | PlanSelectionSource,
    Field(discriminator="kind"),
]


class NamedSourceItem(InputModel):
    """Assign one display name to a selected source index."""

    source_index: NonNegativeInt
    name: DisplayName


class AppendTarget(InputModel):
    """Identify one versioned sequence that receives appended files."""

    asset_id: ResourceId
    expected_version: Annotated[int, Field(strict=True, gt=0)]


class RetryTarget(InputModel):
    """Identify one failed import unit eligible for retry."""

    operation_id: ResourceId
    unit_index: NonNegativeInt


class MediaImportInput(InputModel):
    """Describe one media import request and its metadata defaults."""

    retry_for: RetryTarget | None = None
    media_type: AssetMediaType
    source: MediaSource
    name: DisplayName | None = None
    names: list[NamedSourceItem] | None = Field(default=None, max_length=MAX_MEDIA_PLAN_ITEMS)
    directory_name: DisplayName | None = None
    order: Literal["natural", "explicit"] = "natural"
    keep_duplicates: bool = False
    frame_type: FrameTypeKind | None = None
    role: AssetRoleKind = "unknown"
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
        """Reject import targets that conflict with the requested media type."""
        if not is_master_role_allowed(self.media_type, self.role):
            raise PydanticCustomError("master_image_only", "Master frames must be single images")
        if self.name is not None and self.names is not None:
            raise PydanticCustomError("name_exclusive", "Use name or names, not both", {"related_fields": ("name", "names")})
        if self.append_to is not None:
            if self.media_type != "sequence" or self.name is not None or self.names is not None or self.directory_name is not None:
                raise PydanticCustomError("append_target_shape", "Append is only for an existing sequence and cannot rename it")
            if (
                self.capture_fields is not None
                or self.role != "unknown"
                or self.notes is not None
                or (self.is_calibrated is not MISSING and not isinstance(self.source, (LibraryImagesSource, PlanSelectionSource)))
                or any(
                    candidate_field_value is not None
                    and candidate_field_value is not MISSING
                    for candidate_field_value in (
                        self.frame_type,
                        self.camera_id,
                        self.primary_optics_id,
                        self.equipment_setup_id,
                        self.filter_id,
                    )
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
    """Describe one media conversion capability."""

    model_config = ConfigDict(validate_by_name=True)

    source_format: str
    media_type: AssetMediaType
    probe: bool
    import_: Literal["supported", "conditional", "unsupported"] = Field(alias="import")
    internal_format: str | None
    representations: list[PixelRepresentationKind]
    limitations: list[str]


class MediaCapabilities(OutputModel):
    """Return all media conversion capabilities."""

    items: list[MediaCapability]


class UploadReceipt(OutputModel):
    """Confirm one received temporary upload."""

    upload_id: UploadId
    size_bytes: Annotated[int, Field(strict=True, gt=0)]
    expires_at_utc: str


class ExportDestinationInput(InputModel):
    """Validate an export destination path."""

    directory: SourcePath


class ExportDestination(OutputModel):
    """Describe an approved export destination and grant expiry."""

    destination: str
    display_name: str
    expires_at_utc: str


class ImportPlanItem(OutputModel):
    """Describe the planned action for one import item."""

    source_index: NonNegativeInt
    unit_index: NonNegativeInt
    name: SourceFilename
    asset_name: DisplayName | None
    stored_filename: SourceFilename | None
    duplicate_of: NonNegativeInt | None
    source_format: str | None
    action: Literal["checking", "copy", "to_fits", "to_npy", "to_ser", "blocked"]
    internal_format: str | None
    estimated_output_bytes: NonNegativeInt | None
    warnings: list[str]
    blockers: list[str]
    pixel_representation: PixelRepresentationKind | None = None
    source_bit_depth: NonNegativeInt | None = None
    linearity: Literal["linear", "nonlinear", "unknown"] | None = None
    processing_evidence: list[str] = Field(default_factory=list)


class ImportDefaults(OutputModel):
    """Known values copied from registered source Assets, never inferred."""

    frame_type: FrameTypeKind | None | MISSING = MISSING
    role: AssetRoleKind | MISSING = MISSING
    is_calibrated: bool | None | MISSING = MISSING
    notes: Notes | MISSING = MISSING
    capture_fields: CaptureFieldsOutput | None | MISSING = MISSING
    camera_id: ResourceId | None | MISSING = MISSING
    primary_optics_id: ResourceId | None | MISSING = MISSING
    equipment_setup_id: ResourceId | None | MISSING = MISSING
    filter_id: ResourceId | None | MISSING = MISSING


class ImportPrefillSource(OutputModel):
    """Identify one versioned source asset contributing import defaults."""

    asset_id: ResourceId
    row_version: Annotated[int, Field(strict=True, gt=0)]


class ImportPlan(OutputModel):
    """Describe a validated import preview and its blockers."""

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
    """Confirm acceptance of one durable media operation."""

    operation_id: ResourceId
    kind: MediaOperationKind
    status: OperationStatusKind


class OperationError(OutputModel):
    """Describe one sanitized media-operation failure."""

    code: str
    stage: str | None
    reason_code: str | None
    request_id: str | None


class OperationSummary(OutputModel):
    """Summarize one durable media operation."""

    operation_id: ResourceId
    kind: MediaOperationKind
    status: OperationStatusKind
    phase: OperationPhaseKind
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
    """Return one filtered page of media operations."""

    items: list[OperationSummary]
    total: NonNegativeInt
    active_count: NonNegativeInt
    next_cursor: str | None


class OperationDetail(OperationSummary):
    """Expose detailed progress and retry metadata for one operation."""

    resource_id: ResourceId | None
    retryable_units: list[NonNegativeInt]
    result: dict[str, object] | None


class CancelReceipt(OutputModel):
    """Confirm cancellation state for one media operation."""

    operation_id: ResourceId
    status: OperationStatusKind
    cancel_requested: bool


class ImportUnitResult(OutputModel):
    """Describe the result of one import unit."""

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
    """Report aggregated import progress and per-unit results."""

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
    """Report the result of appending files to one sequence."""

    retryable_units: list[NonNegativeInt] = Field(default_factory=list)
    expected_version: int | None = None
    asset_id: ResourceId
    added_count: NonNegativeInt | None
    file_count: NonNegativeInt | None
    row_version: Annotated[int, Field(strict=True, gt=0)] | None


class ExportReceipt(OperationSummary):
    """Report the result of exporting one asset."""

    asset_id: ResourceId
    file_count: NonNegativeInt
    copied_count: NonNegativeInt
    verified_bytes: NonNegativeInt
    output_name: SourceFilename | None


class MediaPageInput(InputModel):
    """Strict media page input shared by MCP operations."""

    after: str | None = None
    limit: int = Field(default=50, ge=1, le=200)


class OperationListInput(MediaPageInput):
    """Strict media operation list input shared by MCP operations."""

    kind: MediaOperationKind | None = None
    view: Literal["active", "attention", "all"] = "all"


class OperationLookupInput(InputModel):
    """Look up one media operation by ID or idempotency key."""

    original_operation_id: ResourceId | None = None
    kind: MediaOperationKind
    idempotency_key: IdempotencyKey


class ImportCommitInput(InputModel):
    """Commit one validated import preview exactly once."""

    preview_id: PreviewId
    idempotency_key: IdempotencyKey


class RetryImportInput(InputModel):
    """Retry selected failed units from one import preview."""

    unit_indices: list[NonNegativeInt] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)
    idempotency_key: IdempotencyKey
    preview_id: PreviewId | None = None

    @model_validator(mode="after")
    def validate_unique_indices(self) -> Self:
        """Reject duplicate retry unit indices."""
        if len(self.unit_indices) != len(set(self.unit_indices)):
            raise ValueError("Retry unit indices must be unique")
        return self


class ExportInput(InputModel):
    """Request one versioned asset export."""

    expected_version: Annotated[int, Field(strict=True, gt=0)]
    destination: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    idempotency_key: IdempotencyKey


class ExportVerifyInput(InputModel):
    """Request verification of one exported asset copy."""

    destination: Annotated[str, StringConstraints(min_length=1, max_length=2048)]


class RepairPreview(OutputModel):
    """Preview file-repair actions before confirmation."""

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
    """Repair one managed file from one host source path."""

    confirmation: Confirmation | None = None
    expected_version: Annotated[int, Field(strict=True, gt=0)]
    source: HostPathsSource
    idempotency_key: IdempotencyKey

    @model_validator(mode="after")
    def validate_single_host_file(self) -> Self:
        """Require exactly one host file for repair."""
        if len(self.source.paths) != 1:
            raise PydanticCustomError("single_repair_source", "Repair requires exactly one host file")
        return self


class FileOpenResult(OutputModel):
    """Report whether a managed file was opened in its host application."""

    opened: bool
