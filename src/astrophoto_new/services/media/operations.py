"""Operations for managed media."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError
from ...database.models.media_operations import AssetOperation, AssetOperationItem
from ...database.repositories.assets import get_operation, list_operation_items, request_cancel, update_operation, update_operation_item
from ...domain.operations import MediaOperationKind, OperationCallerScope, OperationPhase, OperationStatus
from ...schemas.media import CancelReceipt
from ...storage.media import FileIdentity, SourceFingerprint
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
    with runtime.database.write() as tx:
        operation = get_operation(tx.session, operation_id)
        if operation is None or operation.caller_scope != caller_scope or operation.kind not in ("import", "export"):
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if kind is not None and operation.kind != kind:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if operation.kind == "export" and operation.phase == "verifying":
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "operation_not_cancellable"})
        if operation.status not in ("queued", "running"):
            return CancelReceipt(operation_id=operation.id, status=operation.status, cancel_requested=operation.cancel_requested)
        operation = request_cancel(tx.session, operation_id)
        if operation is None:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        status = operation.status
    runtime.runner.request_cancel(operation_id)
    return CancelReceipt(operation_id=operation_id, status=status, cancel_requested=True)


def _update_operation_receipt(runtime: MediaRuntime, operation_id: int, result: dict[str, object], *, processed: int) -> None:
    with runtime.database.write() as tx:
        operation = get_operation(tx.session, operation_id)
        if operation is None:
            return
        update_operation(tx.session, operation_id, {"processed": processed, "receipt": {**(operation.receipt or {}), **result}})


def _all_items(runtime: MediaRuntime, session, operation_id: int):
    cursor = None
    while True:
        page = list_operation_items(session, operation_id, after=cursor, limit=runtime.settings.max_plan_items)
        yield from page.items
        if page.next_key is None:
            break
        cursor = page.next_key


def _finish_management_operation(
    runtime: MediaRuntime,
    operation_id: int,
    *,
    status: OperationStatus,
    result: dict[str, object] | None,
    error: dict[str, object] | None = None,
    cleanup_pending: bool | None = None,
) -> None:
    with runtime.database.write() as tx:
        operation = get_operation(tx.session, operation_id)
        if operation is None:
            return
        receipt = dict(operation.receipt or {})
        if result is not None:
            receipt.update(result)
        update_operation(
            tx.session,
            operation_id,
            {
                "status": status,
                "phase": "finished",
                "receipt": receipt,
                "cleanup_pending": (operation.cleanup_pending and status != "completed") if cleanup_pending is None else cleanup_pending,
                "error": error,
            },
        )


def _mark_cleanup_pending(runtime: MediaRuntime, operation_id: int) -> None:
    with runtime.database.write() as tx:
        operation = get_operation(tx.session, operation_id)
        if operation is not None:
            update_operation(
                tx.session,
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
    with runtime.database.write() as tx:
        update_operation(tx.session, operation_id, {"status": status, "phase": phase})


def _update_item(runtime: MediaRuntime, operation_id: int, item_index: int, *, stage: str, intent=None, result=None) -> None:
    with runtime.database.write() as tx:
        row = tx.session.get(AssetOperationItem, (operation_id, item_index))
        if row is None:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        changes = {"stage": stage}
        if intent is not None:
            changes["intent"] = intent
        if result is not None:
            changes["result"] = {**(row.result or {}), **result}
        update_operation_item(tx.session, operation_id, item_index, changes)


class _OperationCancelled(Exception):
    pass


def _utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _request_digest(values: dict[str, object]) -> str:
    serialized = json.dumps(values, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _fingerprint_json(value: SourceFingerprint | None) -> dict[str, int] | None:
    if value is None:
        return None
    return {"size_bytes": value.size_bytes, "modified_ns": value.modified_ns, "device": value.device, "inode": value.inode}


def _manifest_json(entries: dict[str, FileIdentity]) -> dict[str, dict[str, int | str]]:
    return {name: identity.as_json() for name, identity in sorted(entries.items())}


def _file_identity(value: dict[str, object]) -> FileIdentity:
    return FileIdentity(
        size_bytes=int(value["size_bytes"]),
        sha256=str(value["sha256"]),
        modified_ns=int(value["modified_ns"]),
        device=int(value["device"]),
        inode=int(value["inode"]),
    )


def _queue_blocked(operation: AssetOperation) -> bool:
    error = operation.error or {}
    return operation.status == "blocked" and error.get("reason_code") == "operation_queue_unavailable"


def _retryable_units(session, operation: AssetOperation, limit: int) -> list[int]:
    if operation.kind != "import" or operation.status not in ("failed", "partial", "blocked", "cancelled"):
        return []
    page = list_operation_items(session, operation.id, limit=limit)
    groups: dict[int, list[AssetOperationItem]] = {}
    for item in page.items:
        groups.setdefault(item.unit_index, []).append(item)
    retryable = []
    for unit_index, items in groups.items():
        if any(item.result and item.result.get("asset_id") for item in items):
            continue
        if (
            _queue_blocked(operation)
            or any(item.error and item.error.get("retryable") for item in items)
            or all(not item.result for item in items)
        ):
            retryable.append(unit_index)
    return sorted(retryable)
