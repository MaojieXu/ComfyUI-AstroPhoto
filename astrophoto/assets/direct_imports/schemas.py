"""Wire contracts for browser manifests, upload jobs and per-file receipts."""

from typing import Annotated, Literal

from pydantic import (
    AfterValidator, ConfigDict, Field, JsonValue, MISSING, StrictBool, ValidationError, model_validator,
)
from typing_extensions import NotRequired, TypedDict

from ...api.contract import CanonicalId, IdPath, InputModel, OutputModel
from ...core.errors import StorageError
from ...storage.import_planner import validate_import_filename
from ..catalog.schemas import ComparisonItem
from ..imports import MAX_FILES
from ..imports.schemas import IdempotencyKey, ImportCatalog, ProjectTarget
from ..library.schemas import AssetProperties

MAX_SAFE_INTEGER = 2**53 - 1
FileSize = Annotated[int, Field(strict=True, ge=0, le=MAX_SAFE_INTEGER)]
LastModified = Annotated[int, Field(strict=True, ge=-MAX_SAFE_INTEGER, le=MAX_SAFE_INTEGER)]


class ManifestFile(TypedDict):
    __pydantic_config__ = ConfigDict(extra="forbid")
    name: Annotated[str, AfterValidator(validate_import_filename)]
    size_bytes: FileSize
    last_modified_ms: NotRequired[LastModified]


class PreviewRequest(InputModel):
    files: Annotated[list[ManifestFile], Field(min_length=1, max_length=MAX_FILES, fail_fast=True)]
    settings_revision: int
    attributes: AssetProperties = Field(default_factory=AssetProperties)
    parallel: StrictBool = False
    workspace_ids: Annotated[list[CanonicalId], Field(min_length=1, json_schema_extra={"uniqueItems": True})] | None = None
    catalog: ImportCatalog | MISSING = MISSING
    project: ProjectTarget | MISSING = MISSING

    @model_validator(mode="wrap")
    @classmethod
    def manifest_errors(cls, value, handler):
        try:
            return handler(value)
        except ValidationError as exc:
            errors = exc.errors(include_input=False, include_context=False, include_url=False)
            if any(len(e["loc"]) == 1 and e["type"] in {"missing", "extra_forbidden"} for e in errors):
                raise
            if any(e["loc"] == ("settings_revision",) and e["type"] == "int_type" for e in errors):
                raise StorageError("REVISION_CONFLICT") from exc
            if any(e["loc"] == ("files",) and e["type"] in {"list_type", "too_short", "too_long"} for e in errors):
                raise StorageError("INVALID_SOURCES") from exc
            raise

    @model_validator(mode="after")
    def compatible_options(self):
        if {"catalog", "attributes"} <= self.model_fields_set:
            raise StorageError("INVALID_REQUEST")
        if self.workspace_ids is not None and not self.parallel:
            raise StorageError("INVALID_REQUEST")
        if "project" in self.model_fields_set and "catalog" not in self.model_fields_set:
            raise StorageError("INVALID_REQUEST")
        return self


class StartRequest(InputModel):
    preview_id: CanonicalId
    idempotency_key: IdempotencyKey


class UploadPath(IdPath):
    entry_id: CanonicalId


class UploadQuery(InputModel):
    workspace_id: str | None = None


class WorkspaceAllocation(OutputModel):
    workspace_id: CanonicalId
    lane: str
    file_count: int
    size_bytes: int


class PreviewResponse(OutputModel):
    preview_id: CanonicalId
    file_count: int
    failed: int
    size_bytes: int
    workspaces: list[WorkspaceAllocation]
    calibration: list[ComparisonItem] | MISSING = MISSING


class JobEntry(TypedDict):
    id: CanonicalId
    name: str
    size_bytes: int
    last_modified_ms: NotRequired[int]
    workspace_id: CanonicalId
    lane: str
    index: int
    status: Literal["pending", "copied", "failed"]
    error: str | None


class BindingError(OutputModel):
    code: str
    stage: str | MISSING = MISSING
    reason_code: str | MISSING = MISSING
    event_id: CanonicalId | MISSING = MISSING
    master_ids: list[CanonicalId]
    details: dict[str, JsonValue] | None = None


class JobResponse(OutputModel):
    id: CanonicalId
    group_id: CanonicalId | None
    phase: Literal["paused", "importing", "completed", "cancelled"]
    total: int
    copied: int
    failed: int
    pending: int
    entries: list[JobEntry]
    binding_error: BindingError | None
    project_reference: CanonicalId | MISSING = MISSING
    project_error: dict[str, str] | MISSING = MISSING


class FileReceipt(OutputModel):
    id: CanonicalId
    workspace_id: CanonicalId
    status: Literal["copied"]
