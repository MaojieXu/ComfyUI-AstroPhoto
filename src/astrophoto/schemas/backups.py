"""Browser-only requests for manual backup and recovery."""

from typing import Literal

from pydantic import Field

from .media import OperationIdempotencyKey
from .schema_models import ProtocolInputModel, ProtocolOutputModel, ResourceIdentifierValue
from .storage_management import StorageDirectorySelectionInput

type BackupContentMode = Literal["database", "full", "incremental"]


class RecoveryVersionRequest(ProtocolInputModel):
    """Permit offline recovery only from a user-selected local collection."""

    source_directory_grant: StorageDirectorySelectionInput = Field(alias="source")
    selected_restore_directory: StorageDirectorySelectionInput = Field(alias="directory")
    backup_version_id: ResourceIdentifierValue = Field(alias="version_id")
    storage_action_kind: Literal["restore"] = Field(alias="action")


class RecoverySubmissionRequest(RecoveryVersionRequest):
    """Bind the isolated restore to the approved review."""

    storage_confirmation_token: str = Field(alias="confirmation", min_length=1, max_length=1024)
    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")


class RecoveryLookupRequest(ProtocolInputModel):
    """Find a recovery operation in the current runtime."""

    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")


class BackupSettingsRequest(ProtocolInputModel):
    """Update a versioned destination and retention preferences together."""

    expected_settings_version: int = Field(alias="expected_version", ge=0)
    selected_backup_directory: StorageDirectorySelectionInput | None = Field(default=None, alias="directory")
    retained_version_count: int = Field(alias="keep", gt=0, le=2147483647)
    is_automatic_cleanup_enabled: bool = Field(alias="automatic_cleanup")


class BackupVersionSnapshot(ProtocolOutputModel):
    """One recoverable version in a specific collection."""

    backup_version_id: int = Field(alias="id")
    backup_content_mode: BackupContentMode = Field(alias="mode")
    created_at_utc: str
    copied_storage_bytes: int = Field(alias="copied_bytes")


class BackupHistoryResponse(ProtocolOutputModel):
    """List only published versions, keeping offline history visible."""

    backup_collection_object_bytes: int | None = Field(default=None, alias="file_bytes")
    backup_volume_id: int | None = Field(default=None, alias="volume_id")

    backup_directory_path: str | None = Field(alias="path")
    is_backup_online: bool = Field(alias="online")
    settings_row_version: int = Field(alias="version")
    retained_version_count: int = Field(alias="keep")
    is_automatic_cleanup_enabled: bool = Field(alias="automatic_cleanup")
    backup_version_entries: list[BackupVersionSnapshot] = Field(alias="versions")


class BackupImpactRequest(ProtocolInputModel):
    """Describe the requested operation before user confirmation."""

    storage_action_kind: Literal["backup", "restore", "backup_delete"] = Field(alias="action")
    backup_content_mode: BackupContentMode | None = Field(default=None, alias="mode")
    backup_version_id: ResourceIdentifierValue | None = Field(default=None, alias="version_id")
    selected_restore_directory: StorageDirectorySelectionInput | None = Field(default=None, alias="directory")


class BackupConfirmationRequest(BackupImpactRequest):
    """Bind the accepted impact to its destination and version."""

    storage_confirmation_token: str = Field(alias="confirmation", min_length=1, max_length=1024)


class BackupSubmissionRequest(BackupConfirmationRequest):
    """Replay a confirmed backup or restore after a lost response."""

    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")


class BackupImpactResponse(ProtocolOutputModel):
    """Explain required copies and missing files before any mutation."""

    backup_content_mode: BackupContentMode = Field(alias="mode")
    affected_asset_count: int = Field(alias="asset_count")
    affected_file_count: int = Field(alias="file_count")
    is_restore_recheck: bool = Field(default=False, alias="recheck")
    shared_object_count: int = Field(alias="shared_count")
    total_storage_bytes: int = Field(alias="total_bytes")
    missing_file_names: list[str] = Field(alias="missing")
    storage_action_blockers: list[str] = Field(alias="blockers")
    storage_confirmation_token: str | None = Field(alias="confirmation")


class BackupRemovalResponse(ProtocolOutputModel):
    """Report exactly what was removed or retained."""

    shared_object_count: int = Field(alias="shared_count")
    is_cleanup_pending: bool = Field(alias="cleanup_pending")
