"""MCP adapters for the supported media import and operation APIs."""

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Literal, Self
from uuid import uuid4

from pydantic import MISSING, Field, NonNegativeInt, RootModel, model_validator

from ...domain.assets import AssetMediaType, AssetRoleKind, FrameTypeKind
from ...schemas.assets import CaptureMetadataInput, OperationIdempotencyKey
from ...schemas.equipment_common import EquipmentNotesValue, EquipmentProfileNameValue
from ...schemas.media import (
    AcceptedMediaOperation,
    AssetExportReceiptRecord,
    AssetImportPlanRecord,
    AssetImportReceiptRecord,
    DisplayNameValue,
    ExportDestinationInput,
    ExportDestinationRecord,
    ExportVerificationRequestInput,
    HostDirectorySource,
    HostPathsSource,
    ImportLocationTarget,
    ImportPreviewId,
    ImportRetryTarget,
    LibraryAssetInput,
    LibraryImagesSource,
    MediaConversionCapabilityCatalog,
    MediaImportInput,
    MediaOperationDetailRecord,
    MediaOperationKind,
    MediaOperationPageResponse,
    MediaPageInput,
    NamedSourceItem,
    OperationCancellationReceipt,
    OperationListInput,
    PlanSelectionSource,
    RetryImportInput,
    SequenceAppendReceiptRecord,
    SequenceAppendTarget,
    SequenceFrameSource,
    SequenceImportGroupInput,
    SourcePathValue,
)
from ...schemas.schema_models import EmptyInputModel, ProtocolInputModel, ResourceIdentifierValue
from ...services import LibraryServiceRegistry
from ...services.media.access import list_media_capabilities
from ...services.media.exports.export import create_export_destination, schedule_asset_export
from ...services.media.exports.verification import verify_export_operation
from ...services.media.imports.commit import commit_import_plan
from ...services.media.imports.preview import build_import_preview, read_import_plan
from ...services.media.imports.retry import retry_import_operation
from ...services.media.operations import cancel_media_operation
from ...services.media.receipts import (
    list_operation_receipts,
    lookup_operation_receipt,
    lookup_preview_operation,
    read_operation_receipt,
)
from ..discovery import PublicOperationDefinition, validate_input_model
from . import construct_storage_operation, resolve_equipment_selector_names
from .assets_inputs import AssetExportInput

if TYPE_CHECKING:
    from ...app import AstroPhotoApplication


OPERATION_CATEGORY_NAME = "assets"


class PlanReadInput(MediaPageInput):
    """MCP input for reading one import preview."""

    import_preview_identifier: str = Field(alias="preview_id")


class OperationGetInput(MediaPageInput):
    """MCP input for reading one media operation."""

    media_operation_identifier: int = Field(alias="operation_id")


class OperationCancelInput(ProtocolInputModel):
    """MCP input for requesting one media operation cancellation."""

    media_operation_identifier: int = Field(alias="operation_id")


class ExportVerificationInput(ExportVerificationRequestInput):
    """MCP arguments for verifying one export operation."""

    media_operation_identifier: ResourceIdentifierValue = Field(alias="operation_id")


class MediaImportRetryInput(RetryImportInput):
    """MCP arguments for retrying one import operation."""

    media_operation_identifier: ResourceIdentifierValue = Field(alias="operation_id")


class AssetImportCommitInput(ProtocolInputModel):
    """MCP arguments for committing one ready import preview."""

    is_split_confirmed: bool = Field(default=False,alias="confirm_split")
    confirmed_location_targets: list[ImportLocationTarget] | None = Field(default=None, alias="targets", min_length=1)

    import_preview_identifier: ImportPreviewId = Field(alias="preview_id")


class AssetOperationLookupInput(
    ProtocolInputModel,
    json_schema_extra={"oneOf": [{"required": ["preview_id"]}, {"required": ["kind", "idempotency_key"]}]},
):
    """MCP arguments for locating one media operation."""

    import_preview_identifier: ImportPreviewId | None = Field(default=None, alias="preview_id")
    media_operation_kind: MediaOperationKind | None = Field(default=None, alias="kind")
    operation_idempotency_key: OperationIdempotencyKey | None = Field(default=None, alias="idempotency_key")

    @model_validator(mode="after")
    def validate_lookup_selector(self) -> Self:
        """Require exactly one preview identifier or idempotency lookup selector."""
        has_preview_identifier = self.import_preview_identifier is not None
        has_operation_kind = self.media_operation_kind is not None
        has_idempotency_key = self.operation_idempotency_key is not None
        if has_operation_kind != has_idempotency_key or has_preview_identifier == has_operation_kind:
            raise ValueError("Provide preview_id or kind and idempotency_key")
        return self


class MediaOperationResult(
    RootModel[AssetImportReceiptRecord | SequenceAppendReceiptRecord | AssetExportReceiptRecord | MediaOperationDetailRecord]
):
    """Preserve the operation-specific receipt shape or return operation detail."""


class FlatMediaImportInput(ProtocolInputModel):
    """Flat MCP arguments translated to the shared HTTP-neutral import model."""

    retry_target_input: ImportRetryTarget | None = Field(default=None, alias="retry_for")
    asset_media_type: AssetMediaType = Field(alias="media_type")
    source_file_paths: list[SourcePathValue] | None = Field(default=None, alias="paths")
    source_directory_path: SourcePathValue | None = Field(default=None, alias="directory")
    library_image_inputs: list[LibraryAssetInput] | None = Field(default=None, alias="images")
    sequence_frame_source: SequenceFrameSource | None = Field(default=None, alias="sequence_frame")
    import_preview_identifier: ImportPreviewId | None = Field(default=None, alias="preview_id")
    selected_plan_indices: list[NonNegativeInt] | None = Field(default=None, alias="indices")
    requested_display_name: DisplayNameValue | None = Field(default=None, alias="name")
    named_source_items: list[NamedSourceItem] | None = Field(default=None, alias="names")
    sequence_import_groups: list[SequenceImportGroupInput] | None = Field(default=None, alias="sequence_groups")
    target_directory_name: DisplayNameValue | None = Field(default=None, alias="directory_name")
    source_order_mode: Literal["natural", "explicit"] = Field(default="explicit", alias="order")
    should_keep_duplicates: bool = Field(default=False, alias="keep_duplicates")
    asset_frame_type: FrameTypeKind | None = Field(default=None, alias="frame_type")
    asset_role_kind: AssetRoleKind = Field(default="unknown", alias="role")
    is_asset_calibrated: bool | None | MISSING = Field(default=MISSING, alias="is_calibrated")
    asset_capture_notes: EquipmentNotesValue = Field(default=None, alias="notes")
    capture_metadata_input: CaptureMetadataInput | None = Field(default=None, alias="capture_fields")
    camera_profile_identifier: ResourceIdentifierValue | None = Field(default=None, alias="camera_id")
    camera_profile_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="camera")
    primary_optics_identifier: ResourceIdentifierValue | None = Field(default=None, alias="primary_optics_id")
    primary_optics_name: EquipmentProfileNameValue | None | MISSING = Field(default=MISSING, alias="primary_optics")
    equipment_setup_identifier: ResourceIdentifierValue | None = Field(default=None, alias="equipment_setup_id")
    equipment_setup_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="equipment_setup")
    filter_profile_identifier: ResourceIdentifierValue | None = Field(default=None, alias="filter_id")
    filter_profile_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="filter")
    is_historical_capture: bool = Field(default=False, alias="historical")
    append_target_sequence: SequenceAppendTarget | None = Field(default=None, alias="append_to")

    @model_validator(mode="after")
    def validate_source_selection(self) -> Self:
        """Require exactly one source and reject conflicting equipment selectors."""
        selected_source_flags = [
            self.source_file_paths is not None,
            self.source_directory_path is not None,
            self.library_image_inputs is not None,
            self.sequence_frame_source is not None,
            self.import_preview_identifier is not None,
        ]
        if sum(selected_source_flags) != 1 or (self.import_preview_identifier is None) != (self.selected_plan_indices is None):
            raise ValueError("Provide exactly one source; plan selections require preview_id and indices")
        selector_field_pairs = (
            ("camera_profile_name", "camera_profile_identifier", "camera", "camera_id"),
            ("primary_optics_name", "primary_optics_identifier", "primary_optics", "primary_optics_id"),
            ("equipment_setup_name", "equipment_setup_identifier", "equipment_setup", "equipment_setup_id"),
            ("filter_profile_name", "filter_profile_identifier", "filter", "filter_id"),
        )
        for selector_field_name, identifier_field_name, selector_public_name, identifier_public_name in selector_field_pairs:
            selector_field_value = getattr(self, selector_field_name)
            if selector_field_value is not MISSING and identifier_field_name in self.model_fields_set:
                raise ValueError(f"Provide {selector_public_name} or {identifier_public_name}, not both")
        return self

    def convert_to_shared_input(self, library_service_registry: LibraryServiceRegistry) -> MediaImportInput:
        """Translate flat MCP import arguments into the shared import model.

        Args:
            library_service_registry: Active library services for equipment resolution.

        Returns:
            Validated shared media import input.
        """
        if self.source_file_paths is not None:
            validated_media_source = validate_input_model(
                HostPathsSource,
                {"kind": "host_paths", "paths": self.source_file_paths},
            )
        elif self.source_directory_path is not None:
            validated_media_source = validate_input_model(
                HostDirectorySource,
                {"kind": "host_directory", "directory": self.source_directory_path},
            )
        elif self.library_image_inputs is not None:
            validated_media_source = validate_input_model(
                LibraryImagesSource,
                {"kind": "images", "items": self.library_image_inputs},
            )
        elif self.sequence_frame_source is not None:
            validated_media_source = self.sequence_frame_source
        else:
            validated_media_source = validate_input_model(
                PlanSelectionSource,
                {
                    "kind": "plan",
                    "preview_id": self.import_preview_identifier,
                    "indices": self.selected_plan_indices,
                },
            )
        shared_input_fields = self.model_dump(
            mode="python",
            by_alias=True,
            exclude={
                "source_file_paths",
                "source_directory_path",
                "library_image_inputs",
                "sequence_frame_source",
                "import_preview_identifier",
                "selected_plan_indices",
                "camera_profile_name",
                "primary_optics_name",
                "equipment_setup_name",
                "filter_profile_name",
            },
            exclude_unset=True,
        )
        resolved_equipment_identifiers = resolve_equipment_selector_names(
            library_service_registry.asset_record_service.database_transaction_manager,
            camera_profile_name=self.camera_profile_name,
            primary_optics_name=self.primary_optics_name,
            equipment_setup_name=self.equipment_setup_name,
            filter_profile_names=self.filter_profile_name,
            filter_public_field_name="filter",
        )
        shared_input_fields.update(resolved_equipment_identifiers)
        shared_input_fields["source"] = validated_media_source
        return validate_input_model(MediaImportInput, shared_input_fields)


def build_media_operations(
    application_runtime_owner: "AstroPhotoApplication[LibraryServiceRegistry]",
    *,
    operation_visibility_predicate: Callable[[], bool] = lambda: True,
    can_read_operation: Callable[[], bool] = lambda: True,
    can_write_operation: Callable[[], bool] = lambda: True,
) -> list[PublicOperationDefinition]:
    """Declare media import, export and durable-operation adapters.

    Args:
        application_runtime_owner: Application runtime owning library storage.
        operation_visibility_predicate: Dynamic category visibility check.
        can_read_operation: Dynamic read permission check.
        can_write_operation: Dynamic write permission check.

    Returns:
        Declared media operations for the assets category.
    """
    construct_domain_operation = partial(
        construct_storage_operation,
        application_runtime_owner,
        storage_operation_category=OPERATION_CATEGORY_NAME,
        operation_visibility_predicate=operation_visibility_predicate,
        can_read_operation=can_read_operation,
        can_write_operation=can_write_operation,
    )

    return [
        construct_domain_operation(
            storage_operation_name="media_capabilities",
            storage_operation_description="Read supported media probing and import capabilities.",
            storage_operation_model=EmptyInputModel,
            operation_output_model=MediaConversionCapabilityCatalog,
            storage_domain_action=lambda library_service_registry, validated_operation_input: list_media_capabilities(),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_import_preview",
            storage_operation_description=(
                "List matching local files in selection order. Decode after confirmation. For replacement, bind retry_for to one failed operation_id and unit_index. Review ignored data and order before submitting."
            ),
            storage_operation_model=FlatMediaImportInput,
            operation_output_model=AssetImportPlanRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: build_import_preview(
                library_service_registry.library_media_runtime,
                validated_operation_input.convert_to_shared_input(library_service_registry),
                should_defer_probe=True,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_import_plan",
            storage_operation_description="Refresh or page an import preview by preview ID.",
            storage_operation_model=PlanReadInput,
            operation_output_model=AssetImportPlanRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: read_import_plan(
                library_service_registry.library_media_runtime,
                validated_operation_input.import_preview_identifier,
                operation_page_cursor=validated_operation_input.after_page_cursor,
                maximum_page_import_item_count=validated_operation_input.maximum_item_count,
                operation_caller_scope="agent",
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_import_commit",
            storage_operation_description=(
                "Submit a ready import preview. Review per-unit targets with the user and pass targets, "
                "or confirm suggested split destinations with confirm_split."
            ),
            storage_operation_model=AssetImportCommitInput,
            operation_output_model=AcceptedMediaOperation,
            storage_domain_action=lambda library_service_registry, validated_operation_input: commit_import_plan(
                library_service_registry.library_media_runtime,
                validated_operation_input.import_preview_identifier,
                str(uuid4()),
                operation_caller_scope="agent",
                confirmed_location_targets=validated_operation_input.confirmed_location_targets,
                is_split_confirmed=validated_operation_input.is_split_confirmed,
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_import_retry",
            storage_operation_description=(
                "Retry unfinished units. For a changed source use a preview bound to one failed unit, after the user confirms the replacement."
            ),
            storage_operation_model=MediaImportRetryInput,
            operation_output_model=AcceptedMediaOperation,
            storage_domain_action=lambda library_service_registry, validated_operation_input: retry_import_operation(
                library_service_registry.library_media_runtime,
                validated_operation_input.media_operation_identifier,
                validated_operation_input,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_operation_list",
            storage_operation_description="List media operations by kind and state view.",
            storage_operation_model=OperationListInput,
            operation_output_model=MediaOperationPageResponse,
            storage_domain_action=lambda library_service_registry, validated_operation_input: list_operation_receipts(
                library_service_registry.library_media_runtime,
                validated_operation_input,
                operation_caller_scope="agent",
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_operation_get",
            storage_operation_description=(
                "Read the import or export receipt, or the safe operation summary for another supported kind. Never returns source or destination paths."
            ),
            storage_operation_model=OperationGetInput,
            operation_output_model=MediaOperationResult,
            storage_domain_action=lambda library_service_registry, validated_operation_input: read_operation_receipt(
                library_service_registry.library_media_runtime,
                validated_operation_input.media_operation_identifier,
                after_page_cursor=validated_operation_input.after_page_cursor,
                maximum_item_count=validated_operation_input.maximum_item_count,
                operation_caller_scope="agent",
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_operation_lookup",
            storage_operation_description="Find an operation by preview ID or kind and idempotency key.",
            storage_operation_model=AssetOperationLookupInput,
            operation_output_model=MediaOperationDetailRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                lookup_preview_operation(
                    library_service_registry.library_media_runtime,
                    validated_operation_input.import_preview_identifier,
                    operation_caller_scope="agent",
                )
                if validated_operation_input.import_preview_identifier is not None
                else lookup_operation_receipt(
                    library_service_registry.library_media_runtime,
                    validated_operation_input.media_operation_kind,
                    validated_operation_input.operation_idempotency_key,
                    operation_caller_scope="agent",
                )
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_operation_cancel",
            storage_operation_description="Request cancellation of an active import or export.",
            storage_operation_model=OperationCancelInput,
            operation_output_model=OperationCancellationReceipt,
            storage_domain_action=lambda library_service_registry, validated_operation_input: cancel_media_operation(
                library_service_registry.library_media_runtime,
                validated_operation_input.media_operation_identifier,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_export_destination",
            storage_operation_description=(
                "Authorize only the export directory explicitly supplied by the user in this request. The result contains no path."
            ),
            storage_operation_model=ExportDestinationInput,
            operation_output_model=ExportDestinationRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: create_export_destination(
                library_service_registry.library_media_runtime,
                validated_operation_input,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_export",
            storage_operation_description=(
                "Export all registered files for the selected asset, including excluded sequence frames, to a currently authorized destination."
            ),
            storage_operation_model=AssetExportInput,
            operation_output_model=AcceptedMediaOperation,
            storage_domain_action=lambda library_service_registry, validated_operation_input: schedule_asset_export(
                library_service_registry.library_media_runtime,
                validated_operation_input.target_asset_identifier,
                validated_operation_input,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_export_verify",
            storage_operation_description=(
                "Verify the original export output after the user reselects its directory. This never copies or repeats the export."
            ),
            storage_operation_model=ExportVerificationInput,
            operation_output_model=AcceptedMediaOperation,
            storage_domain_action=lambda library_service_registry, validated_operation_input: verify_export_operation(
                library_service_registry.library_media_runtime,
                validated_operation_input.media_operation_identifier,
                validated_operation_input,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
    ]
