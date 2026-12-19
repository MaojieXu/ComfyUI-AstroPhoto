"""Receipts for managed media."""

from __future__ import annotations

import base64
import json

from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError
from ...database.models.media_operations import AssetOperation, AssetOperationItem
from ...database.repositories.assets import find_operation, find_operation_by_preview, get_operation, list_operation_items, list_operations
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
from .operations import _retryable_units
from .runtime import MediaRuntime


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
        retryable = _retryable_units(session, operation, runtime.settings.max_plan_items) if operation.caller_scope == caller_scope else []
        if (operation.receipt or {}).get("append"):
            result = (operation.receipt or {}).get("append_result") or {}
            if not result:
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
            return AppendReceipt(
                retryable_units=retryable,
                expected_version=((operation.receipt or {}).get("request_metadata") or {}).get("append_to", {}).get("expected_version"),
                **_summary(operation, caller_scope).model_dump(mode="python"),
                asset_id=int(result["asset_id"]),
                added_count=result.get("added_count"),
                file_count=result.get("file_count"),
                row_version=result.get("row_version"),
            )
        page = list_operation_items(session, operation_id, limit=runtime.settings.max_plan_items)
        by_unit: dict[int, list[AssetOperationItem]] = {}
        for item in page.items:
            by_unit.setdefault(item.unit_index, []).append(item)
        created_all: list[ImportUnitResult] = []
        failed_all: list[ImportUnitResult] = []
        remaining_all: list[int] = []
        for unit_index, items in sorted(by_unit.items()):
            success = next((item for item in items if item.result and item.result.get("asset_id")), None)
            failure = next((item for item in items if item.error), None)
            if success is not None:
                result = success.result or {}
                created_all.append(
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
            elif failure is not None:
                error = failure.error or {}
                failed_all.append(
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
                        retryable=bool(error.get("retryable", False)),
                    )
                )
            else:
                remaining_all.append(unit_index)
        offset = _read_import_cursor(operation_id, after)
        total_units = len(by_unit)
        end = min(offset + limit, total_units)
        unit_page = set(sorted(by_unit)[offset:end])
        created = [item for item in created_all if item.unit_index in unit_page]
        failed = [item for item in failed_all if item.unit_index in unit_page]
        remaining = [item for item in remaining_all if item in unit_page]
        return ImportReceipt(
            retryable_units=retryable,
            **_summary(operation, caller_scope).model_dump(mode="python"),
            planned_asset_count=int((operation.receipt or {}).get("planned_asset_count", len({item.unit_index for item in page.items}))),
            created_count=len(created_all),
            failed_count=len(failed_all),
            remaining_count=len(remaining_all),
            created=created,
            failed=failed,
            remaining=remaining,
            next_cursor=_import_cursor(operation_id, end) if end < total_units else None,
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
        retryable = _retryable_units(session, operation, runtime.settings.max_plan_items) if operation.caller_scope == caller_scope else []
        return OperationDetail(
            **_summary(operation, caller_scope).model_dump(mode="python"),
            resource_id=operation.target_asset_id,
            retryable_units=retryable,
            result=_public_result(operation),
        )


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
        retryable = _retryable_units(session, operation, runtime.settings.max_plan_items) if operation.caller_scope == caller_scope else []
        return OperationDetail(
            **_summary(operation, caller_scope).model_dump(mode="python"),
            resource_id=operation.target_asset_id,
            retryable_units=retryable,
            result=_public_result(operation),
        )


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
        return OperationDetail(
            **_summary(operation, caller_scope).model_dump(mode="python"),
            resource_id=operation.target_asset_id,
            retryable_units=_retryable_units(session, operation, runtime.settings.max_plan_items),
            result=_public_result(operation),
        )


def export_receipt(runtime: MediaRuntime, operation_id: int, *, caller_scope: OperationCallerScope = "workbench") -> ExportReceipt:
    with runtime.database.read() as session:
        operation = get_operation(session, operation_id)
        if operation is None or operation.kind != "export":
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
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
