"""Reconcile interrupted media operations before accepting new work."""

from __future__ import annotations

from datetime import UTC, datetime

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....core.logging import write_fallback_message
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
        media_runtime_service: Fresh service bound to the reopened library.
    """
    recover_asset_renames(media_runtime_service.database_transaction_manager, media_runtime_service.managed_media_paths)
    try:
        media_upload_storage.remove_expired_uploads(
            media_runtime_service.managed_media_paths,
            expiration_cutoff_time=datetime.now(UTC) - media_runtime_service.media_runtime_settings.import_preview_lifetime,
        )
    except (OSError, ValueError) as upload_cleanup_error:
        write_fallback_message(f"stage=expire_uploads exception={type(upload_cleanup_error).__name__}")

    after_operation_id = 0
    recovery_page_limit = max(_MIN_RECOVERY_PAGE_ITEMS, media_runtime_service.media_runtime_settings.max_plan_items)
    while True:
        with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
            recovery_page_entries = list_recovery_operations(
                database_read_session,
                after_operation_id=after_operation_id,
                maximum_item_count=recovery_page_limit,
            )
        for media_operation_id, media_operation_kind in recovery_page_entries:
            try:
                if media_operation_kind in ("delete", "delete_frame", "repair"):
                    _recover_management_operation(media_runtime_service, media_operation_id, media_operation_kind)
                elif media_operation_kind=="archive":
                    from ...storage.archive import recover_archive_operation
                    recover_archive_operation(media_runtime_service,media_operation_id)
                elif media_operation_kind in ("backup","restore"):
                    from ...storage.backup import recover_backup_operation
                    recover_backup_operation(media_runtime_service,media_operation_id)
                elif media_operation_kind == "migration":
                    from ...storage.migration import recover_storage_migration

                    recover_storage_migration(media_runtime_service,media_operation_id)
                elif media_operation_kind == "import":
                    _recover_import_operation(media_runtime_service, media_operation_id)
                else:
                    stop_interrupted_external_operation(media_runtime_service, media_operation_id, media_operation_kind)
            except (OSError, ValueError, TypeError, AstroPhotoError) as media_recovery_error:
                if isinstance(media_recovery_error, AstroPhotoError) and media_recovery_error.application_error_code not in (
                    ApplicationErrorCode.REVISION_CONFLICT,
                    ApplicationErrorCode.RESOURCE_NOT_FOUND,
                    ApplicationErrorCode.ASSET_FILE_UNAVAILABLE,
                    ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE,
                ):
                    # Preserve uncertain commits and database faults for reconciliation on a verified reopen.
                    raise
                stop_conflicting_recovery_operation(media_runtime_service, media_operation_id, type(media_recovery_error).__name__)
        if len(recovery_page_entries) < recovery_page_limit:
            break
        after_operation_id = recovery_page_entries[-1][0]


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
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if media_operation_record is None:
            return
        saved_operation_receipt = media_operation_record.media_operation_receipt or {}
        if media_operation_record.media_operation_kind in ("delete", "delete_frame") and saved_operation_receipt.get("deleted") is True:
            update_media_operation(
                database_write_transaction.database_write_session,
                media_operation_id,
                {
                    "status": "completed",
                    "phase": "finished",
                    "cleanup_pending": True,
                    "receipt": {**saved_operation_receipt, "cleanup_pending": True},
                    "error": None,
                },
            )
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
