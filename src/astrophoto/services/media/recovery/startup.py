"""Recovery startup for managed media."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from ....database.repositories.media_operations import get_media_operation, list_recovery_operations, update_media_operation
from ....domain.operations import MediaOperationKind, OperationStatusKind
from ....storage.media import uploads as media_upload_storage
from ...assets.rename import recover_asset_renames
from ..recovery.imports import _recover_import_operation
from ..recovery.management import _recover_management_operation
from ..runtime import MediaLibraryService


def recover_startup_operations(media_runtime_service: MediaLibraryService) -> None:
    """Recover root-owned file stages and require new authorization for external paths.

    Args:
        media_runtime_service: Runtime whose in-memory plans and durable stages are reconciled.
    """
    current_utc_time = datetime.now(UTC)
    recover_asset_renames(media_runtime_service.database_transaction_manager, media_runtime_service.managed_media_paths)
    media_upload_storage.remove_expired_uploads(
        media_runtime_service.managed_media_paths,
        expiration_cutoff_time=current_utc_time - timedelta(seconds=media_runtime_service.media_runtime_settings.preview_ttl_seconds),
    )
    with media_runtime_service._media_state_lock:
        media_runtime_service._import_plans_by_id.clear()
        media_runtime_service._browser_uploads_by_id.clear()
        media_runtime_service._export_targets_by_token.clear()
        media_runtime_service._export_targets_by_operation.clear()
        media_runtime_service._repair_sources_by_operation.clear()
    pending_operations_by_id: dict[int, MediaOperationKind] = {}
    after_operation_id = 0
    maximum_item_count = max(50, media_runtime_service.media_runtime_settings.max_plan_items)
    while True:
        with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
            media_operation_records = list_recovery_operations(
                database_access_session,
                after_operation_id=after_operation_id,
                maximum_item_count=maximum_item_count,
            )
        pending_operations_by_id.update(media_operation_records)
        if len(media_operation_records) < maximum_item_count:
            break
        after_operation_id = media_operation_records[-1][0]
    for media_operation_id, media_operation_kind in pending_operations_by_id.items():
        try:
            if media_operation_kind in ("delete", "delete_frame", "repair"):
                _recover_management_operation(media_runtime_service, media_operation_id, media_operation_kind)
            elif media_operation_kind == "import":
                _recover_import_operation(media_runtime_service, media_operation_id)
            else:
                stop_interrupted_external_operation(media_runtime_service, media_operation_id, media_operation_kind)
        except Exception as caught_operation_failure:
            stop_conflicting_recovery_operation(media_runtime_service, media_operation_id, type(caught_operation_failure).__name__)


def stop_interrupted_external_operation(
    media_runtime_service: MediaLibraryService, media_operation_id: int, media_operation_kind: MediaOperationKind
) -> None:
    """Require fresh authorization for an interrupted external-source operation.

    Args:
        media_runtime_service: Runtime owning the operation database.
        media_operation_id: Interrupted operation identifier.
        media_operation_kind: Operation kind deciding the reselection reason.
    """
    failure_reason_code = (
        "export_destination_reselection_required" if media_operation_kind == "export" else "external_source_reselection_required"
    )
    failure_error_code = (
        "operation_requires_destination_reselection" if media_operation_kind == "export" else "operation_requires_source_reselection"
    )
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if media_operation_record is None or media_operation_record.media_operation_status not in ("queued", "running"):
            return
        operation_status_value: OperationStatusKind = "unconfirmed" if media_operation_kind == "export" else "blocked"
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {
                "status": operation_status_value,
                "phase": "finished",
                "error": {"code": failure_error_code, "stage": "startup_recovery", "reason_code": failure_reason_code, "request_id": None},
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
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if media_operation_record is None:
            return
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
