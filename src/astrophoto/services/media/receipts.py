"""Receipts for managed media."""

from __future__ import annotations

import base64
import json

from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models.media_operations import MediaOperationItemRecord, MediaOperationRecord
from ...database.repositories.media_operations import (
    find_media_operation,
    find_media_operation_by_preview,
    get_media_operation,
    list_media_operations,
)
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
    operation: MediaOperationRecord,
    caller_scope: OperationCallerScope | None,
    groups: dict[int, list[MediaOperationItemRecord]] | None = None,
):
    summary = _summary(operation, caller_scope)
    retryable = []
    if _can_retry_import(operation):
        if operation.media_operation_caller_scope == caller_scope:
            retryable = _retryable_units(operation, groups if groups is not None else _import_units(session, operation.media_operation_id))
    return summary.model_dump(mode="python"), retryable


def operation_receipt(
    runtime: MediaRuntime, operation_id: int, *, after: str | None, limit: int, caller_scope: OperationCallerScope
) -> ImportReceipt | AppendReceipt | ExportReceipt | OperationDetail:
    with runtime.database.open_read_session() as session:
        operation = get_media_operation(session, operation_id)
        if operation is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if operation.media_operation_kind == "import":
            return _import_receipt(session, operation, caller_scope, after, limit)
        if operation.media_operation_kind == "export":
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
    with runtime.database.open_read_session() as session:
        operation = get_media_operation(session, operation_id)
        if operation is None or operation.media_operation_kind != "import":
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _import_receipt(session, operation, caller_scope, after, limit)


def _import_receipt(
    session: Session, operation: MediaOperationRecord, caller_scope: OperationCallerScope, after: str | None, limit: int
) -> ImportReceipt | AppendReceipt:
    if (operation.media_operation_receipt or {}).get("append"):
        summary, retryable = _retry_state(session, operation, caller_scope)
        result = (operation.media_operation_receipt or {}).get("append_result") or {}
        if not result:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return AppendReceipt(
            retryable_units=retryable,
            expected_version=((operation.media_operation_receipt or {}).get("request_metadata") or {})
            .get("append_to", {})
            .get("expected_version"),
            **summary,
            asset_id=int(result["asset_id"]),
            added_count=result.get("added_count"),
            file_count=result.get("file_count"),
            row_version=result.get("row_version"),
        )
    offset = _read_import_cursor(operation.media_operation_id, after)
    by_unit = _import_units(session, operation.media_operation_id)
    summary, retryable = _retry_state(session, operation, caller_scope, by_unit)
    retryable_set = set(retryable)
    created: list[ImportUnitResult] = []
    failed: list[ImportUnitResult] = []
    remaining: list[int] = []
    created_count = failed_count = 0
    total_units = len(by_unit)
    end = min(offset + limit, total_units)
    for position, unit_index in enumerate(sorted(by_unit)):
        items = by_unit[unit_index]
        on_page = offset <= position < end
        success = next((item for item in items if item.operation_item_receipt and item.operation_item_receipt.get("asset_id")), None)
        if success is not None:
            created_count += 1
            if not on_page:
                continue
            result = success.operation_item_receipt or {}
            created.append(
                ImportUnitResult(
                    unit_index=unit_index,
                    asset_id=int(result["asset_id"]),
                    media_type=result.get("media_type"),
                    file_count=result.get("file_count"),
                    row_version=result.get("row_version"),
                    source_index=success.media_operation_item_intent.get("source_index") if success.media_operation_item_intent else None,
                    code=None,
                    stage=None,
                    reason_code=None,
                    request_id=None,
                    retryable=None,
                )
            )
        elif (failure := next((item for item in items if item.media_operation_item_error), None)) is not None:
            failed_count += 1
            if not on_page:
                continue
            error = failure.media_operation_item_error or {}
            failed.append(
                ImportUnitResult(
                    unit_index=unit_index,
                    asset_id=None,
                    media_type=None,
                    file_count=None,
                    row_version=None,
                    source_index=failure.media_operation_item_intent.get("source_index") if failure.media_operation_item_intent else None,
                    code=str(error.get("code", "operation_failed")),
                    stage=str(error.get("stage", failure.media_operation_item_stage)),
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
        planned_asset_count=int((operation.media_operation_receipt or {}).get("planned_asset_count", total_units)),
        created_count=created_count,
        failed_count=failed_count,
        remaining_count=total_units - created_count - failed_count,
        created=created,
        failed=failed,
        remaining=remaining,
        next_cursor=_import_cursor(operation.media_operation_id, end) if end < total_units else None,
    )


def operation_page(
    runtime: MediaRuntime, query: OperationListQuery, *, caller_scope: OperationCallerScope | None = "workbench"
) -> OperationPage:
    after = _read_operation_cursor(query.after)
    with runtime.database.open_read_session() as session:
        result = list_media_operations(
            session,
            media_operation_kind=query.kind,
            operation_view_kind=query.view,
            after_operation_cursor=after,
            maximum_item_count=query.limit,
        )
        return OperationPage(
            items=[_summary(row, caller_scope) for row in result.page_item_records],
            total=result.matched_record_count,
            active_count=result.active_operation_count,
            next_cursor=_operation_cursor(result.next_page_cursor),
        )


def operation_detail(
    runtime: MediaRuntime, operation_id: int, *, caller_scope: OperationCallerScope | None = "workbench"
) -> OperationDetail:
    with runtime.database.open_read_session() as session:
        operation = get_media_operation(session, operation_id)
        if operation is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _detail(session, operation, caller_scope)


def lookup_operation(
    runtime: MediaRuntime,
    kind: MediaOperationKind,
    idempotency_key: str,
    *,
    caller_scope: OperationCallerScope,
    original_operation_id: int | None = None,
) -> OperationDetail:
    with runtime.database.open_read_session() as session:
        if original_operation_id is None:
            operation = find_media_operation(session, kind, caller_scope, idempotency_key)
        else:
            operation = get_media_operation(session, original_operation_id)
            if operation and (
                operation.media_operation_kind != kind
                or operation.media_operation_caller_scope != caller_scope
                or idempotency_key not in operation.media_operation_retry_receipts
            ):
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if operation is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _detail(session, operation, caller_scope)


def lookup_operation_by_preview(
    runtime: MediaRuntime,
    preview_id: str,
    *,
    caller_scope: OperationCallerScope,
) -> OperationDetail:
    with runtime.database.open_read_session() as session:
        operation = find_media_operation_by_preview(session, caller_scope, preview_id)
        if operation is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _detail(session, operation, caller_scope)


def _detail(session: Session, operation: MediaOperationRecord, caller_scope: OperationCallerScope | None) -> OperationDetail:
    summary, retryable = _retry_state(session, operation, caller_scope)
    return OperationDetail(
        **summary,
        resource_id=operation.target_asset_id,
        retryable_units=retryable,
        result=_public_result(operation),
    )


def export_receipt(runtime: MediaRuntime, operation_id: int, *, caller_scope: OperationCallerScope = "workbench") -> ExportReceipt:
    with runtime.database.open_read_session() as session:
        operation = get_media_operation(session, operation_id)
        if operation is None or operation.media_operation_kind != "export":
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _export_receipt(operation, caller_scope)


def _export_receipt(operation: MediaOperationRecord, caller_scope: OperationCallerScope) -> ExportReceipt:
    receipt = operation.media_operation_receipt or {}
    return ExportReceipt(
        **_summary(operation, caller_scope).model_dump(mode="python"),
        asset_id=operation.target_asset_id or int(receipt.get("asset_id", 0)),
        file_count=int(receipt.get("file_count", operation.total_item_count or 0)),
        copied_count=int(receipt.get("copied_count", operation.processed_item_count)),
        verified_bytes=int(receipt.get("verified_bytes", 0)),
        output_name=receipt.get("output_name"),
    )


def _public_result(operation: MediaOperationRecord) -> dict[str, object]:
    return {
        k: v
        for k, v in (operation.media_operation_receipt or {}).items()
        if k in {"asset_id", "id", "file_id", "deleted", "repaired", "row_version", "cleanup_pending", "released_bytes"}
    }


def _summary(operation: MediaOperationRecord, caller_scope: OperationCallerScope | None) -> OperationSummary:
    error = OperationError(**operation.media_operation_error) if operation.media_operation_error else None
    return OperationSummary(
        operation_id=operation.media_operation_id,
        kind=operation.media_operation_kind,
        status=operation.media_operation_status,
        phase=operation.media_operation_phase,
        processed=operation.processed_item_count,
        total=operation.total_item_count,
        cancel_requested=operation.is_cancellation_requested,
        can_verify_export=operation.media_operation_caller_scope == caller_scope
        and operation.media_operation_kind == "export"
        and operation.media_operation_status == "unconfirmed",
        cancellable=(
            operation.media_operation_caller_scope == caller_scope
            and operation.media_operation_status in ("queued", "running")
            and (
                operation.media_operation_kind == "import"
                or (operation.media_operation_kind == "export" and operation.media_operation_phase != "verifying")
            )
        ),
        cleanup_pending=operation.is_cleanup_pending,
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
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"fields": {"after": "invalid_cursor"}}) from None


def _read_operation_cursor(cursor: str | None) -> tuple[str, int] | None:
    if cursor is None:
        return None
    try:
        created, operation_id = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if not isinstance(created, str) or not isinstance(operation_id, int) or isinstance(operation_id, bool) or operation_id <= 0:
            raise ValueError
        return created, operation_id
    except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"fields": {"after": "invalid_cursor"}}) from None
