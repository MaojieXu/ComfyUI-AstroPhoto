"""Recovery startup for managed media."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from ....database.repositories.media_operations import get_media_operation, list_media_operations, update_media_operation
from ....domain.operations import MediaOperationKind, OperationStatus
from ....storage.media import uploads as media_uploads
from ...assets.rename import recover_asset_renames
from ..recovery.imports import _recover_import_operation
from ..recovery.management import _recover_management_operation
from ..runtime import MediaRuntime


def recover_startup(runtime: MediaRuntime) -> None:
    """Recover root-owned file stages and require new authorization for external paths."""
    now = datetime.now(UTC)
    recover_asset_renames(runtime.database, runtime.files)
    media_uploads.remove_expired_uploads(
        runtime.files, expiration_cutoff_time=now - timedelta(seconds=runtime.settings.preview_ttl_seconds)
    )
    with runtime._plans_lock:
        runtime._plans.clear()
        runtime._uploads.clear()
        runtime._export_targets.clear()
        runtime._export_jobs.clear()
        runtime._repair_sources.clear()
    pending: dict[int, MediaOperationKind] = {}
    for view in ("active", "attention"):
        cursor = None
        while True:
            with runtime.database.open_read_session() as session:
                page = list_media_operations(
                    session,
                    operation_view_kind=view,
                    after_operation_cursor=cursor,
                    maximum_item_count=max(50, runtime.settings.max_plan_items),
                )
                for operation in page.page_item_records:
                    if (
                        operation.media_operation_status in ("queued", "running")
                        or (
                            operation.media_operation_kind in ("import", "delete", "delete_frame", "repair")
                            and operation.media_operation_status == "unconfirmed"
                        )
                        or operation.is_cleanup_pending
                    ):
                        pending[operation.media_operation_id] = operation.media_operation_kind
                cursor = page.next_page_cursor
            if cursor is None:
                break
    for operation_id, kind in pending.items():
        try:
            if kind in ("delete", "delete_frame", "repair"):
                _recover_management_operation(runtime, operation_id, kind)
            elif kind == "import":
                _recover_import_operation(runtime, operation_id)
            else:
                _block_interrupted_external_operation(runtime, operation_id, kind)
        except Exception as exc:
            _block_recovery_conflict(runtime, operation_id, type(exc).__name__)


def _block_interrupted_external_operation(runtime: MediaRuntime, operation_id: int, kind: MediaOperationKind) -> None:
    reason = "export_destination_reselection_required" if kind == "export" else "external_source_reselection_required"
    code = "operation_requires_destination_reselection" if kind == "export" else "operation_requires_source_reselection"
    with runtime.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, operation_id)
        if operation is None or operation.media_operation_status not in ("queued", "running"):
            return
        status: OperationStatus = "unconfirmed" if kind == "export" else "blocked"
        update_media_operation(
            tx.database_write_session,
            operation_id,
            {
                "status": status,
                "phase": "finished",
                "error": {"code": code, "stage": "startup_recovery", "reason_code": reason, "request_id": None},
            },
        )


def _block_recovery_conflict(runtime: MediaRuntime, operation_id: int, reason: str) -> None:
    with runtime.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, operation_id)
        if operation is None:
            return
        update_media_operation(
            tx.database_write_session,
            operation_id,
            {
                "status": "blocked",
                "phase": "finished",
                "cleanup_pending": True,
                "error": {
                    "code": "operation_recovery_conflict",
                    "stage": "startup_recovery",
                    "reason_code": reason,
                    "request_id": None,
                },
            },
        )
