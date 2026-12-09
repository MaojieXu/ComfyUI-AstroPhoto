"""Wire contracts for host-path imports, catalog submissions and job receipts."""

from typing import Annotated, ClassVar, Literal

from pydantic import (
    Field, MISSING, NonNegativeInt, PositiveInt, ValidationError, WrapValidator,
    model_validator,
)

from ...api.contract import CanonicalId, ExpectedRevision, InputModel, OutputModel
from ...core.errors import StorageError
from ...storage.operations import ImportStatusValue
from ..catalog.schemas import CalibrationState, CaptureFields, ComparisonItem, FrameType, MasterIds, Name, Notes, OpticalSelection
from ..library.schemas import AssetProperties
from ..projects.schemas import LogicalPath
from . import MAX_FILES

CalibrationType = Literal["bias", "dark", "dark_flat", "flat"]


class NamedImport(OpticalSelection):
    name: Name
    notes: Notes | None | MISSING = MISSING


class SubframeSource(NamedImport, CaptureFields):
    kind: Literal["subframe_collection"]
    frame_type: FrameType | MISSING = MISSING
    calibration_state: CalibrationState | MISSING = MISSING


class SubframeImport(SubframeSource):
    master_ids: MasterIds | MISSING = MISSING


class VideoImport(NamedImport):
    kind: Literal["video"]


class ImageImport(NamedImport, CaptureFields):
    kind: Literal["image_result"]
    asset_type: Literal["image_result"] | MISSING = MISSING
    master_type: None | MISSING = MISSING
    camera_id: CanonicalId | None | MISSING = MISSING


class MasterFields(NamedImport, CaptureFields):
    source_collection_id: CanonicalId | None | MISSING = MISSING
    source_collection_name: Name | None | MISSING = MISSING


class OrdinaryMasterImport(MasterFields):
    kind: Literal["image_result"]
    asset_type: Literal["master_frame"]
    master_type: Literal["light", "unknown"] | None | MISSING = MISSING
    camera_id: CanonicalId | None | MISSING = MISSING


class CalibrationFields(MasterFields):
    bias_calibration_state: CalibrationState | MISSING = MISSING
    master_type: CalibrationType
    camera_id: CanonicalId | None | MISSING = MISSING


class CalibrationImport(CalibrationFields):
    kind: Literal["calibration_master"]


class CalibrationImageImport(CalibrationFields):
    kind: Literal["image_result"]
    asset_type: Literal["master_frame"]


SingleFileCatalog = VideoImport | ImageImport | OrdinaryMasterImport | CalibrationImport | CalibrationImageImport
ImportCatalog = SubframeImport | SingleFileCatalog
AgentImportCatalog = SubframeSource | SingleFileCatalog
SourcePaths = Annotated[list[str], Field(min_length=1, max_length=MAX_FILES)]


def _idempotency_key(value, handler):
    try:
        return handler(value)
    except ValidationError as exc:
        raise StorageError("INVALID_IDEMPOTENCY_KEY") from exc


IdempotencyKey = Annotated[str, Field(min_length=1, max_length=128), WrapValidator(_idempotency_key)]


class SourceSelection(InputModel):
    sources: SourcePaths
    missing_sources_error: ClassVar[str] = "INVALID_REQUEST"

    @model_validator(mode="wrap")
    @classmethod
    def report_input_errors(cls, value, handler):
        try:
            return handler(value)
        except ValidationError as exc:
            errors = exc.errors(include_input=False, include_context=False, include_url=False)
            # A malformed envelope or explicit workspace ID is rejected before inspecting sources.
            for error in errors:
                location = error["loc"]
                if location[:1] == ("workspace_id",):
                    raise
                if len(location) == 1 and location != ("sources",) and error["type"] in {"missing", "extra_forbidden"}:
                    raise
            for error in errors:
                if error["loc"][:1] == ("sources",):
                    code = cls.missing_sources_error if error["type"] == "missing" else "INVALID_SOURCES"
                    raise StorageError(code) from exc
            raise


class ProjectTarget(InputModel):
    project_id: CanonicalId | None = None
    project_name: Name | None = None
    parent_path: LogicalPath = "/"

    @model_validator(mode="after")
    def selector(self):
        if (self.project_id is None) == (self.project_name is None):
            raise ValueError("Choose project_id or project_name")
        return self


class ImportPreview(SourceSelection):
    missing_sources_error: ClassVar[str] = "INVALID_SOURCES"
    workspace_id: CanonicalId | MISSING = MISSING
    settings_revision: ExpectedRevision | MISSING = MISSING
    attributes: AssetProperties | MISSING = MISSING
    allow_duplicate: bool | MISSING = MISSING
    catalog: ImportCatalog | MISSING = MISSING
    project: ProjectTarget | MISSING = MISSING


class ImportSubmission(ImportPreview):
    idempotency_key: IdempotencyKey
    preview_id: CanonicalId | MISSING = MISSING


class CatalogImportSources(SourceSelection):
    operation_id: CanonicalId | MISSING = MISSING


class AgentCatalogImport(CatalogImportSources):
    catalog: AgentImportCatalog
    project: ProjectTarget | MISSING = MISSING


class TaskPath(InputModel):
    id: CanonicalId | Annotated[str, Field(pattern="^IMP-")]


class ImportErrorEntry(OutputModel):
    entry: PositiveInt
    code: Annotated[str, Field(min_length=1)]
    stage: str | MISSING = MISSING
    reason_code: str | MISSING = MISSING
    event_id: CanonicalId | MISSING = MISSING


class PreviewResult(OutputModel):
    workspace_id: CanonicalId
    file_count: NonNegativeInt
    size_bytes: NonNegativeInt
    free_bytes: NonNegativeInt
    failed: NonNegativeInt
    originals_retained: bool
    preview_id: CanonicalId | MISSING = MISSING
    errors: list[ImportErrorEntry] | MISSING = MISSING
    calibration: list[ComparisonItem] | MISSING = MISSING


class OperationId(OutputModel):
    operation_id: CanonicalId


class CatalogTask(OperationId):
    task: Annotated[str, Field(pattern=r"^IMP-[0-9A-F]{8}$")]


class ErrorCode(OutputModel):
    code: Annotated[str, Field(min_length=1)]
    stage: str | MISSING = MISSING
    reason_code: str | MISSING = MISSING
    event_id: CanonicalId | MISSING = MISSING


class BindingError(ErrorCode):
    master_ids: list[CanonicalId]


class ImportReceipt(OutputModel):
    total: NonNegativeInt | MISSING = MISSING
    processed: NonNegativeInt | MISSING = MISSING
    copied: NonNegativeInt | MISSING = MISSING
    skipped: NonNegativeInt | MISSING = MISSING
    failed: NonNegativeInt | MISSING = MISSING
    errors: Annotated[list[ImportErrorEntry], Field(max_length=100)] | MISSING = MISSING
    retryable: NonNegativeInt | MISSING = MISSING
    required_bytes: NonNegativeInt | MISSING = MISSING
    verification: Literal["size_and_stat"] | MISSING = MISSING
    cleanup_pending: bool | MISSING = MISSING
    collection_id: CanonicalId | MISSING = MISSING
    binding_error: BindingError | None | MISSING = MISSING
    catalog_id: CanonicalId | MISSING = MISSING
    catalog_name: str | MISSING = MISSING
    asset_type: Literal["subframe_collection", "master_frame", "image_result", "video"] | MISSING = MISSING
    project_reference: CanonicalId | MISSING = MISSING
    project_error: ErrorCode | MISSING = MISSING


class ImportStatus(OperationId):
    kind: Literal["import"]
    phase: Literal["queued", "preparing", "importing", "publishing", "completed", "failed", "cancelled"]
    status: ImportStatusValue
    workspace_id: CanonicalId | None
    receipt: ImportReceipt
    cancel_requested: bool
    error: ErrorCode | None


class AssetPath(OutputModel):
    path: str
