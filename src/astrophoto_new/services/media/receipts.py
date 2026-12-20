"""Receipts for managed media."""

from __future__ import annotations

import base64
import json

from sqlalchemy.orm import Session

from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError
from ...database.models.media_operations import AssetOperation, AssetOperationItem
from ...database.repositories.assets import find_operation, find_operation_by_preview, get_operation, list_operations
from ...domain.operations import MediaOperationKind, OperationCallerScope
from ...schemas.media import (
    AppendReceipt,
    ExportReceipt,
    ImportReceipt,
    ImportUnitResult,
    OperationDetail,
    OperationError,
    OperationListQuery,
    OperationPage,
    OperationSummary,
)
from .operations import _can_retry_import, _import_units, _retryable_units
from .runtime import MediaRuntime


def _retry_state(
    session: Session,
    operation: AssetOperation,
    caller_scope: OperationCallerScope | None,
    groups: dict[int, list[AssetOperationItem]] | None = None,
):
    summary = _summary(operation, caller_scope)
    retryable = []
    if _can_retry_import(operation):
        if operation.caller_scope == caller_scope:
            retryable = _retryable_units(operation, groups if groups is not None else _import_units(session, operation.id))
    return summary.model_dump(mode="python"), retryable


def operation_receipt(
    runtime: MediaRuntime, operation_id: int, *, after: str | None, limit: int, caller_scope: OperationCallerScope
) -> ImportReceipt | AppendReceipt | ExportReceipt | OperationDetail:
    with runtime.database.read() as session:
        operation = get_operation(session, operation_id)
        if operation is None:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if operation.kind == "import":
            return _import_receipt(session, operation, caller_scope, after, limit)
        if operation.kind == "export":
            return _export_receipt(operation, caller_scope)
        return _detail(session, operation, caller_scope)


def import_receipt(
    runtime: MediaRuntime,
    operation_id: int,
    *,
    after: str | None = None,
    limit: int = 50,
    caller_scope: OperationCallerScope = "workbench",
) -> ImportReceipt | AppendReceipt:
    with runtime.database.read() as session:
        operation = get_operation(session, operation_id)
        if operation is None or operation.kind != "import":
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        return _import_receipt(session, operation, caller_scope, after, limit)


def _import_receipt(
    session: Session, operation: AssetOperation, caller_scope: OperationCallerScope, after: str | None, limit: int
) -> ImportReceipt | AppendReceipt:
    if (operation.receipt or {}).get("append"):
        summary, retryable = _retry_state(session, operation, caller_scope)
        result = (operation.receipt or {}).get("append_result") or {}
        if not result:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        return AppendReceipt(
            retryable_units=retryable,
            expected_version=((operation.receipt or {}).get("request_metadata") or {}).get("append_to", {}).get("expected_version"),
            **summary,
            asset_id=int(result["asset_id"]),
            added_count=result.get("added_count"),
            file_count=result.get("file_count"),
            row_version=result.get("row_version"),
        )
    offset = _read_import_cursor(operation.id, after)
    by_unit = _import_units(session, operation.id)
    summary, retryable = _retry_state(session, operation, caller_scope, by_unit)
    retryable_set = set(retryable)
    created: list[ImportUnitResult] = []
    failed: list[ImportUnitResult] = []
    remaining: list[int] = []
    created_count = failed_count = project_skipped_count = 0
    total_units = len(by_unit)
    end = min(offset + limit, total_units)
    for position, unit_index in enumerate(sorted(by_unit)):
        items = by_unit[unit_index]
        on_page = offset <= position < end
        success = next((item for item in items if item.result and item.result.get("asset_id")), None)
        if success is not None:
            created_count += 1
            if (success.result or {}).get("project_skipped"):
                project_skipped_count += 1
            if not on_page:
                continue
            result = success.result or {}
            created.append(
                ImportUnitResult(
                    unit_index=unit_index,
                    asset_id=int(result["asset_id"]),
                    media_type=result.get("media_type"),
                    file_count=result.get("file_count"),
                    row_version=result.get("row_version"),
                    source_index=success.intent.get("source_index") if success.intent else None,
                    code=None,
                    stage=None,
                    reason_code=None,
                    request_id=None,
                    retryable=None,
                )
            )
        elif (failure := next((item for item in items if item.error), None)) is not None:
            failed_count += 1
            if not on_page:
                continue
            error = failure.error or {}
            failed.append(
                ImportUnitResult(
                    unit_index=unit_index,
                    asset_id=None,
                    media_type=None,
                    file_count=None,
                    row_version=None,
                    source_index=failure.intent.get("source_index") if failure.intent else None,
                    code=str(error.get("code", "operation_failed")),
                    stage=str(error.get("stage", failure.stage)),
                    reason_code=str(error.get("reason_code", "operation_failed")),
                    request_id=error.get("request_id"),
                    retryable=unit_index in retryable_set and bool(error.get("retryable", False)),
                )
            )
        elif on_page:
            remaining.append(unit_index)
    return ImportReceipt(
        retryable_units=retryable,
        **summary,
        planned_asset_count=int((operation.receipt or {}).get("planned_asset_count", total_units)),
        project_skipped_count=project_skipped_count,
        created_count=created_count,
        failed_count=failed_count,
        remaining_count=total_units - created_count - failed_count,
        created=created,
        failed=failed,
        remaining=remaining,
        next_cursor=_import_cursor(operation.id, end) if end < total_units else None,
    )


def operation_page(
    runtime: MediaRuntime, query: OperationListQuery, *, caller_scope: OperationCallerScope | None = "workbench"
) -> OperationPage:
    after = _read_operation_cursor(query.after)
    with runtime.database.read() as session:
        result = list_operations(
            session,
            kind=query.kind,
            view=query.view,
            after=after,
            limit=query.limit,
        )
        return OperationPage(
            items=[_summary(row, caller_scope) for row in result.items],
            total=result.total,
            active_count=result.active_count,
            next_cursor=_operation_cursor(result.next_key),
        )


def operation_detail(
    runtime: MediaRuntime, operation_id: int, *, caller_scope: OperationCallerScope | None = "workbench"
) -> OperationDetail:
    with runtime.database.read() as session:
        operation = get_operation(session, operation_id)
        if operation is None:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        return _detail(session, operation, caller_scope)


def lookup_operation(
    runtime: MediaRuntime,
    kind: MediaOperationKind,
    idempotency_key: str,
    *,
    caller_scope: OperationCallerScope,
    original_operation_id: int | None = None,
) -> OperationDetail:
    with runtime.database.read() as session:
        if original_operation_id is None:
            operation = find_operation(session, kind, caller_scope, idempotency_key)
        else:
            operation = get_operation(session, original_operation_id)
            if operation and (
                operation.kind != kind or operation.caller_scope != caller_scope or idempotency_key not in operation.retry_receipts
            ):
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if operation is None:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        return _detail(session, operation, caller_scope)


def lookup_operation_by_preview(
    runtime: MediaRuntime,
    preview_id: str,
    *,
    caller_scope: OperationCallerScope,
) -> OperationDetail:
    with runtime.database.read() as session:
        operation = find_operation_by_preview(session, caller_scope, preview_id)
        if operation is None:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        return _detail(session, operation, caller_scope)


def _detail(session: Session, operation: AssetOperation, caller_scope: OperationCallerScope | None) -> OperationDetail:
    summary, retryable = _retry_state(session, operation, caller_scope)
    return OperationDetail(
        **summary,
        resource_id=operation.target_asset_id,
        retryable_units=retryable,
        result=_public_result(operation),
    )


def export_receipt(runtime: MediaRuntime, operation_id: int, *, caller_scope: OperationCallerScope = "workbench") -> ExportReceipt:
    with runtime.database.read() as session:
        operation = get_operation(session, operation_id)
        if operation is None or operation.kind != "export":
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        return _export_receipt(operation, caller_scope)


def _export_receipt(operation: AssetOperation, caller_scope: OperationCallerScope) -> ExportReceipt:
    receipt = operation.receipt or {}
    return ExportReceipt(
        **_summary(operation, caller_scope).model_dump(mode="python"),
        asset_id=operation.target_asset_id or int(receipt.get("asset_id", 0)),
        file_count=int(receipt.get("file_count", operation.total or 0)),
        copied_count=int(receipt.get("copied_count", operation.processed)),
        verified_bytes=int(receipt.get("verified_bytes", 0)),
        output_name=receipt.get("output_name"),
    )


def _public_result(operation: AssetOperation) -> dict[str, object]:
    return {
        k: v
        for k, v in (operation.receipt or {}).items()
        if k in {"asset_id", "id", "file_id", "deleted", "repaired", "row_version", "cleanup_pending", "released_bytes"}
    }


def _summary(operation: AssetOperation, caller_scope: OperationCallerScope | None) -> OperationSummary:
    error = OperationError(**operation.error) if operation.error else None
    return OperationSummary(
        operation_id=operation.id,
        kind=operation.kind,
        status=operation.status,
        phase=operation.phase,
        processed=operation.processed,
        total=operation.total,
        cancel_requested=operation.cancel_requested,
        can_verify_export=operation.caller_scope == caller_scope and operation.kind == "export" and operation.status == "unconfirmed",
        cancellable=(
            operation.caller_scope == caller_scope
            and operation.status in ("queued", "running")
            and (operation.kind == "import" or (operation.kind == "export" and operation.phase != "verifying"))
        ),
        cleanup_pending=operation.cleanup_pending,
        created_at_utc=operation.created_at_utc,
        updated_at_utc=operation.updated_at_utc,
        error=error,
    )


def _operation_cursor(key: tuple[str, int] | None) -> str | None:
    if key is None:
        return None
    return base64.urlsafe_b64encode(json.dumps(key, separators=(",", ":")).encode("utf-8")).decode("ascii").rstrip("=")


def _import_cursor(operation_id: int, offset: int) -> str:
    payload = json.dumps((operation_id, offset), separators=(",", ":")).encode("ascii")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _read_import_cursor(operation_id: int, cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        actual_id, offset = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if actual_id != operation_id or isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError
        return offset
    except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"fields": {"after": "invalid_cursor"}}) from None


def _read_operation_cursor(cursor: str | None) -> tuple[str, int] | None:
    if cursor is None:
        return None
    try:
        created, operation_id = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if not isinstance(created, str) or not isinstance(operation_id, int) or isinstance(operation_id, bool) or operation_id <= 0:
            raise ValueError
        return created, operation_id
    except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"fields": {"after": "invalid_cursor"}}) from None
