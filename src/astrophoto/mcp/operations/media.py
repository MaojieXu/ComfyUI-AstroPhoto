"""MCP adapters for the supported media import and operation APIs."""

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from pydantic import MISSING, ConfigDict, NonNegativeInt, RootModel, model_validator

from ...domain.assets import AssetMediaType, AssetRoleKind, FrameTypeKind
from ...schemas.assets import CaptureFieldsInput, Notes
from ...schemas.schema_models import Empty, InputModel, ResourceId
from ...schemas.equipment_common import ProfileName
from ...schemas.media import (
    AcceptedOperation,
    AppendReceipt,
    AppendTarget,
    CancelReceipt,
    DisplayName,
    ExportDestination,
    ExportDestinationInput,
    ExportReceipt,
    ExportVerifyInput,
    HostDirectorySource,
    HostPathsSource,
    IdempotencyKey,
    ImportPlan,
    ImportReceipt,
    LibraryAssetInput,
    LibraryImagesSource,
    MediaCapabilities,
    MediaImportInput,
    MediaOperationKind,
    MediaPageInput,
    NamedSourceItem,
    OperationDetail,
    OperationListInput,
    OperationPage,
    PlanSelectionSource,
    PreviewId,
    RetryImportInput,
    RetryTarget,
    SequenceFrameSource,
    SourcePath,
)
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

    preview_id: str


class OperationGetInput(MediaPageInput):
    """MCP input for reading one media operation."""

    operation_id: int


class OperationCancelInput(InputModel):
    """MCP input for requesting one media operation cancellation."""

    operation_id: int


class ExportVerificationInput(ExportVerifyInput):
    """MCP arguments for verifying one export operation."""

    operation_id: ResourceId


class MediaImportRetryInput(RetryImportInput):
    """MCP arguments for retrying one import operation."""

    operation_id: ResourceId


class AssetImportCommitInput(InputModel):
    """MCP arguments for committing one ready import preview."""

    preview_id: PreviewId


class AssetOperationLookupInput(InputModel):
    """MCP arguments for locating one media operation."""

    model_config = ConfigDict(json_schema_extra={"oneOf": [{"required": ["preview_id"]}, {"required": ["kind", "idempotency_key"]}]})
    preview_id: PreviewId | None = None
    kind: MediaOperationKind | None = None
    idempotency_key: IdempotencyKey | None = None

    @model_validator(mode="after")
    def validate_lookup_selector(self):
        """Require exactly one preview identifier or idempotency lookup selector."""
        has_preview_identifier = self.preview_id is not None
        has_idempotency_selector = self.kind is not None and self.idempotency_key is not None
        if has_preview_identifier == has_idempotency_selector or ((self.kind is None) != (self.idempotency_key is None)):
            raise ValueError("Provide preview_id or kind and idempotency_key")
        return self


class MediaOperationResult(RootModel[ImportReceipt | AppendReceipt | ExportReceipt | OperationDetail]):
    """Preserve the operation-specific receipt shape or return operation detail."""


class FlatMediaImportInput(InputModel):
    """Flat MCP arguments translated to the shared HTTP-neutral import model."""

    retry_for: RetryTarget | None = None
    media_type: AssetMediaType
    paths: list[SourcePath] | None = None
    directory: SourcePath | None = None
    images: list[LibraryAssetInput] | None = None
    sequence_frame: SequenceFrameSource | None = None
    preview_id: PreviewId | None = None
    indices: list[NonNegativeInt] | None = None
    name: DisplayName | None = None
    names: list[NamedSourceItem] | None = None
    directory_name: DisplayName | None = None
    order: Literal["natural", "explicit"] = "natural"
    keep_duplicates: bool = False
    frame_type: FrameTypeKind | None = None
    role: AssetRoleKind = "unknown"
    is_calibrated: bool | None | MISSING = MISSING
    notes: Notes = None
    capture_fields: CaptureFieldsInput | None = None
    camera_id: ResourceId | None = None
    camera: ProfileName | MISSING = MISSING
    primary_optics_id: ResourceId | None = None
    primary_optics: ProfileName | None | MISSING = MISSING
    equipment_setup_id: ResourceId | None = None
    equipment_setup: ProfileName | MISSING = MISSING
    filter_id: ResourceId | None = None
    filter: ProfileName | MISSING = MISSING
    historical: bool = False
    append_to: AppendTarget | None = None

    @model_validator(mode="after")
    def validate_source_selection(self):
        """Require exactly one source and reject conflicting equipment selectors."""
        selected_source_flags = [
            self.paths is not None,
            self.directory is not None,
            self.images is not None,
            self.sequence_frame is not None,
            self.preview_id is not None,
        ]
        if sum(selected_source_flags) != 1 or ((self.preview_id is None) != (self.indices is None)):
            raise ValueError("Provide exactly one source; plan selections require preview_id and indices")
        for selector_field_name in ("camera", "primary_optics", "equipment_setup", "filter"):
            selector_field_value = getattr(self, selector_field_name)
            if selector_field_value is not MISSING and selector_field_name + "_id" in self.model_fields_set:
                raise ValueError(f"Provide {selector_field_name} or {selector_field_name}_id, not both")
        return self

    def convert_to_shared_input(self, library_service_registry: LibraryServiceRegistry) -> MediaImportInput:
        """Translate flat MCP import arguments into the shared import model.

        Args:
            library_service_registry: Active library services for equipment resolution.

        Returns:
            Validated shared media import input.
        """
        if self.paths is not None:
            validated_media_source = validate_input_model(
                HostPathsSource,
                {"kind": "host_paths", "paths": self.paths},
            )
        elif self.directory is not None:
            validated_media_source = validate_input_model(
                HostDirectorySource,
                {"kind": "host_directory", "directory": self.directory},
            )
        elif self.images is not None:
            validated_media_source = validate_input_model(
                LibraryImagesSource,
                {"kind": "images", "items": self.images},
            )
        elif self.sequence_frame is not None:
            validated_media_source = self.sequence_frame
        else:
            validated_media_source = validate_input_model(
                PlanSelectionSource,
                {"kind": "plan", "preview_id": self.preview_id, "indices": self.indices},
            )
        shared_input_fields = self.model_dump(
            mode="python",
            exclude={
                "paths",
                "directory",
                "images",
                "sequence_frame",
                "preview_id",
                "indices",
                "camera",
                "primary_optics",
                "equipment_setup",
                "filter",
            },
            exclude_unset=True,
        )
        resolved_equipment_identifiers = resolve_equipment_selector_names(
            library_service_registry.asset_record_service.database_transaction_manager,
            camera_profile_name=self.camera,
            primary_optics_name=self.primary_optics,
            equipment_setup_name=self.equipment_setup,
            filter_profile_names=self.filter,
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

    def read_operation_input(library_service_registry: LibraryServiceRegistry, operation_get_input: OperationGetInput):
        """Read one operation receipt or public operation detail."""
        return read_operation_receipt(
            library_service_registry.library_media_runtime,
            operation_get_input.operation_id,
            after_page_cursor=operation_get_input.after,
            maximum_item_count=operation_get_input.limit,
            operation_caller_scope="agent",
        )

    return [
        construct_domain_operation(
            storage_operation_name="media_capabilities",
            storage_operation_description="Read supported media probing and import capabilities.",
            storage_operation_model=Empty,
            operation_output_model=MediaCapabilities,
            storage_domain_action=lambda library_service_registry, validated_operation_input: list_media_capabilities(),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_import_preview",
            storage_operation_description=(
                "Check selected sources. For replacement, bind retry_for to one failed operation_id and unit_index. Review ignored data and order before submitting."
            ),
            storage_operation_model=FlatMediaImportInput,
            operation_output_model=ImportPlan,
            storage_domain_action=lambda library_service_registry, validated_operation_input: build_import_preview(
                library_service_registry.library_media_runtime,
                validated_operation_input.convert_to_shared_input(library_service_registry),
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_import_plan",
            storage_operation_description="Refresh or page an import preview by preview ID.",
            storage_operation_model=PlanReadInput,
            operation_output_model=ImportPlan,
            storage_domain_action=lambda library_service_registry, validated_operation_input: read_import_plan(
                library_service_registry.library_media_runtime,
                validated_operation_input.preview_id,
                operation_page_cursor=validated_operation_input.after,
                maximum_page_import_item_count=validated_operation_input.limit,
                operation_caller_scope="agent",
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_import_commit",
            storage_operation_description="Submit a ready import preview.",
            storage_operation_model=AssetImportCommitInput,
            operation_output_model=AcceptedOperation,
            storage_domain_action=lambda library_service_registry, validated_operation_input: commit_import_plan(
                library_service_registry.library_media_runtime,
                validated_operation_input.preview_id,
                str(uuid4()),
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_import_retry",
            storage_operation_description=(
                "Retry unfinished units. For a changed source use a preview bound to one failed unit, after the user confirms the replacement."
            ),
            storage_operation_model=MediaImportRetryInput,
            operation_output_model=AcceptedOperation,
            storage_domain_action=lambda library_service_registry, validated_operation_input: retry_import_operation(
                library_service_registry.library_media_runtime,
                validated_operation_input.operation_id,
                validated_operation_input,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_operation_list",
            storage_operation_description="List media operations by kind and state view.",
            storage_operation_model=OperationListInput,
            operation_output_model=OperationPage,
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
            storage_domain_action=read_operation_input,
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_operation_lookup",
            storage_operation_description="Find an operation by preview ID or kind and idempotency key.",
            storage_operation_model=AssetOperationLookupInput,
            operation_output_model=OperationDetail,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                lookup_preview_operation(
                    library_service_registry.library_media_runtime,
                    validated_operation_input.preview_id,
                    operation_caller_scope="agent",
                )
                if validated_operation_input.preview_id is not None
                else lookup_operation_receipt(
                    library_service_registry.library_media_runtime,
                    validated_operation_input.kind,
                    validated_operation_input.idempotency_key,
                    operation_caller_scope="agent",
                )
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_operation_cancel",
            storage_operation_description="Request cancellation of an active import or export.",
            storage_operation_model=OperationCancelInput,
            operation_output_model=CancelReceipt,
            storage_domain_action=lambda library_service_registry, validated_operation_input: cancel_media_operation(
                library_service_registry.library_media_runtime,
                validated_operation_input.operation_id,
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
            operation_output_model=ExportDestination,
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
            operation_output_model=AcceptedOperation,
            storage_domain_action=lambda library_service_registry, validated_operation_input: schedule_asset_export(
                library_service_registry.library_media_runtime,
                validated_operation_input.asset_id,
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
            operation_output_model=AcceptedOperation,
            storage_domain_action=lambda library_service_registry, validated_operation_input: verify_export_operation(
                library_service_registry.library_media_runtime,
                validated_operation_input.operation_id,
                validated_operation_input,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
    ]
