"""HTTP/MCP-neutral contracts for media source plans and durable operations."""

from __future__ import annotations

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import MISSING, AfterValidator, Field, NonNegativeInt, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from ..core.constants import DEFAULT_PAGE_ITEM_COUNT, MAX_MEDIA_PLAN_ITEMS, MAX_PAGE_ITEM_COUNT
from ..domain.assets import AssetMediaType, AssetRoleKind, FrameTypeKind, PixelRepresentationKind, is_master_role_allowed
from ..domain.operations import MediaOperationKind, OperationPhaseKind, OperationStatusKind
from .assets import (
    CaptureMetadataInput,
    CaptureMetadataRecord,
    ConfirmationTokenValue,
    EquipmentNotesValue,
    OperationIdempotencyKey,
)
from .schema_models import ProtocolInputModel, ProtocolOutputModel, ResourceIdentifierValue

type SourceFilenameValue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
type DisplayNameValue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]
type SourcePathValue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=32767)]
type ImportPreviewId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


def _normalize_upload_identifier(declared_upload_identifier: str) -> str:
    """Accept a hyphenated UUID in either case and return its lowercase form.

    Args:
        declared_upload_identifier: Upload identifier supplied by the client.
    """
    canonical_upload_identifier = str(UUID(declared_upload_identifier))
    if canonical_upload_identifier != declared_upload_identifier.lower():
        raise ValueError("Expected a UUID")
    return canonical_upload_identifier


type TemporaryUploadId = Annotated[str, AfterValidator(_normalize_upload_identifier)]


class UploadSourceItem(ProtocolInputModel):
    """Reference one uploaded file and its original display name."""

    source_upload_id: TemporaryUploadId = Field(alias="upload_id")
    source_display_name: SourceFilenameValue = Field(alias="name")


class UploadedFileSource(ProtocolInputModel):
    """Import media from one or more uploaded temporary files."""

    media_source_kind: Literal["uploads"] = Field(alias="kind")
    uploaded_file_items: list[UploadSourceItem] = Field(
        min_length=1,
        max_length=MAX_MEDIA_PLAN_ITEMS,
        alias="items",
    )


class HostPathsSource(ProtocolInputModel):
    """Import media from selected host filesystem paths."""

    media_source_kind: Literal["host_paths"] = Field(alias="kind")
    host_file_paths: list[SourcePathValue] = Field(
        min_length=1,
        max_length=MAX_MEDIA_PLAN_ITEMS,
        alias="paths",
    )


class HostDirectorySource(ProtocolInputModel):
    """Import every supported media file in one host directory."""

    media_source_kind: Literal["host_directory"] = Field(alias="kind")
    host_directory_path: SourcePathValue = Field(alias="directory")


class LibraryImagesSource(ProtocolInputModel):
    """Compose a sequence from registered library images."""

    media_source_kind: Literal["images"] = Field(alias="kind")
    library_image_items: list[LibraryAssetInput] = Field(
        min_length=1,
        max_length=MAX_MEDIA_PLAN_ITEMS,
        alias="items",
    )


class LibraryAssetInput(ProtocolInputModel):
    """Reference one version of a registered library asset."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    expected_asset_version: Annotated[int, Field(strict=True, gt=0)] = Field(alias="expected_version")


class SequenceFrameSource(ProtocolInputModel):
    """Copy one frame from an existing registered sequence."""

    media_source_kind: Literal["sequence_frame"] = Field(alias="kind")
    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    expected_asset_version: Annotated[int, Field(strict=True, gt=0)] = Field(alias="expected_version")
    target_file_identifier: ResourceIdentifierValue = Field(alias="file_id")


class PlanSelectionSource(ProtocolInputModel):
    """Select checked files from an existing import preview."""

    media_source_kind: Literal["plan"] = Field(alias="kind")
    import_preview_identifier: ImportPreviewId = Field(alias="preview_id")
    selected_plan_indices: list[NonNegativeInt] = Field(
        min_length=1,
        max_length=MAX_MEDIA_PLAN_ITEMS,
        alias="indices",
    )

    @model_validator(mode="after")
    def validate_unique_indices(self) -> Self:
        """Reject duplicate selected plan indices."""
        if len(self.selected_plan_indices) != len(set(self.selected_plan_indices)):
            raise ValueError("Plan indices must be unique")
        return self


type MediaSourceValue = Annotated[
    UploadedFileSource | HostPathsSource | HostDirectorySource | LibraryImagesSource | SequenceFrameSource | PlanSelectionSource,
    Field(discriminator="media_source_kind"),
]


class NamedSourceItem(ProtocolInputModel):
    """Assign one display name to a selected source index."""

    selected_source_index: NonNegativeInt = Field(alias="source_index")
    source_display_name: DisplayNameValue = Field(alias="name")

class NamedSequenceUnitInput(ProtocolInputModel):
    """Assign a reviewed name to one selected sequence."""

    import_unit_index: NonNegativeInt = Field(alias="unit_index")
    sequence_display_name: DisplayNameValue = Field(alias="name")


class SequenceImportGroupInput(ProtocolInputModel):
    """Select the source indices and name belonging to one new sequence."""

    sequence_display_name: DisplayNameValue = Field(alias="name")
    selected_source_indices: list[NonNegativeInt] = Field(alias="indices", min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)


class SequenceAppendTarget(ProtocolInputModel):
    """Identify one versioned sequence that receives appended files."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    expected_asset_version: Annotated[int, Field(strict=True, gt=0)] = Field(alias="expected_version")


class ImportRetryTarget(ProtocolInputModel):
    """Identify one failed import unit eligible for retry."""

    source_operation_identifier: ResourceIdentifierValue = Field(alias="operation_id")
    failed_unit_index: NonNegativeInt = Field(alias="unit_index")


class MediaImportInput(ProtocolInputModel):
    """Describe one media import request and its metadata defaults."""

    import_retry_target: ImportRetryTarget | None = Field(default=None, alias="retry_for")
    imported_media_type: AssetMediaType = Field(alias="media_type")
    import_source_spec: MediaSourceValue = Field(alias="source")
    requested_display_name: DisplayNameValue | None = Field(default=None, alias="name")
    named_source_items: list[NamedSourceItem] | None = Field(
        default=None,
        max_length=MAX_MEDIA_PLAN_ITEMS,
        alias="names",
    )
    named_sequence_units: list[NamedSequenceUnitInput] | None = Field(default=None, alias="sequence_names", min_length=1)
    sequence_import_groups: list[SequenceImportGroupInput] | None = Field(default=None, alias="sequence_groups", min_length=1)
    target_directory_name: DisplayNameValue | None = Field(default=None, alias="directory_name")
    source_order_mode: Literal["natural", "explicit"] = Field(default="natural", alias="order")
    should_keep_duplicates: bool = Field(default=False, alias="keep_duplicates")
    asset_frame_type: FrameTypeKind | None = Field(default=None, alias="frame_type")
    asset_role_kind: AssetRoleKind = Field(default="unknown", alias="role")
    is_asset_calibrated: bool | None | MISSING = Field(default=MISSING, alias="is_calibrated")
    asset_capture_notes: EquipmentNotesValue = Field(default=None, alias="notes")
    capture_metadata_input: CaptureMetadataInput | None = Field(default=None, alias="capture_fields")
    camera_profile_identifier: ResourceIdentifierValue | None | MISSING = Field(default=MISSING, alias="camera_id")
    primary_optics_id: ResourceIdentifierValue | None | MISSING = MISSING
    equipment_setup_id: ResourceIdentifierValue | None | MISSING = MISSING
    filter_profile_identifier: ResourceIdentifierValue | None | MISSING = Field(default=MISSING, alias="filter_id")
    is_historical_capture: bool = Field(default=False, alias="historical")
    append_target_sequence: SequenceAppendTarget | None = Field(default=None, alias="append_to")

    @model_validator(mode="after")
    def validate_target_shape(self) -> Self:
        """Reject import targets that conflict with the requested media type."""
        if not is_master_role_allowed(self.imported_media_type, self.asset_role_kind):
            raise PydanticCustomError("master_image_only", "Master frames must be single images")
        if self.requested_display_name is not None and self.named_source_items is not None:
            raise PydanticCustomError("name_exclusive", "Use name or names, not both", {"related_fields": ("name", "names")})
        if self.named_sequence_units is not None and (
            self.imported_media_type != "sequence" or self.requested_display_name is not None
            or self.named_source_items is not None or self.append_target_sequence is not None
            or len({sequence_unit_input.import_unit_index for sequence_unit_input in self.named_sequence_units}) != len(self.named_sequence_units)
        ):
            raise PydanticCustomError("sequence_names_invalid", "Sequence names require distinct new sequence units")
        if self.sequence_import_groups is not None:
            if (self.imported_media_type != "sequence" or not isinstance(self.import_source_spec, HostPathsSource)
                or self.append_target_sequence is not None or self.import_retry_target is not None
                or self.requested_display_name is not None or self.named_source_items is not None
                or self.named_sequence_units is not None or self.target_directory_name is not None):
                raise PydanticCustomError("sequence_groups_invalid", "Sequence groups require a new host path selection")
            grouped_source_indices = [
                selected_source_index for sequence_group_input in self.sequence_import_groups
                for selected_source_index in sequence_group_input.selected_source_indices
            ]
            if sorted(grouped_source_indices) != list(range(len(self.import_source_spec.host_file_paths))):
                raise PydanticCustomError("sequence_groups_invalid", "Sequence groups must include every source exactly once")
        if self.append_target_sequence is not None:
            if (
                self.imported_media_type != "sequence"
                or self.requested_display_name is not None
                or self.named_source_items is not None
                or self.target_directory_name is not None
            ):
                raise PydanticCustomError("append_target_shape", "Append is only for an existing sequence and cannot rename it")
            if (
                self.capture_metadata_input is not None
                or self.asset_role_kind != "unknown"
                or self.asset_capture_notes is not None
                or (
                    self.is_asset_calibrated is not MISSING
                    and not isinstance(self.import_source_spec, (LibraryImagesSource, PlanSelectionSource))
                )
                or any(
                    candidate_field_value is not None and candidate_field_value is not MISSING
                    for candidate_field_value in (
                        self.asset_frame_type,
                        self.camera_profile_identifier,
                        self.primary_optics_id,
                        self.equipment_setup_id,
                        self.filter_profile_identifier,
                    )
                )
            ):
                raise PydanticCustomError("append_target_shape", "Append uses the sequence's existing shared metadata")
        if isinstance(self.import_source_spec, (LibraryImagesSource, SequenceFrameSource)) and self.imported_media_type == "video":
            raise PydanticCustomError("source_type_mismatch", "Library image sources cannot create videos")
        if isinstance(self.import_source_spec, LibraryImagesSource) and self.imported_media_type != "sequence":
            raise PydanticCustomError("source_type_mismatch", "Image composition creates a sequence")
        if isinstance(self.import_source_spec, SequenceFrameSource) and self.imported_media_type != "image":
            raise PydanticCustomError("source_type_mismatch", "Sequence frame copy creates an image")
        return self


class MediaConversionCapabilityRecord(ProtocolOutputModel):
    """Describe one media conversion capability."""

    source_file_format: str = Field(alias="source_format")
    supported_media_type: AssetMediaType = Field(alias="media_type")
    is_probe_supported: bool = Field(alias="probe")
    import_support_status: Literal["supported", "conditional", "unsupported"] = Field(alias="import")
    internal_storage_format: str | None = Field(alias="internal_format")
    supported_pixel_representations: list[PixelRepresentationKind] = Field(alias="representations")
    conversion_limitation_messages: list[str] = Field(alias="limitations")


class MediaConversionCapabilityCatalog(ProtocolOutputModel):
    """Return all media conversion capabilities."""

    conversion_capability_items: list[MediaConversionCapabilityRecord] = Field(alias="items")


class TemporaryUploadReceipt(ProtocolOutputModel):
    """Confirm one received temporary upload."""

    temporary_upload_id: TemporaryUploadId = Field(alias="upload_id")
    received_size_bytes: Annotated[int, Field(strict=True, gt=0)] = Field(alias="size_bytes")
    expires_at_utc: str


class ExportDestinationInput(ProtocolInputModel):
    """Validate an export destination path."""

    export_directory_path: SourcePathValue = Field(alias="directory")


class ExportDestinationRecord(ProtocolOutputModel):
    """Describe an approved export destination and grant expiry."""

    export_authorization_token: str = Field(alias="destination")
    destination_display_name: str = Field(alias="display_name")
    expires_at_utc: str


class ImportPlanItem(ProtocolOutputModel):
    """Describe the planned action for one import item."""

    plan_source_index: NonNegativeInt = Field(alias="source_index")
    planned_unit_index: NonNegativeInt = Field(alias="unit_index")
    source_display_name: SourceFilenameValue = Field(alias="name")
    planned_asset_name: DisplayNameValue | None = Field(alias="asset_name")
    stored_file_name: SourceFilenameValue | None = Field(alias="stored_filename")
    duplicate_source_index: NonNegativeInt | None = Field(alias="duplicate_of")
    source_file_format: str | None = Field(alias="source_format")
    planned_action_kind: Literal["checking", "copy", "to_zarr", "to_ser", "blocked"] = Field(alias="action")
    internal_storage_format: str | None = Field(alias="internal_format")
    estimated_output_bytes: NonNegativeInt | None
    plan_warning_messages: list[str] = Field(alias="warnings")
    plan_blocker_messages: list[str] = Field(alias="blockers")
    pixel_representation_kind: PixelRepresentationKind | None = Field(default=None, alias="pixel_representation")
    source_sample_bit_depth: NonNegativeInt | None = Field(default=None, alias="source_bit_depth")
    source_linearity_classification: Literal["linear", "nonlinear", "unknown"] | None = Field(
        default=None,
        alias="linearity",
    )
    processing_evidence_items: list[str] = Field(default_factory=list, alias="processing_evidence")


class ImportPrefillSnapshot(ProtocolOutputModel):
    """Known values copied from registered source Assets, never inferred."""

    default_frame_type: FrameTypeKind | None | MISSING = Field(default=MISSING, alias="frame_type")
    default_asset_role_kind: AssetRoleKind | MISSING = Field(default=MISSING, alias="role")
    is_default_asset_calibrated: bool | None | MISSING = Field(default=MISSING, alias="is_calibrated")
    default_capture_notes: EquipmentNotesValue | MISSING = Field(default=MISSING, alias="notes")
    default_capture_metadata: CaptureMetadataRecord | None | MISSING = Field(
        default=MISSING,
        alias="capture_fields",
    )
    default_camera_profile_identifier: ResourceIdentifierValue | None | MISSING = Field(default=MISSING, alias="camera_id")
    primary_optics_id: ResourceIdentifierValue | None | MISSING = MISSING
    equipment_setup_id: ResourceIdentifierValue | None | MISSING = MISSING
    default_filter_profile_identifier: ResourceIdentifierValue | None | MISSING = Field(default=MISSING, alias="filter_id")


class ImportPrefillSource(ProtocolOutputModel):
    """Identify one versioned source asset contributing import defaults."""

    source_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    source_row_version: Annotated[int, Field(strict=True, gt=0)] = Field(alias="row_version")


class ImportPickerRequest(ProtocolInputModel):
    """Request a native desktop selection without exposing host paths."""

    base_import_preview_id: ImportPreviewId | None = Field(default=None, alias="preview_id")
    append_target_sequence: SequenceAppendTarget | None = Field(default=None, alias="append_to")
    selection_source_kind: Literal["files", "folder"] = Field(alias="kind")
    imported_media_type: AssetMediaType = Field(alias="media_type")
    dialog_language_code: Literal["zh", "en"] = Field(default="en", alias="language")
    should_start_new_sequence: bool = Field(default=False, alias="new_sequence")


class ImportLocationOptionRecord(ProtocolOutputModel):
    """List available location labels and revisions without exposing local directories."""

    storage_location_id: ResourceIdentifierValue = Field(alias="id")
    storage_location_name: str = Field(alias="name")
    location_row_version: ResourceIdentifierValue = Field(alias="version")
    is_location_online: bool = Field(alias="online")


class ImportLocationTarget(ProtocolInputModel):
    """Confirm one complete image, video or sequence destination."""

    import_unit_index: NonNegativeInt = Field(alias="unit_index")
    storage_location_id: ResourceIdentifierValue
    expected_location_version: ResourceIdentifierValue = Field(alias="expected_version")


class AssetImportPlanRecord(ProtocolOutputModel):
    """Describe a validated import preview and its blockers."""

    import_preview_identifier: ImportPreviewId = Field(alias="preview_id")
    import_plan_state: Literal["checking", "ready", "blocked"] = Field(alias="state")
    imported_media_type: AssetMediaType = Field(alias="media_type")
    ignored_source_names: list[str] = Field(default_factory=list, alias="ignored_names")
    selected_source_bytes: NonNegativeInt = Field(default=0, alias="selected_bytes")
    import_location_options: list[ImportLocationOptionRecord] = Field(default_factory=list,alias="locations")
    recommended_location_targets: list[ImportLocationTarget] = Field(default_factory=list,alias="targets")
    is_reference_size_large: bool = Field(default=False,alias="size_warning")
    ignored_source_count: NonNegativeInt = Field(alias="ignored_count")
    input_file_count: NonNegativeInt
    planned_asset_count: NonNegativeInt
    estimated_peak_bytes: NonNegativeInt | None
    available_storage_bytes: NonNegativeInt | None = Field(alias="available_bytes")
    is_import_allowed: bool = Field(alias="allowed")
    import_plan_blocker_messages: list[str] = Field(alias="blockers")
    import_plan_warning_messages: list[str] = Field(alias="warnings")
    expires_at_utc: str | None
    equipment_resolution_basis: dict[str, object] | None = Field(alias="equipment_basis")
    import_plan_item_records: list[ImportPlanItem] = Field(alias="items")
    total_item_count: NonNegativeInt = Field(alias="total")
    next_page_cursor: str | None = Field(alias="next_cursor")
    sequence_append_target: dict[str, object] | None = Field(default=None, alias="append_to")
    prefill_initial_values: ImportPrefillSnapshot | None | MISSING = Field(default=MISSING, alias="initial_values")
    prefill_source_records: list[ImportPrefillSource] | MISSING = Field(default=MISSING, alias="prefill_sources")


class ImportPickerResponse(ProtocolOutputModel):
    """Report cancellation separately from an empty or rejected selection."""

    dialog_result_status: Literal["selected", "cancelled", "unavailable", "busy"] = Field(alias="status")
    import_selection_plan: AssetImportPlanRecord | None = Field(default=None, alias="plan")
    source_display_label: str | None = Field(default=None, alias="label")


class AcceptedMediaOperation(ProtocolOutputModel):
    """Confirm acceptance of one durable media operation."""

    media_operation_identifier: ResourceIdentifierValue = Field(alias="operation_id")
    media_operation_kind: MediaOperationKind = Field(alias="kind")
    operation_status_kind: OperationStatusKind = Field(alias="status")


class MediaOperationErrorRecord(ProtocolOutputModel):
    """Describe one sanitized media-operation failure."""

    application_error_code: str = Field(alias="code")
    failure_observation_stage: str | None = Field(alias="stage")
    failure_reason_code: str | None = Field(alias="reason_code")
    request_correlation_identifier: str | None = Field(alias="request_id")


class MediaOperationSummaryRecord(ProtocolOutputModel):
    """Summarize one durable media operation."""

    media_operation_identifier: ResourceIdentifierValue = Field(alias="operation_id")
    media_operation_kind: MediaOperationKind = Field(alias="kind")
    operation_status_kind: OperationStatusKind = Field(alias="status")
    operation_phase_kind: OperationPhaseKind = Field(alias="phase")
    prepared_file_count: NonNegativeInt | None = Field(default=None, alias="prepared")
    can_resume_import: bool = Field(default=False, alias="can_resume")
    is_source_selection_required: bool = Field(default=False,alias="requires_selection")
    import_pause_version: ResourceIdentifierValue | None = Field(default=None,alias="pause_version")
    paused_location_name: str | None = Field(default=None,alias="location_name")
    resource_wait_reason: str | None = Field(default=None, alias="wait_reason")
    memory_deficit_bytes: NonNegativeInt | None = None
    imported_media_type: AssetMediaType | None = Field(default=None, alias="media_type")
    completed_asset_count: NonNegativeInt | None = Field(default=None, alias="imported")
    unsuccessful_asset_count: NonNegativeInt | None = Field(default=None, alias="unsuccessful")
    operation_asset_name: str | None = Field(default=None, alias="asset_name")
    processed_item_count: NonNegativeInt = Field(alias="processed")
    total_item_count: NonNegativeInt | None = Field(alias="total")
    is_cancellation_requested: bool = Field(alias="cancel_requested")
    is_operation_cancellable: bool = Field(alias="cancellable")
    can_verify_export: bool = False
    is_cleanup_pending: bool = Field(alias="cleanup_pending")
    created_at_utc: str
    updated_at_utc: str
    operation_error_record: MediaOperationErrorRecord | None = Field(alias="error")


class MediaOperationPageResponse(ProtocolOutputModel):
    """Return one filtered page of media operations."""

    operation_summary_records: list[MediaOperationSummaryRecord] = Field(alias="items")
    total_operation_count: NonNegativeInt = Field(alias="total")
    active_operation_count: NonNegativeInt = Field(alias="active_count")
    next_page_cursor: str | None = Field(alias="next_cursor")


class MediaOperationDetailRecord(MediaOperationSummaryRecord):
    """Expose detailed progress and retry metadata for one operation."""

    related_resource_identifier: ResourceIdentifierValue | None = Field(alias="resource_id")
    retryable_unit_indices: list[NonNegativeInt] = Field(alias="retryable_units")
    operation_result_payload: dict[str, object] | None = Field(alias="result")


class OperationCancellationReceipt(ProtocolOutputModel):
    """Confirm cancellation state for one media operation."""

    media_operation_identifier: ResourceIdentifierValue = Field(alias="operation_id")
    operation_status_kind: OperationStatusKind = Field(alias="status")
    is_cancellation_requested: bool = Field(alias="cancel_requested")


class ImportUnitResult(ProtocolOutputModel):
    """Describe the result of one import unit."""

    failed_source_name: str | None = Field(default=None, alias="filename")

    operation_unit_index: NonNegativeInt = Field(alias="unit_index")
    created_asset_identifier: ResourceIdentifierValue | None = Field(alias="asset_id")
    asset_media_type: AssetMediaType | None = Field(alias="media_type")
    asset_file_count: NonNegativeInt | None = Field(alias="file_count")
    asset_row_version: Annotated[int, Field(strict=True, gt=0)] | None = Field(alias="row_version")
    plan_source_index: NonNegativeInt | None = Field(alias="source_index")
    application_error_code: str | None = Field(alias="code")
    failure_observation_stage: str | None = Field(alias="stage")
    failure_reason_code: str | None = Field(alias="reason_code")
    request_correlation_identifier: str | None = Field(alias="request_id")
    is_unit_retryable: bool | None = Field(alias="retryable")


class AssetImportReceiptRecord(MediaOperationSummaryRecord):
    """Report aggregated import progress and per-unit results."""

    retryable_unit_indices: list[NonNegativeInt] = Field(default_factory=list, alias="retryable_units")
    planned_asset_count: NonNegativeInt
    created_asset_count: NonNegativeInt = Field(alias="created_count")
    failed_unit_count: NonNegativeInt = Field(alias="failed_count")
    remaining_unit_count: NonNegativeInt = Field(alias="remaining_count")
    created_unit_results: list[ImportUnitResult] = Field(alias="created")
    failed_unit_results: list[ImportUnitResult] = Field(alias="failed")
    remaining_unit_indices: list[NonNegativeInt] = Field(alias="remaining")
    next_page_cursor: str | None = Field(alias="next_cursor")


class SequenceAppendReceiptRecord(MediaOperationSummaryRecord):
    """Report the result of appending files to one sequence."""

    retryable_unit_indices: list[NonNegativeInt] = Field(default_factory=list, alias="retryable_units")
    expected_asset_version: int | None = Field(default=None, alias="expected_version")
    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    added_file_count: NonNegativeInt | None = Field(alias="added_count")
    asset_file_count: NonNegativeInt | None = Field(alias="file_count")
    asset_row_version: Annotated[int, Field(strict=True, gt=0)] | None = Field(alias="row_version")


class AssetExportReceiptRecord(MediaOperationSummaryRecord):
    """Report the result of exporting one asset."""

    exported_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    exported_file_count: NonNegativeInt = Field(alias="file_count")
    copied_file_count: NonNegativeInt = Field(alias="copied_count")
    verified_byte_count: NonNegativeInt = Field(alias="verified_bytes")
    output_file_name: SourceFilenameValue | None = Field(alias="output_name")


class MediaPageInput(ProtocolInputModel):
    """Strict media page input shared by MCP operations."""

    after_page_cursor: str | None = Field(default=None, alias="after")
    maximum_item_count: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT, alias="limit")


class OperationListInput(MediaPageInput):
    """Strict media operation list input shared by MCP operations."""

    media_operation_kind: MediaOperationKind | None = Field(default=None, alias="kind")
    operation_view_kind: Literal["active", "attention", "all"] = Field(default="all", alias="view")


class OperationLookupInput(ProtocolInputModel):
    """Look up an operation by kind and idempotency key, optionally scoped to the original operation."""

    original_operation_id: ResourceIdentifierValue | None = None
    media_operation_kind: MediaOperationKind = Field(alias="kind")
    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")


class ImportCommitInput(ProtocolInputModel):
    """Commit one validated import preview exactly once."""

    confirmed_import_request: MediaImportInput | None = Field(default=None, alias="selection")
    confirmed_location_targets: list[ImportLocationTarget] | None = Field(default=None,alias="targets",min_length=1,max_length=MAX_MEDIA_PLAN_ITEMS)

    import_preview_identifier: ImportPreviewId = Field(alias="preview_id")
    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")


class ImportResumeRequest(ProtocolInputModel):
    """Continue the original job after a disk-full checkpoint."""

    expected_pause_version: ResourceIdentifierValue = Field(alias="expected_version")
    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")
    replacement_preview_id: ImportPreviewId | None = Field(default=None,alias="preview_id")


class RetryImportInput(ProtocolInputModel):
    """Retry selected failed units from one import preview."""

    retry_unit_indices: list[NonNegativeInt] = Field(
        min_length=1,
        max_length=MAX_MEDIA_PLAN_ITEMS,
        alias="unit_indices",
    )
    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")
    import_preview_identifier: ImportPreviewId | None = Field(default=None, alias="preview_id")

    @model_validator(mode="after")
    def validate_unique_indices(self) -> Self:
        """Reject duplicate retry unit indices."""
        if len(self.retry_unit_indices) != len(set(self.retry_unit_indices)):
            raise ValueError("Retry unit indices must be unique")
        return self


class AssetExportRequestInput(ProtocolInputModel):
    """Request one versioned asset export."""

    expected_asset_version: Annotated[int, Field(strict=True, gt=0)] = Field(alias="expected_version")
    export_authorization_token: Annotated[str, StringConstraints(min_length=1, max_length=2048)] = Field(alias="destination")
    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")


class ExportVerificationRequestInput(ProtocolInputModel):
    """Request verification of one exported asset copy."""

    export_authorization_token: Annotated[str, StringConstraints(min_length=1, max_length=2048)] = Field(alias="destination")


class AssetRepairPreviewRecord(ProtocolOutputModel):
    """Preview file-repair actions before confirmation."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    target_file_identifier: ResourceIdentifierValue = Field(alias="file_id")
    expected_asset_version: ResourceIdentifierValue = Field(alias="expected_version")
    managed_file_name: SourceFilenameValue = Field(alias="filename")
    image_width_pixels: ResourceIdentifierValue = Field(alias="width")
    image_height_pixels: ResourceIdentifierValue = Field(alias="height")
    image_channel_count: ResourceIdentifierValue = Field(alias="channels")
    sample_bit_depth: ResourceIdentifierValue = Field(alias="bit_depth")
    pixel_sample_type_name: str = Field(alias="sample_type")
    stored_frame_count: ResourceIdentifierValue | None = Field(default=None, alias="frame_count")
    repair_confirmation_token: ConfirmationTokenValue = Field(alias="confirmation")


class AssetRepairInput(ProtocolInputModel):
    """Repair one managed file from one host source path."""

    repair_confirmation_token: ConfirmationTokenValue | None = Field(default=None, alias="confirmation")
    expected_asset_version: Annotated[int, Field(strict=True, gt=0)] = Field(alias="expected_version")
    repair_source_spec: HostPathsSource = Field(alias="source")
    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")

    @model_validator(mode="after")
    def validate_single_host_file(self) -> Self:
        """Require exactly one host file for repair."""
        if len(self.repair_source_spec.host_file_paths) != 1:
            raise PydanticCustomError("single_repair_source", "Repair requires exactly one host file")
        return self


class FileOpenResult(ProtocolOutputModel):
    """Report whether a managed file was opened in its host application."""

    is_file_opened: bool = Field(alias="opened")
