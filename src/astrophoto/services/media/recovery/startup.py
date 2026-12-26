"""Reconcile interrupted media operations before accepting new work."""

from __future__ import annotations

from datetime import UTC, datetime

from ....database.repositories.media_operations import get_media_operation, list_recovery_operations, update_media_operation
from ....domain.operations import MediaOperationKind, OperationStatusKind
from ....storage.media import uploads as media_upload_storage
from ...assets.rename import recover_asset_renames
from ..runtime import MediaLibraryService
from .imports import _recover_import_operation
from .management import _recover_management_operation

_MIN_RECOVERY_PAGE_ITEMS = 50


def recover_startup_operations(media_runtime_service: MediaLibraryService) -> None:
    """Recover root-owned file stages and require new authorization for external paths.

    Args:
        media_runtime_service: Runtime whose in-memory plans and durable stages are reconciled.
    """
    current_utc_time = datetime.now(UTC)
    recover_asset_renames(media_runtime_service.database_transaction_manager, media_runtime_service.managed_media_paths)
    media_upload_storage.remove_expired_uploads(
        media_runtime_service.managed_media_paths,
        expiration_cutoff_time=current_utc_time - media_runtime_service.media_runtime_settings.import_preview_lifetime,
    )
    with media_runtime_service._media_state_lock:
        media_runtime_service._import_plans_by_id.clear()
        media_runtime_service._browser_uploads_by_id.clear()
        media_runtime_service._export_targets_by_token.clear()
        media_runtime_service._export_targets_by_operation.clear()
        media_runtime_service._repair_sources_by_operation.clear()
    # Finish discovery in primary-key order before recovery changes operation statuses.
    pending_recovery_operations: list[tuple[int, MediaOperationKind]] = []
    after_operation_id = 0
    recovery_page_limit = max(_MIN_RECOVERY_PAGE_ITEMS, media_runtime_service.media_runtime_settings.max_plan_items)
    while True:
        with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
            recovery_page_entries = list_recovery_operations(
                database_read_session,
                after_operation_id=after_operation_id,
                maximum_item_count=recovery_page_limit,
            )
        pending_recovery_operations.extend(recovery_page_entries)
        if len(recovery_page_entries) < recovery_page_limit:
            break
        after_operation_id = recovery_page_entries[-1][0]
    for media_operation_id, media_operation_kind in pending_recovery_operations:
        try:
            if media_operation_kind in ("delete", "delete_frame", "repair"):
                _recover_management_operation(media_runtime_service, media_operation_id, media_operation_kind)
            elif media_operation_kind == "import":
                _recover_import_operation(media_runtime_service, media_operation_id)
            else:
                stop_interrupted_external_operation(media_runtime_service, media_operation_id, media_operation_kind)
        except Exception as operation_recovery_error:
            stop_conflicting_recovery_operation(media_runtime_service, media_operation_id, type(operation_recovery_error).__name__)


def stop_interrupted_external_operation(
    media_runtime_service: MediaLibraryService, media_operation_id: int, media_operation_kind: MediaOperationKind
) -> None:
    """Require fresh authorization for an interrupted external-source operation.

    Args:
        media_runtime_service: Runtime owning the operation database.
        media_operation_id: Interrupted operation identifier.
        media_operation_kind: Operation kind deciding the reselection reason.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if media_operation_record is None or media_operation_record.media_operation_status not in ("queued", "running"):
            return
        if media_operation_kind == "export":
            interrupted_operation_status: OperationStatusKind = "unconfirmed"
            operation_error_code = "operation_requires_destination_reselection"
            failure_reason_code = "export_destination_reselection_required"
        else:
            interrupted_operation_status = "blocked"
            operation_error_code = "operation_requires_source_reselection"
            failure_reason_code = "external_source_reselection_required"
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {
                "status": interrupted_operation_status,
                "phase": "finished",
                "error": {
                    "code": operation_error_code,
                    "stage": "startup_recovery",
                    "reason_code": failure_reason_code,
                    "request_id": None,
                },
            },
        )


def stop_conflicting_recovery_operation(
    media_runtime_service: MediaLibraryService, media_operation_id: int, failure_reason_code: str
) -> None:
    """Block recovery after a conflict without discarding discovered cleanup.

    Args:
        media_runtime_service: Runtime owning the operation database.
        media_operation_id: Operation whose recovery conflicted.
        failure_reason_code: Failure class recorded for manual reconciliation.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {
                "status": "blocked",
                "phase": "finished",
                "cleanup_pending": True,
                "error": {
                    "code": "operation_recovery_conflict",
                    "stage": "startup_recovery",
                    "reason_code": failure_reason_code,
                    "request_id": None,
                },
            },
        )
