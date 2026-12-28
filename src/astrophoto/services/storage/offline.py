"""Select and recover authenticated local backups when the main library cannot open."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from threading import RLock

from ...core.config.system import RuntimeCacheSettings, RuntimeMediaSettings
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models.base import generate_record_timestamp_utc
from ...schemas.backups import (
    BackupHistoryResponse,
    BackupImpactResponse,
    BackupVersionSnapshot,
    RecoverySubmissionRequest,
    RecoveryVersionRequest,
)
from ...schemas.media import AcceptedMediaOperation, MediaOperationDetailRecord, MediaOperationErrorRecord
from ...schemas.storage_management import StorageDirectoryResponse, StorageDirectorySelectionInput
from ...storage.backups import BackupCollectionBinding, read_restore_checkpoint
from ...storage.library.runtime import LibraryStorageLifecycleManager
from ...storage.media import MediaDirectoryIdentity
from ...storage.volumes import inspect_storage_directory, validate_storage_location_separation
from ..assets.tokens import AssetTokenManager
from ..media.operations import _OperationCancelledError
from ..media.runner import AssetOperationRunner, MediaOperationControlState
from .backup_plan import BackupOperationPlan, inspect_restore_objects
from .capacity import VolumeCapacityManager
from .jobs import classify_storage_failure
from .recovery import recover_verified_restore, restore_backup_version


@dataclass(slots=True)
class RecoveryVolumeService:
    """Supply disk grants for a recovery task without consulting an unavailable catalog."""

    runtime_cache_settings: RuntimeCacheSettings
    volume_capacity_manager: VolumeCapacityManager


@dataclass(slots=True)
class RecoveryMediaService:
    """Recovery never receives access to an active library or its PostgreSQL credentials."""

    storage_management_service: RecoveryVolumeService
    media_runtime_settings: RuntimeMediaSettings


@dataclass(slots=True)
class RecoveryJobState:
    """Expose progress and cancellation in this runtime when PostgreSQL is unavailable."""

    media_runtime_service: RecoveryMediaService
    recovery_job_receipt: MediaOperationDetailRecord
    operation_control_state: MediaOperationControlState | None = None
    receipt_state_lock: RLock = field(default_factory=RLock)

    def check_storage_cancellation(self) -> None:
        """Stop before the next file or before publication."""
        if self.operation_control_state and self.operation_control_state.is_stop_requested:
            raise _OperationCancelledError

    def set_operation_progress(self, operation_phase_kind: str, completed_item_count: int | None = None) -> None:
        """Publish one coherent progress snapshot.

        Args:
            operation_phase_kind: Current recovery phase.
            completed_item_count: Number of physically verified copies.
        """
        with self.receipt_state_lock:
            self.check_storage_cancellation()
            updated_receipt_fields = {
                "operation_phase_kind": operation_phase_kind,
                "operation_status_kind": "running",
                "updated_at_utc": generate_record_timestamp_utc(),
                "is_operation_cancellable": operation_phase_kind != "committed",
            }
            if completed_item_count is not None:
                updated_receipt_fields["processed_item_count"] = completed_item_count
            self.recovery_job_receipt = self.recovery_job_receipt.model_copy(update=updated_receipt_fields)

    def run_recovery_job(self, backup_operation_plan: BackupOperationPlan, operation_control_state: MediaOperationControlState) -> None:
        """Restore into an empty root or finish checking an approved prior copy.

        Args:
            backup_operation_plan: Approved external source and empty target.
            operation_control_state: Managed worker and cancellation state.
        """
        self.operation_control_state = operation_control_state
        updated_receipt_fields = {"operation_phase_kind": "finished", "is_operation_cancellable": False}
        try:
            self.set_operation_progress("preparing")
            if backup_operation_plan.restore_checkpoint_fields:
                self.set_operation_progress("committed", len(backup_operation_plan.backup_manifest_fields["members"]))
                recovery_result_fields = recover_verified_restore(backup_operation_plan.restore_checkpoint_fields)
            else:
                recovery_result_fields = restore_backup_version(backup_operation_plan, self).storage_result_fields
            updated_receipt_fields.update(
                operation_status_kind="completed", operation_result_payload=recovery_result_fields
            )
        except _OperationCancelledError:
            updated_receipt_fields.update(operation_status_kind="cancelled")
        except Exception as recovery_failure_error:
            failure_reason_code = classify_storage_failure(recovery_failure_error)
            updated_receipt_fields.update(
                operation_status_kind="failed",
                operation_error_record=MediaOperationErrorRecord(
                    code=failure_reason_code, reason_code=failure_reason_code, stage="restore", request_id=None
                ),
            )
        with self.receipt_state_lock:
            self.recovery_job_receipt = self.recovery_job_receipt.model_copy(
                update={**updated_receipt_fields, "updated_at_utc": generate_record_timestamp_utc()}
            )


class OfflineRecoveryService:
    """Bind actions to a single trusted host lifetime and an unavailable source."""

    def __init__(
        self,
        application_runtime_id: str,
        library_storage_manager: LibraryStorageLifecycleManager,
        media_operation_runner: AssetOperationRunner,
        runtime_cache_settings: RuntimeCacheSettings,
    ) -> None:
        """Create an isolated admission scope without acquiring the main database.

        Args:
            application_runtime_id: Owner of all short-lived grants.
            library_storage_manager: Source state and path only.
            media_operation_runner: Shared managed worker scheduler.
            runtime_cache_settings: Minimum disk headroom.
        """
        self.library_storage_manager = library_storage_manager
        self.media_operation_runner = media_operation_runner
        self.recovery_token_manager = AssetTokenManager(application_runtime_id, "offline")
        self.recovery_media_service = RecoveryMediaService(
            RecoveryVolumeService(runtime_cache_settings, VolumeCapacityManager(runtime_cache_settings.minimum_free_bytes)),
            media_operation_runner.media_runtime_settings,
        )
        self.recovery_state_lock = RLock()
        self.recovery_jobs_by_key: dict[str, tuple[dict, RecoveryJobState]] = {}

    def check_recovery_scope(self) -> None:
        """Never allow runtime-only routes to stand in for a healthy library."""
        if self.library_storage_manager.read_library_storage_snapshot()[0] != "unavailable":
            raise AstroPhotoError(ApplicationErrorCode.UNAUTHORIZED_STORAGE_OPERATION)

    def create_storage_directory_grant(self, selected_directory_path: Path, directory_selection_purpose: str) -> StorageDirectoryResponse:
        """Limit each native selection to its own action.

        Args:
            selected_directory_path: Path returned by the native picker.
            directory_selection_purpose: Source or empty destination.
        """
        self.check_recovery_scope()
        if directory_selection_purpose not in ("backup", "restore"):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        selected_directory_identity = inspect_storage_directory(selected_directory_path)
        return StorageDirectoryResponse(
            status="selected",
            path=str(selected_directory_path),
            token=self.recovery_token_manager.create_confirmation_token(
                directory_selection_purpose, (str(selected_directory_path), selected_directory_identity.encode_directory_identity())
            ),
        )

    def _verify_recovery_directory(
        self, directory_selection_request: StorageDirectorySelectionInput, directory_selection_purpose: str
    ) -> tuple[Path, MediaDirectoryIdentity]:
        """Check a fresh folder grant and its live identity.

        Args:
            directory_selection_request: Browser selection.
            directory_selection_purpose: Required purpose.
        """
        self.check_recovery_scope()
        selected_directory_path = Path(directory_selection_request.selected_directory_path)
        selected_directory_identity = inspect_storage_directory(selected_directory_path)
        self.recovery_token_manager.verify_confirmation_token(
            directory_selection_purpose,
            (str(selected_directory_path), selected_directory_identity.encode_directory_identity()),
            directory_selection_request.directory_selection_token,
        )
        return selected_directory_path, selected_directory_identity

    def read_recovery_history(self, directory_selection_request: StorageDirectorySelectionInput) -> BackupHistoryResponse:
        """Read locally protected published versions without needing the old database.

        Args:
            directory_selection_request: Source folder grant.
        """
        backup_root_path, _ = self._verify_recovery_directory(directory_selection_request, "backup")
        backup_collection_binding = BackupCollectionBinding.open_backup_collection(backup_root_path)
        backup_version_entries = []
        for backup_version_path in (backup_root_path / "versions").iterdir():
            if not backup_version_path.name.isdecimal() or len(backup_version_path.name) > 16:
                continue
            try:
                backup_manifest_fields = backup_collection_binding.read_backup_manifest(int(backup_version_path.name))
                backup_version_entries.append(
                    BackupVersionSnapshot(
                        id=backup_manifest_fields["id"],
                        mode=backup_manifest_fields["mode"],
                        created_at_utc=backup_manifest_fields["created_at_utc"],
                        copied_bytes=backup_manifest_fields["copied_bytes"],
                    )
                )
            except (ValueError, KeyError, OSError, TypeError):
                continue
        return BackupHistoryResponse(
            path=str(backup_root_path),
            online=True,
            version=0,
            keep=1,
            automatic_cleanup=False,
            versions=sorted(backup_version_entries, key=lambda backup_version_entry: backup_version_entry.backup_version_id, reverse=True),
        )

    def build_offline_restore_impact(
        self, recovery_version_request: RecoveryVersionRequest
    ) -> tuple[BackupOperationPlan, BackupImpactResponse]:
        """Bind the review to an independent destination before restoring.

        Args:
            recovery_version_request: Two short-lived grants and a version.
        """
        backup_root_path, _ = self._verify_recovery_directory(recovery_version_request.source_directory_grant, "backup")
        restore_directory_path, restore_directory_identity = self._verify_recovery_directory(
            recovery_version_request.selected_restore_directory, "restore"
        )
        protected_storage_roots = (backup_root_path, self.library_storage_manager.library_storage_layout.library_root_path)
        validate_storage_location_separation(restore_directory_path, protected_storage_roots)
        backup_collection_binding = BackupCollectionBinding.open_backup_collection(backup_root_path)
        backup_version_id = recovery_version_request.backup_version_id
        backup_manifest_fields = backup_collection_binding.read_backup_manifest(backup_version_id)
        restore_checkpoint_fields = read_restore_checkpoint(restore_directory_path, restore_directory_identity, backup_manifest_fields)
        missing_file_names = []
        total_storage_bytes = 0
        storage_action_blockers = []
        if not restore_checkpoint_fields:
            total_storage_bytes, missing_file_names = inspect_restore_objects(backup_collection_binding, backup_manifest_fields)
            restore_capacity_manager = self.recovery_media_service.storage_management_service.volume_capacity_manager
            available_write_bytes = restore_capacity_manager.update_volume_capacity(
                1, shutil.disk_usage(restore_directory_path).free, 0
            )
            if missing_file_names:
                storage_action_blockers.append("missing")
            if any(restore_directory_path.iterdir()):
                storage_action_blockers.append("not_empty")
            if total_storage_bytes > available_write_bytes:
                storage_action_blockers.append("capacity")
        confirmation_scope_fields = (
            backup_collection_binding.backup_collection_key,
            backup_version_id,
            backup_manifest_fields["digest"],
            str(restore_directory_path),
            restore_directory_identity.encode_directory_identity(),
            restore_checkpoint_fields,
        )
        return (
            BackupOperationPlan(
                backup_collection_binding,
                0,
                backup_manifest_fields["mode"],
                "restore",
                [],
                backup_version_id,
                backup_manifest_fields,
                restore_directory_path=restore_directory_path,
                restore_directory_identity=restore_directory_identity,
                storage_volume_id=1,
                confirmation_scope_fields=confirmation_scope_fields,
                restore_checkpoint_fields=restore_checkpoint_fields,
            ),
            BackupImpactResponse(
                mode=backup_manifest_fields["mode"],
                asset_count=backup_manifest_fields["asset_count"],
                file_count=backup_manifest_fields["file_count"],
                total_bytes=total_storage_bytes,
                recheck=bool(restore_checkpoint_fields),
                shared_count=0,
                blockers=storage_action_blockers,
                missing=missing_file_names,
                confirmation=None
                if storage_action_blockers
                else self.recovery_token_manager.create_confirmation_token("restore_version", confirmation_scope_fields),
            ),
        )

    def submit_recovery_request(self, recovery_submission_request: RecoverySubmissionRequest) -> AcceptedMediaOperation:
        """Reserve one independent recovery and retain the receipt across browser reconnections.

        Args:
            recovery_submission_request: Replayable reviewed selection.
        """
        self.check_recovery_scope()
        with self.recovery_state_lock:
            operation_idempotency_key = recovery_submission_request.operation_idempotency_key
            existing_recovery_job = self.recovery_jobs_by_key.get(operation_idempotency_key)
            recovery_request_fields = recovery_submission_request.model_dump(exclude={"storage_confirmation_token"})
            if existing_recovery_job:
                if recovery_request_fields != existing_recovery_job[0]:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                previous_recovery_receipt = existing_recovery_job[1].recovery_job_receipt
                return AcceptedMediaOperation(
                    kind="restore",
                    operation_id=previous_recovery_receipt.media_operation_identifier,
                    status=previous_recovery_receipt.operation_status_kind,
                )
            if any(
                recovery_job_state.recovery_job_receipt.operation_status_kind in ("queued", "running")
                for _, recovery_job_state in self.recovery_jobs_by_key.values()
            ):
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_OCCUPIED)
            backup_operation_plan, backup_impact_response = self.build_offline_restore_impact(recovery_submission_request)
            if backup_impact_response.storage_action_blockers:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            self.recovery_token_manager.verify_confirmation_token(
                "restore_version", backup_operation_plan.confirmation_scope_fields, recovery_submission_request.storage_confirmation_token
            )
            media_operation_id = len(self.recovery_jobs_by_key) + 1
            created_at_utc = generate_record_timestamp_utc()
            recovery_job_state = RecoveryJobState(
                self.recovery_media_service,
                MediaOperationDetailRecord(
                    operation_id=media_operation_id,
                    kind="restore",
                    status="queued",
                    phase="queued",
                    processed=0,
                    total=len(backup_operation_plan.backup_manifest_fields["members"]),
                    cancel_requested=False,
                    cancellable=True,
                    cleanup_pending=False,
                    created_at_utc=created_at_utc,
                    updated_at_utc=created_at_utc,
                    error=None,
                    resource_id=None,
                    retryable_units=[],
                    result=None,
                ),
            )
            self.media_operation_runner.submit_media_operation(
                media_operation_id,
                lambda operation_control_state: recovery_job_state.run_recovery_job(backup_operation_plan, operation_control_state),
            )
            self.recovery_jobs_by_key[operation_idempotency_key] = (recovery_request_fields, recovery_job_state)
            return AcceptedMediaOperation(kind="restore", operation_id=media_operation_id, status="queued")

    def read_recovery_status(
        self, *, media_operation_id: int | None = None, operation_idempotency_key: str | None = None, should_cancel_operation: bool = False
    ) -> MediaOperationDetailRecord:
        """Read or cancel only jobs in this offline runtime.

        Args:
            media_operation_id: Accepted task.
            operation_idempotency_key: Lookup on a lost submission response.
            should_cancel_operation: Explicit cancel action.
        """
        self.check_recovery_scope()
        with self.recovery_state_lock:
            for recovery_request_key, (_, recovery_job_state) in self.recovery_jobs_by_key.items():
                with recovery_job_state.receipt_state_lock:
                    current_job_receipt = recovery_job_state.recovery_job_receipt
                    if (
                        current_job_receipt.media_operation_identifier == media_operation_id
                        or recovery_request_key == operation_idempotency_key
                    ):
                        if should_cancel_operation and current_job_receipt.is_operation_cancellable:
                            self.media_operation_runner.request_operation_cancel(current_job_receipt.media_operation_identifier)
                        return current_job_receipt
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
