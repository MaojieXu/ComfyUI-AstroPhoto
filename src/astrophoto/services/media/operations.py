"""Operations for managed media."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from ...core.constants import MAX_MEDIA_PLAN_ITEMS
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models.media_operations import MediaOperationItemRecord, MediaOperationRecord
from ...database.repositories.media_operations import (
    get_media_operation,
    list_media_operation_items,
    update_media_operation,
    update_media_operation_item,
)
from ...domain.operations import MediaOperationKind, OperationCallerScope, OperationPhase, OperationStatus
from ...schemas.media import CancelReceipt
from ...storage.media import MediaFileIdentity
from .runtime import MediaRuntime


def _queue_management_blocked(runtime: MediaRuntime, operation_id: int, reason: str) -> None:
    with runtime._plans_lock:
        runtime._export_jobs.pop(operation_id, None)
        runtime._repair_sources.pop(operation_id, None)
    _finish_management_operation(
        runtime,
        operation_id,
        status="blocked",
        result=None,
        error={"code": reason, "stage": "queue", "reason_code": reason, "request_id": None},
    )


def cancel(
    runtime: MediaRuntime, operation_id: int, *, caller_scope: OperationCallerScope, kind: MediaOperationKind | None = None
) -> CancelReceipt:
    with runtime.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, operation_id)
        if (
            operation is None
            or operation.media_operation_caller_scope != caller_scope
            or operation.media_operation_kind not in ("import", "export")
        ):
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if kind is not None and operation.media_operation_kind != kind:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if operation.media_operation_kind == "export" and operation.media_operation_phase == "verifying":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "operation_not_cancellable"})
        if operation.media_operation_status not in ("queued", "running"):
            return CancelReceipt(
                operation_id=operation.media_operation_id,
                status=operation.media_operation_status,
                cancel_requested=operation.is_cancellation_requested,
            )
        operation.is_cancellation_requested = True
        status = operation.media_operation_status
    runtime.runner.request_cancel(operation_id)
    return CancelReceipt(operation_id=operation_id, status=status, cancel_requested=True)


def _all_items(runtime: MediaRuntime, session, operation_id: int):
    cursor = None
    while True:
        page = list_media_operation_items(
            session, operation_id, after_operation_item_index=cursor, maximum_item_count=runtime.settings.max_plan_items
        )
        yield from page.page_item_records
        if page.next_page_cursor is None:
            break
        cursor = page.next_page_cursor


def _finish_management_operation(
    runtime: MediaRuntime,
    operation_id: int,
    *,
    status: OperationStatus,
    result: dict[str, object] | None,
    error: dict[str, object] | None = None,
    cleanup_pending: bool | None = None,
) -> None:
    with runtime.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, operation_id)
        if operation is None:
            return
        receipt = dict(operation.media_operation_receipt or {})
        if result is not None:
            receipt.update(result)
        update_media_operation(
            tx.database_write_session,
            operation_id,
            {
                "status": status,
                "phase": "finished",
                "receipt": receipt,
                "cleanup_pending": (operation.is_cleanup_pending and status != "completed") if cleanup_pending is None else cleanup_pending,
                "error": error,
            },
        )


def _mark_cleanup_pending(runtime: MediaRuntime, operation_id: int) -> None:
    with runtime.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, operation_id)
        if operation is not None:
            update_media_operation(
                tx.database_write_session,
                operation_id,
                {
                    "cleanup_pending": True,
                    "error": {
                        "code": "cleanup_pending",
                        "stage": "cleaning",
                        "reason_code": "asset_directory_cleanup_failed",
                        "request_id": None,
                    },
                },
            )


def _update_state(runtime: MediaRuntime, operation_id: int, *, status: OperationStatus, phase: OperationPhase) -> None:
    with runtime.database.open_write_transaction() as tx:
        update_media_operation(tx.database_write_session, operation_id, {"status": status, "phase": phase})


def _update_item(runtime: MediaRuntime, operation_id: int, item_index: int, *, stage: str, intent=None, result=None) -> None:
    with runtime.database.open_write_transaction() as tx:
        _set_item(tx.database_write_session, operation_id, item_index, stage=stage, intent=intent, result=result)


def _set_item(session, operation_id: int, item_index: int, *, stage: str, intent=None, result=None) -> None:
    row = session.get(MediaOperationItemRecord, (operation_id, item_index))
    if row is None:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    changes = {"stage": stage}
    if intent is not None:
        changes["intent"] = intent
    if result is not None:
        changes["result"] = {**(row.operation_item_receipt or {}), **result}
    update_media_operation_item(session, operation_id, item_index, changes)


class _OperationCancelled(Exception):
    pass


def _utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _request_digest(values: dict[str, object]) -> str:
    serialized = json.dumps(values, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _fingerprint_json(value: MediaFileIdentity | None) -> dict[str, int] | None:
    return value.encode_file_identity() if value is not None else None


def _file_identity(value: dict[str, int]) -> MediaFileIdentity:
    return MediaFileIdentity.decode_file_identity(value)


def _queue_blocked(operation: MediaOperationRecord) -> bool:
    error = operation.media_operation_error or {}
    return operation.media_operation_status == "blocked" and error.get("reason_code") == "operation_queue_unavailable"


def _can_retry_import(operation: MediaOperationRecord) -> bool:
    return operation.media_operation_kind == "import" and operation.media_operation_status in ("failed", "partial", "blocked", "cancelled")


def _import_units(session, operation_id: int, unit_indices: list[int] | None = None) -> dict[int, list[MediaOperationItemRecord]]:
    # A persisted plan may predate a reduction of the runtime admission limit.
    page = list_media_operation_items(session, operation_id, selected_unit_indices=unit_indices, maximum_item_count=MAX_MEDIA_PLAN_ITEMS)
    groups: dict[int, list[MediaOperationItemRecord]] = {}
    for item in page.page_item_records:
        groups.setdefault(item.operation_unit_index, []).append(item)
    return groups


def _retryable_units(operation: MediaOperationRecord, groups: dict[int, list[MediaOperationItemRecord]]) -> list[int]:
    blocked = _queue_blocked(operation)
    retryable = []
    for unit_index, items in groups.items():
        if any(item.operation_item_receipt and item.operation_item_receipt.get("asset_id") for item in items):
            continue
        if (
            blocked
            or any(item.media_operation_item_error and item.media_operation_item_error.get("retryable") for item in items)
            or all(not item.operation_item_receipt for item in items)
        ):
            retryable.append(unit_index)
    return sorted(retryable)
