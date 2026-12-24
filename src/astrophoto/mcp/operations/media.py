"""MCP adapters for the supported media import and operation APIs."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Literal, cast
from uuid import uuid4

from pydantic import MISSING, ConfigDict, NonNegativeInt, RootModel, model_validator

from ...core.receipts import CommittedWriteReceipt
from ...domain.assets import AssetMediaType, AssetRole, FrameType
from ...schemas.assets import CaptureFieldsInput, Notes
from ...schemas.common import Empty, InputModel, OutputModel, ResourceId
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
    MediaPageQuery,
    NamedSourceItem,
    OperationDetail,
    OperationListQuery,
    OperationPage,
    PlanSelectionSource,
    PreviewId,
    RetryImportInput,
    RetryTarget,
    SequenceFrameSource,
    SourcePath,
)
from ...services import LibraryServiceRegistry
from ...services.assets.equipment import resolve_equipment_names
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
from ..discovery import Operation, validate
from .assets_inputs import AssetExportArguments

if TYPE_CHECKING:
    from ...app import Application


CATEGORY = "assets"


class PlanReadInput(MediaPageQuery):
    preview_id: str


class OperationGetInput(MediaPageQuery):
    operation_id: int


class OperationCancelInput(InputModel):
    operation_id: int


class ExportVerifyArguments(ExportVerifyInput):
    operation_id: ResourceId


class RetryImportArguments(RetryImportInput):
    operation_id: ResourceId


class McpImportCommitInput(InputModel):
    preview_id: PreviewId


class McpOperationLookupInput(InputModel):
    model_config = ConfigDict(json_schema_extra={"oneOf": [{"required": ["preview_id"]}, {"required": ["kind", "idempotency_key"]}]})
    preview_id: PreviewId | None = None
    kind: MediaOperationKind | None = None
    idempotency_key: IdempotencyKey | None = None

    @model_validator(mode="after")
    def one_target(self):
        by_preview = self.preview_id is not None
        by_key = self.kind is not None and self.idempotency_key is not None
        if by_preview == by_key or ((self.kind is None) != (self.idempotency_key is None)):
            raise ValueError("Provide preview_id or kind and idempotency_key")
        return self


class OperationResult(RootModel[ImportReceipt | AppendReceipt | ExportReceipt | OperationDetail]):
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
    frame_type: FrameType | None = None
    role: AssetRole = "unknown"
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
    def one_source(self):
        selected = [
            self.paths is not None,
            self.directory is not None,
            self.images is not None,
            self.sequence_frame is not None,
            self.preview_id is not None,
        ]
        if sum(selected) != 1 or ((self.preview_id is None) != (self.indices is None)):
            raise ValueError("Provide exactly one source; plan selections require preview_id and indices")
        for field in ("camera", "primary_optics", "equipment_setup", "filter"):
            name = getattr(self, field)
            if name is not MISSING and field + "_id" in self.model_fields_set:
                raise ValueError(f"Provide {field} or {field}_id, not both")
        return self

    def to_shared(self, services: LibraryServiceRegistry) -> MediaImportInput:
        if self.paths is not None:
            source = validate(HostPathsSource, {"kind": "host_paths", "paths": self.paths})
        elif self.directory is not None:
            source = validate(HostDirectorySource, {"kind": "host_directory", "directory": self.directory})
        elif self.images is not None:
            source = validate(LibraryImagesSource, {"kind": "images", "items": self.images})
        elif self.sequence_frame is not None:
            source = self.sequence_frame
        else:
            source = validate(PlanSelectionSource, {"kind": "plan", "preview_id": self.preview_id, "indices": self.indices})
        fields = self.model_dump(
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
        resolved = resolve_equipment_names(
            services.asset_record_service.database_transaction_manager,
            camera_profile_name=self.camera,
            primary_optics_name=self.primary_optics,
            equipment_setup_name=self.equipment_setup,
            filter_profile_names=self.filter,
        )
        fields.update(resolved)
        fields["source"] = source
        return validate(MediaImportInput, fields)


def media_operations(
    app: "Application[LibraryServiceRegistry]",
    *,
    visible: Callable[[], bool] = lambda: True,
    can_read: Callable[[], bool] = lambda: True,
    can_write: Callable[[], bool] = lambda: True,
) -> list[Operation]:
    def op[T: InputModel](name: str, description: str, parameters: type[T], output: type[OutputModel], action, *, read_only: bool):
        def execute(data: T) -> OutputModel | CommittedWriteReceipt:
            with app.storage.acquire_library_service_binding() as binding:
                return action(binding.active_library_services, data)

        permit = can_read if read_only else can_write
        return Operation(
            name=name,
            category=CATEGORY,
            description=description,
            parameters=parameters,
            output=output,
            execute=execute,
            read_only=read_only,
            visible=visible,
            allowed=lambda: app.runtime.trusted_local and permit(),
        )

    def get_operation(services: LibraryServiceRegistry, data: OperationGetInput):
        return read_operation_receipt(
            services.library_media_runtime,
            data.operation_id,
            after_page_cursor=data.after,
            maximum_item_count=data.limit,
            operation_caller_scope="agent",
        )

    return [
        op(
            "media_capabilities",
            "Read supported media probing and import capabilities.",
            Empty,
            MediaCapabilities,
            lambda s, _: list_media_capabilities(),
            read_only=True,
        ),
        op(
            "asset_import_preview",
            "Check selected sources. For replacement, bind retry_for to one failed operation_id and unit_index. Review ignored data and order before submitting.",
            FlatMediaImportInput,
            ImportPlan,
            lambda s, d: build_import_preview(s.library_media_runtime, d.to_shared(s), operation_caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_import_plan",
            "Refresh or page an import preview by preview ID.",
            PlanReadInput,
            ImportPlan,
            lambda s, d: read_import_plan(
                s.library_media_runtime,
                d.preview_id,
                operation_page_cursor=d.after,
                maximum_page_import_item_count=d.limit,
                operation_caller_scope="agent",
            ),
            read_only=True,
        ),
        op(
            "asset_import_commit",
            "Submit a ready import preview.",
            McpImportCommitInput,
            AcceptedOperation,
            lambda s, d: commit_import_plan(s.library_media_runtime, d.preview_id, str(uuid4()), operation_caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_import_retry",
            "Retry unfinished units. For a changed source use a preview bound to one failed unit, after the user confirms the replacement.",
            RetryImportArguments,
            AcceptedOperation,
            lambda s, d: retry_import_operation(s.library_media_runtime, d.operation_id, d, operation_caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_operation_list",
            "List media operations by kind and state view.",
            OperationListQuery,
            OperationPage,
            lambda s, d: list_operation_receipts(s.library_media_runtime, d, operation_caller_scope="agent"),
            read_only=True,
        ),
        op(
            "asset_operation_get",
            "Read the import or export receipt, or the safe operation summary for another supported kind. Never returns source or destination paths.",
            OperationGetInput,
            cast(type[OutputModel], OperationResult),
            get_operation,
            read_only=True,
        ),
        op(
            "asset_operation_lookup",
            "Find an operation by preview ID or kind and idempotency key.",
            McpOperationLookupInput,
            OperationDetail,
            lambda s, d: (
                lookup_preview_operation(s.library_media_runtime, d.preview_id, operation_caller_scope="agent")
                if d.preview_id is not None
                else lookup_operation_receipt(s.library_media_runtime, d.kind, d.idempotency_key, operation_caller_scope="agent")
            ),
            read_only=True,
        ),
        op(
            "asset_operation_cancel",
            "Request cancellation of an active import or export.",
            OperationCancelInput,
            CancelReceipt,
            lambda s, d: cancel_media_operation(s.library_media_runtime, d.operation_id, operation_caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_export_destination",
            "Authorize only the export directory explicitly supplied by the user in this request. The result contains no path.",
            ExportDestinationInput,
            ExportDestination,
            lambda s, d: create_export_destination(s.library_media_runtime, d, operation_caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_export",
            "Export all registered files for the selected asset, including excluded sequence frames, to a currently authorized destination.",
            AssetExportArguments,
            AcceptedOperation,
            lambda s, d: schedule_asset_export(s.library_media_runtime, d.asset_id, d, operation_caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_export_verify",
            "Verify the original export output after the user reselects its directory. This never copies or repeats the export.",
            ExportVerifyArguments,
            AcceptedOperation,
            lambda s, d: verify_export_operation(s.library_media_runtime, d.operation_id, d, operation_caller_scope="agent"),
            read_only=False,
        ),
    ]
