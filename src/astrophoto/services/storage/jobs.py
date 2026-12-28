"""Admit workbench-only storage jobs using the existing durable task queue."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from ...core.logging import write_fallback_message
from ...database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    add_operation_items,
    create_media_operation,
    get_media_operation,
    update_media_operation,
)
from ...domain.operations import STORAGE_OPERATION_KINDS, OperationPhaseKind, StorageOperationKind
from ...schemas.media import AcceptedMediaOperation, MediaOperationDetailRecord, OperationCancellationReceipt
from ..media.operations import (
    _compute_request_digest,
    _find_matching_operation,
    _finish_management_operation,
    _mark_commit_unconfirmed,
    _mark_management_queue_rejection,
    _OperationCancelledError,
)
from ..media.runner import MediaOperationControlState, MediaQueueFullError, MediaRunnerStoppedError
from ..media.runtime import MediaLibraryService
from .capacity import is_volume_full


@dataclass(frozen=True, slots=True)
class StorageJobResult:
    """Carry only user-visible progress and the verified completion state."""

    storage_result_fields: dict
    storage_result_status: Literal["completed", "partial", "failed", "cancelled", "blocked"] = "completed"
    is_cleanup_pending: bool | None = None
    failure_reason_code: str | None = None


@dataclass(frozen=True, slots=True)
class StorageJobContext:
    """Coordinate one confirmed storage request under a library lease."""

    media_runtime_service: MediaLibraryService
    media_operation_id: int
    operation_control_state: MediaOperationControlState

    def check_storage_cancellation(self) -> None:
        """Stop at the next safe file boundary."""
        if self.operation_control_state.is_stop_requested:
            raise _OperationCancelledError

    def set_operation_progress(self, operation_phase_kind: OperationPhaseKind, completed_item_count: int | None = None) -> None:
        """Persist only acknowledged work and stop if a prior request cancelled this job.

        Args:
            operation_phase_kind: User-visible phase of the current job.
            completed_item_count: Count of fully processed units.
        """
        self.check_storage_cancellation()
        with self.media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            storage_write_session = database_write_transaction.database_write_session
            storage_operation_record = get_media_operation(storage_write_session, self.media_operation_id)
            if storage_operation_record.is_cancellation_requested:
                raise _OperationCancelledError
            storage_operation_record.media_operation_status = "running"
            storage_operation_record.media_operation_phase = operation_phase_kind
            if completed_item_count is not None:
                storage_operation_record.processed_item_count = completed_item_count

    def record_restore_checkpoint(self, restore_checkpoint_fields: dict[str, object]) -> None:
        """Record a verified target before releasing its recovery marker.

        Args:
            restore_checkpoint_fields: Original target identity and verified catalog facts.
        """
        with self.media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            storage_operation_record = get_media_operation(database_write_transaction.database_write_session, self.media_operation_id)
            if storage_operation_record.is_cancellation_requested:
                raise _OperationCancelledError
            storage_operation_record.media_operation_receipt = {
                **(storage_operation_record.media_operation_receipt or {}),
                "restore_checkpoint": restore_checkpoint_fields,
                "restored_path": restore_checkpoint_fields["path"],
                "verified": False,
            }
            storage_operation_record.media_operation_phase = "committed"
            storage_operation_record.is_cleanup_pending = True
            database_write_transaction.write_receipt_reference = {"operation_id": self.media_operation_id}


def classify_storage_failure(storage_job_error: BaseException) -> str:
    """Return a display-safe reason without local paths or database diagnostics.

    Args:
        storage_job_error: Failure raised by the approved operation.
    """
    if is_volume_full(storage_job_error):
        return "insufficient_space"
    if isinstance(storage_job_error, AstroPhotoError):
        return storage_job_error.application_error_code.value
    if isinstance(storage_job_error, FileExistsError):
        return "destination_exists"
    if isinstance(storage_job_error, FileNotFoundError):
        return "missing"
    return "storage_failed"


def _run_storage_job(storage_job_context: StorageJobContext, storage_job_callback: Callable[[StorageJobContext], StorageJobResult]) -> None:
    """Retain the library until the last task receipt is committed.

    Args:
        storage_job_context: Admitted id, service and control state.
        storage_job_callback: Fixed operation implementation selected by the route.
    """
    media_runtime_service = storage_job_context.media_runtime_service
    media_operation_id = storage_job_context.media_operation_id
    with media_runtime_service.media_operation_runner.acquire_library_binding() as current_library_binding:
        if current_library_binding.library_instance_identifier != media_runtime_service.database_transaction_manager.library_instance_id:
            return
        try:
            storage_job_context.set_operation_progress("preparing")
            storage_job_result = storage_job_callback(storage_job_context)
        except WriteUnconfirmedError:
            _mark_commit_unconfirmed(media_runtime_service, media_operation_id)
            return
        except _OperationCancelledError:
            storage_job_result = StorageJobResult({}, "cancelled")
        except Exception as storage_job_error:
            write_fallback_message(f"stage=storage_job operation={media_operation_id} exception={type(storage_job_error).__name__}")
            with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
                current_operation_record = get_media_operation(storage_read_session, media_operation_id)
                has_restore_checkpoint = (
                    current_operation_record.media_operation_kind == "restore"
                    and bool((current_operation_record.media_operation_receipt or {}).get("restore_checkpoint"))
                )
            if has_restore_checkpoint:
                _mark_commit_unconfirmed(media_runtime_service, media_operation_id)
                return
            storage_job_result = StorageJobResult({}, "failed", failure_reason_code=classify_storage_failure(storage_job_error))
        failure_reason_code = storage_job_result.failure_reason_code
        _finish_management_operation(
            media_runtime_service,
            media_operation_id,
            media_operation_status=storage_job_result.storage_result_status,
            operation_result_payload=storage_job_result.storage_result_fields,
            operation_error_payload={
                "code": failure_reason_code,
                "stage": "finished",
                "reason_code": failure_reason_code,
                "request_id": None,
            }
            if failure_reason_code
            else None,
            is_cleanup_pending=storage_job_result.is_cleanup_pending,
        )


def reconcile_storage_operation(media_runtime_service: MediaLibraryService, media_operation_id: int) -> MediaOperationDetailRecord:
    """Recover an unresolved storage operation and finish pending cleanup before reading its receipt.

    Args:
        media_runtime_service: Current library owning the operation and staged files.
        media_operation_id: Original workbench operation to reconcile.

    Returns:
        The recorded operation detail after reconciliation.
    """
    from ..media.receipts import read_operation_detail
    from .archive import recover_archive_operation
    from .backup import recover_backup_operation
    from .migration import recover_storage_migration

    with media_runtime_service.storage_management_service.storage_reconciliation_lock:
        with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
            storage_operation_record = get_media_operation(storage_read_session, media_operation_id)
            if not storage_operation_record or storage_operation_record.media_operation_caller_scope != "workbench":
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            storage_operation_kind = storage_operation_record.media_operation_kind
            storage_operation_status = storage_operation_record.media_operation_status
            if storage_operation_kind == "restore":
                if storage_operation_status != "unconfirmed" or not (storage_operation_record.media_operation_receipt or {}).get("restore_checkpoint"):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            elif storage_operation_kind not in ("migration", "archive") or storage_operation_status in ("queued", "running") or (
                storage_operation_status != "unconfirmed" and not storage_operation_record.is_cleanup_pending
            ):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        if storage_operation_kind == "migration":
            recover_storage_migration(media_runtime_service, media_operation_id)
        elif storage_operation_kind == "archive":
            recover_archive_operation(media_runtime_service, media_operation_id)
        else:
            recover_backup_operation(media_runtime_service, media_operation_id)
        return read_operation_detail(media_runtime_service, media_operation_id)


def lookup_storage_job(
    media_runtime_service: MediaLibraryService,
    storage_operation_kind: StorageOperationKind,
    operation_idempotency_key: str,
    submitted_request_fields: dict,
) -> AcceptedMediaOperation | None:
    """Recover an exact replay before requiring a still-live folder or confirmation.

    Args:
        media_runtime_service: Current verified library.
        storage_operation_kind: Operation namespace.
        operation_idempotency_key: Workbench idempotency key.
        submitted_request_fields: Complete reviewed intent.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
        existing_operation_record = _find_matching_operation(
            storage_read_session,
            storage_operation_kind,
            "workbench",
            operation_idempotency_key,
            _compute_request_digest(submitted_request_fields),
        )
        if existing_operation_record:
            return AcceptedMediaOperation(
                operation_id=existing_operation_record.media_operation_id,
                kind=storage_operation_kind,
                status=existing_operation_record.media_operation_status,
            )
    return None


def submit_storage_job(
    media_runtime_service: MediaLibraryService,
    storage_operation_kind: StorageOperationKind,
    operation_idempotency_key: str,
    submitted_request_fields: dict,
    operation_receipt_fields: dict,
    storage_item_inputs: list[MediaOperationItemInput],
    total_item_count: int | None,
    storage_job_callback: Callable[[StorageJobContext], StorageJobResult],
    admission_check_callback: Callable[[Session], None],
) -> AcceptedMediaOperation:
    """Persist the checked scope before dispatching heavy work to the shared runner.

    Args:
        media_runtime_service: Bound task queue and transactions.
        storage_operation_kind: Management operation type.
        operation_idempotency_key: Original workbench request identifier.
        submitted_request_fields: Submitted values used for replay protection.
        operation_receipt_fields: Durable intent and recovery fields.
        storage_item_inputs: Individual asset or frame ownership.
        total_item_count: Known total or absent for indeterminate jobs.
        storage_job_callback: Handler closing over verified paths, never ORM instances.
        admission_check_callback: Revalidate mutable catalog facts with the writer lock held.
    """
    submitted_request_digest = _compute_request_digest(submitted_request_fields)
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        storage_write_session = database_write_transaction.database_write_session
        existing_operation_record = _find_matching_operation(
            storage_write_session, storage_operation_kind, "workbench", operation_idempotency_key, submitted_request_digest
        )
        if existing_operation_record:
            return AcceptedMediaOperation(
                operation_id=existing_operation_record.media_operation_id,
                kind=storage_operation_kind,
                status=existing_operation_record.media_operation_status,
            )
        admission_check_callback(storage_write_session)
        storage_operation_record = create_media_operation(
            storage_write_session,
            MediaOperationInput(
                storage_operation_kind,
                "workbench",
                operation_idempotency_key,
                submitted_request_digest,
                media_operation_receipt=operation_receipt_fields,
                total_item_count=total_item_count,
            ),
        )
        media_operation_id = storage_operation_record.media_operation_id
        add_operation_items(storage_write_session, media_operation_id, storage_item_inputs)
        database_write_transaction.write_receipt_reference = {"operation_id": media_operation_id}
    try:
        media_runtime_service.media_operation_runner.submit_media_operation(
            media_operation_id,
            lambda operation_control_state: _run_storage_job(
                StorageJobContext(media_runtime_service, media_operation_id, operation_control_state), storage_job_callback
            ),
            is_archive_job=storage_operation_kind == "archive",
        )
    except (MediaQueueFullError, MediaRunnerStoppedError):
        _mark_management_queue_rejection(media_runtime_service, media_operation_id)
        return AcceptedMediaOperation(operation_id=media_operation_id, kind=storage_operation_kind, status="blocked")
    return AcceptedMediaOperation(operation_id=media_operation_id, kind=storage_operation_kind, status="queued")


def cancel_storage_operation(media_runtime_service: MediaLibraryService, media_operation_id: int) -> OperationCancellationReceipt:
    """Reject arbitrary operation IDs and cancel only admitted storage actions.

    Args:
        media_runtime_service: Workbench task queue.
        media_operation_id: Exact task whose stop control was selected.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        storage_write_session = database_write_transaction.database_write_session
        storage_operation_record = get_media_operation(storage_write_session, media_operation_id)
        if not storage_operation_record or storage_operation_record.media_operation_kind not in STORAGE_OPERATION_KINDS:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if storage_operation_record.media_operation_status not in (
            "queued",
            "running",
        ) or storage_operation_record.media_operation_phase in ("cleaning", "committed"):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        update_media_operation(storage_write_session, media_operation_id, {"cancel_requested": True})
        current_operation_status = storage_operation_record.media_operation_status
    media_runtime_service.media_operation_runner.request_operation_cancel(media_operation_id)
    return OperationCancellationReceipt(operation_id=media_operation_id, status=current_operation_status, cancel_requested=True)
