"""MCP adapters for the supported media import and operation APIs."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Literal, cast
from uuid import uuid4

from pydantic import MISSING, ConfigDict, NonNegativeInt, RootModel, model_validator

from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError
from ...core.receipts import Committed
from ...domain.assets import AssetMediaType, AssetRole, FrameType
from ...schemas.assets import CaptureFieldsInput, Notes
from ...schemas.common import Empty, InputModel, OutputModel, ResourceId
from ...schemas.equipment import EquipmentListInput
from ...schemas.equipment_common import ProfileName
from ...schemas.equipment_setup import SetupListInput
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
    SequenceFrameSource,
    SourcePath,
)
from ...services import Services
from ...services.media.access import capabilities
from ...services.media.exports.export import export_asset, export_destination
from ...services.media.exports.verification import verify_export
from ...services.media.imports.commit import commit
from ...services.media.imports.preview import preview, read_plan
from ...services.media.imports.retry import retry_import
from ...services.media.operations import cancel
from ...services.media.receipts import (
    export_receipt,
    import_receipt,
    lookup_operation,
    lookup_operation_by_preview,
    operation_detail,
    operation_page,
)
from ..discovery import Operation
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


def _resolve_name(services: Services, name: str, *, equipment_type: str | None = None) -> int:
    page = services.equipment.list(EquipmentListInput(exact_name=name, type=equipment_type, status="all", limit=2))
    if len(page.items) != 1:
        raise AstroPhotoError(
            ErrorCode.INVALID_REQUEST,
            details={
                "reason": "equipment_name_not_unique" if page.items else "equipment_name_not_found",
                "candidates": [{"id": item.id, "name": item.name} for item in page.items],
            },
        )
    return page.items[0].id


def _resolve_setup(services: Services, name: str) -> int:
    page = services.equipment_setups.list(SetupListInput(exact_name=name, status="all", limit=2))
    if len(page.items) != 1:
        raise AstroPhotoError(
            ErrorCode.INVALID_REQUEST,
            details={
                "reason": "setup_name_not_unique" if page.items else "setup_name_not_found",
                "candidates": [{"id": item.id, "name": item.name} for item in page.items],
            },
        )
    return page.items[0].id


class FlatMediaImportInput(InputModel):
    """Flat MCP arguments translated to the shared HTTP-neutral import model."""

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

    def to_shared(self, services: Services) -> MediaImportInput:
        if self.paths is not None:
            source = HostPathsSource(kind="host_paths", paths=self.paths)
        elif self.directory is not None:
            source = HostDirectorySource(kind="host_directory", directory=self.directory)
        elif self.images is not None:
            source = LibraryImagesSource(kind="images", items=self.images)
        elif self.sequence_frame is not None:
            source = self.sequence_frame
        else:
            source = PlanSelectionSource(kind="plan", preview_id=self.preview_id, indices=self.indices)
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
        for field, kind in (("camera", "camera"), ("primary_optics", "primary_optics"), ("filter", "filter")):
            value = getattr(self, field)
            if value is not MISSING and value is not None:
                fields[field + "_id"] = _resolve_name(services, value, equipment_type=kind)
        if self.equipment_setup is not MISSING:
            fields["equipment_setup_id"] = _resolve_setup(services, self.equipment_setup)
        fields["source"] = source
        return MediaImportInput.model_validate(fields)


def media_operations(
    app: "Application[Services]",
    *,
    visible: Callable[[], bool] = lambda: True,
    can_read: Callable[[], bool] = lambda: True,
    can_write: Callable[[], bool] = lambda: True,
) -> list[Operation]:
    def op[T: InputModel](name: str, description: str, parameters: type[T], output: type[OutputModel], action, *, read_only: bool):
        def execute(data: T) -> OutputModel | Committed:
            with app.storage.acquire() as binding:
                return action(binding.services, data)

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

    def get_operation(services: Services, data: OperationGetInput):
        detail = operation_detail(services.media, data.operation_id, caller_scope="agent")
        if detail.kind == "import":
            return import_receipt(services.media, data.operation_id, after=data.after, limit=data.limit, caller_scope="agent")
        if detail.kind == "export":
            return export_receipt(services.media, data.operation_id, caller_scope="agent")
        return detail

    return [
        op(
            "media_capabilities",
            "Read supported media probing and import capabilities.",
            Empty,
            MediaCapabilities,
            lambda s, _: capabilities(s.media),
            read_only=True,
        ),
        op(
            "asset_import_preview",
            "Check one explicitly selected host path, directory, or library source and return a plan.",
            FlatMediaImportInput,
            ImportPlan,
            lambda s, d: preview(s.media, d.to_shared(s), caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_import_plan",
            "Refresh or page an import preview by preview ID.",
            PlanReadInput,
            ImportPlan,
            lambda s, d: read_plan(s.media, d.preview_id, after=d.after, limit=d.limit, caller_scope="agent"),
            read_only=True,
        ),
        op(
            "asset_import_commit",
            "Submit a ready import preview.",
            McpImportCommitInput,
            AcceptedOperation,
            lambda s, d: commit(s.media, d.preview_id, str(uuid4()), caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_import_retry",
            "Retry selected recoverable import units, optionally using a fresh preview.",
            RetryImportArguments,
            AcceptedOperation,
            lambda s, d: retry_import(s.media, d.operation_id, d, caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_operation_list",
            "List media operations by kind and state view.",
            OperationListQuery,
            OperationPage,
            lambda s, d: operation_page(s.media, d, caller_scope="agent"),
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
                lookup_operation_by_preview(s.media, d.preview_id, caller_scope="agent")
                if d.preview_id is not None
                else lookup_operation(s.media, d.kind, d.idempotency_key, caller_scope="agent")
            ),
            read_only=True,
        ),
        op(
            "asset_operation_cancel",
            "Request cancellation of an active import or export.",
            OperationCancelInput,
            CancelReceipt,
            lambda s, d: cancel(s.media, d.operation_id, caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_export_destination",
            "Authorize only the export directory explicitly supplied by the user in this request. The result contains no path.",
            ExportDestinationInput,
            ExportDestination,
            lambda s, d: export_destination(s.media, d, caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_export",
            "Export all registered files for the selected asset, including excluded sequence frames, to a currently authorized destination.",
            AssetExportArguments,
            AcceptedOperation,
            lambda s, d: export_asset(s.media, d.asset_id, d, caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_export_verify",
            "Verify the original export output after the user reselects its directory. This never copies or repeats the export.",
            ExportVerifyArguments,
            AcceptedOperation,
            lambda s, d: verify_export(s.media, d.operation_id, d, caller_scope="agent"),
            read_only=False,
        ),
    ]
