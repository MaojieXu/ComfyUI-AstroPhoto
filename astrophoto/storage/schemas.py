"""Typed HTTP envelopes for the library lifecycle."""

from typing import Annotated, Literal

from pydantic import MISSING, Field, model_validator

from ..api.contract import CanonicalId, ExpectedRevision, HostPath, InputModel, OutputModel, QueryModel
from .lifecycle import StoragePhase, StorageStep
from .operations import ImportStatusValue
from .reset import ResetStep


class DataRoot(OutputModel):
    path: str
    source: str


class StorageCapabilities(OutputModel):
    write: bool
    import_: bool = Field(alias="import")


class StorageFailure(OutputModel):
    code: str
    message: str
    details: dict | None = None
    diagnostic_id: str | None = None


class Notice(OutputModel):
    id: str
    type: str
    created_at: str
    details: dict


class DatabaseRecovery(InputModel):
    source_path: HostPath


class StorageResetRequest(InputModel):
    backup_directory: HostPath | None = None
    backup_id: CanonicalId | None = None


class NoticeAcknowledgement(InputModel):
    notice_ids: list[str]


class NoticeAcknowledged(OutputModel):
    acknowledged: list[str]


class DataRootRelocation(OutputModel):
    source: str
    target: str
    step: str
    processed: int
    total: int
    copy_bytes: int
    files: int


class StorageReset(OutputModel):
    step: ResetStep
    backup_path: str | None
    moved: list[str]
    copied_bytes: int | None = None
    total_bytes: int | None = None
    workspace_path: str | None = None
    workspace_created: bool = False
    error: StorageFailure | None
    pending: bool = False
    backup_available: bool = True
    backup_reselect: bool = False


class StorageStatus(OutputModel):
    status: StoragePhase | Literal["degraded"]
    lifecycle_status: StoragePhase
    step: StorageStep | None
    next_retry_at: str | None
    notices: list[Notice]
    notice_error: StorageFailure | None
    data_root: DataRoot
    storage_instance_id: CanonicalId | None
    capabilities: StorageCapabilities
    reason: str | None = None
    error: StorageFailure | None = None
    relocation: DataRootRelocation | None = None
    reset: StorageReset | None = None


class StorageLayoutReceipt(OutputModel):
    status: Literal["ready"]
    data_root: str
    created: list[str]
    checks: dict[str, Literal["ready"]]


class DefaultWorkspace(InputModel):
    default_workspace_id: CanonicalId


class CacheLimit(InputModel):
    max_size_gb: int | float


class SettingsUpdate(InputModel):
    expected_revision: ExpectedRevision
    workspace: DefaultWorkspace | MISSING = MISSING
    cache: CacheLimit | MISSING = MISSING

    @model_validator(mode="after")
    def check_change(self):
        if self.model_fields_set == {"expected_revision"}:
            raise ValueError("At least one setting must be supplied")
        return self


class StorageSettings(OutputModel):
    revision: int


class AddLocation(InputModel):
    path: HostPath
    name: str
    request_id: str | None = None


class UpdateLocation(InputModel):
    expected_revision: ExpectedRevision
    name: str | MISSING = MISSING
    enabled: bool | MISSING = MISSING
    default: bool | MISSING = MISSING

    @model_validator(mode="after")
    def check_change(self):
        if self.model_fields_set == {"expected_revision"} or self.default is False:
            raise ValueError("At least one location setting must be supplied")
        return self


class RelocateLocation(InputModel):
    new_path: HostPath
    allow_partial: bool = False


class RemoveLocation(InputModel):
    expected_revision: ExpectedRevision
    target_workspace_id: CanonicalId | MISSING = MISSING


class DirectoryQuery(QueryModel):
    path: str | None = None
    files: str | None = None


class PathReceipt(OutputModel):
    path: str


class DirectoryEntry(PathReceipt):
    name: str


class DirectoryListing(OutputModel):
    path: str | None
    parent: str | None
    directories: list[DirectoryEntry]
    files: list[DirectoryEntry] = Field(default_factory=list)


class NativePickerRequest(InputModel):
    kind: Literal["file", "files", "folder"]
    language: Literal["zh", "en"] | None = None


PickerStatus = Literal["selected", "cancelled", "busy", "unavailable"]


class NativePickerPath(OutputModel):
    status: PickerStatus
    path: str | None


class NativePickerPaths(OutputModel):
    status: PickerStatus
    paths: list[str]


class LocationReceipt(OutputModel):
    id: CanonicalId
    status: str


class LocationRemoval(OutputModel):
    removed: bool


class CacheConfigure(CacheLimit):
    path: HostPath
    expected_revision: ExpectedRevision


class CacheStatus(OutputModel):
    path: str
    status: str


class CacheClear(InputModel):
    scope: str


class CacheClearReceipt(OutputModel):
    removed: int
    removed_bytes: int
    skipped: int
    failed: int


# Keep byte quantities exactly representable by both HTTP clients.
QuotaBytes = Annotated[int, Field(ge=0, le=2**53 - 1)] | None


class VolumeUpdate(InputModel):
    quota_bytes: QuotaBytes
    expected_revision: ExpectedRevision


class VolumeStatus(OutputModel):
    id: str


class LocationPolicy(InputModel):
    expected_revision: ExpectedRevision
    order: list[CanonicalId]
    quotas: dict[CanonicalId, QuotaBytes]


class Updated(OutputModel):
    updated: bool


class MigrationToPath(InputModel):
    workspace_id: CanonicalId
    target_path: HostPath


class MigrationBetweenWorkspaces(InputModel):
    workspace_id: CanonicalId
    target_workspace_id: CanonicalId
    amount: int | float
    unit: Literal["GB", "%"]


class MigrationRootTarget(InputModel):
    target_path: HostPath


class MigrationStartToPath(MigrationToPath):
    idempotency_key: str


class MigrationStartFromPlan(InputModel):
    plan_id: CanonicalId
    option_id: str
    idempotency_key: str


class MigrationPreflight(OutputModel):
    plan_id: CanonicalId
    source: str
    target: str


class RootPreflight(OutputModel):
    source: str
    target: str


class OperationId(OutputModel):
    operation_id: CanonicalId


class OperationStatus(OperationId):
    kind: str
    phase: str
    status: ImportStatusValue | MISSING = MISSING


class OperationList(OutputModel):
    operations: list[OperationStatus]


class DiscardMigration(InputModel):
    confirm: bool = False


class DiscardReceipt(OutputModel):
    files: list[str]
    removed: int
