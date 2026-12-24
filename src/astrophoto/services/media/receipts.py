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
from .operations import _check_import_retry_units, _group_import_units
from .runtime import MediaLibraryService


def _build_retry_summary(
    database_read_session: Session,
    media_operation_record: MediaOperationRecord,
    operation_caller_scope: OperationCallerScope | None,
    import_items_by_unit: dict[int, list[MediaOperationItemRecord]] | None = None,
):
    """Project retry eligibility from the same snapshot as the operation summary.

    Args:
        database_read_session: Current receipt snapshot.
        media_operation_record: Operation being inspected.
        operation_caller_scope: Scope allowed to retry the operation.
        import_items_by_unit: Already loaded units when rendering a paged receipt.
    """
    operation_summary_fields = _build_operation_summary(media_operation_record, operation_caller_scope)
    retryable_unit_indices = []
    if media_operation_record.media_operation_caller_scope == operation_caller_scope:
        import_retry_decision = _check_import_retry_units(
            media_operation_record, database_read_session=database_read_session, import_unit_groups_by_index=import_items_by_unit
        )
        retryable_unit_indices = list(import_retry_decision.retryable_unit_indices)
    return operation_summary_fields.model_dump(mode="python"), retryable_unit_indices


def read_operation_receipt(
    library_media_runtime: MediaLibraryService,
    media_operation_id: int,
    *,
    after_page_cursor: str | None,
    maximum_item_count: int,
    operation_caller_scope: OperationCallerScope,
) -> ImportReceipt | AppendReceipt | ExportReceipt | OperationDetail:
    """Select the public receipt shape for one committed operation.

    Args:
        library_media_runtime: Library owning the operation.
        media_operation_id: Operation to inspect.
        after_page_cursor: Optional cursor for import units.
        maximum_item_count: Maximum units in the response.
        operation_caller_scope: Scope used for actions on the receipt.
    """
    with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
        media_operation_record = get_media_operation(database_read_session, media_operation_id)
        if media_operation_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if media_operation_record.media_operation_kind == "import":
            return _build_import_receipt(
                database_read_session, media_operation_record, operation_caller_scope, after_page_cursor, maximum_item_count
            )
        if media_operation_record.media_operation_kind == "export":
            return _build_export_receipt(media_operation_record, operation_caller_scope)
        return _build_operation_detail(database_read_session, media_operation_record, operation_caller_scope)


def read_import_receipt(
    library_media_runtime: MediaLibraryService,
    media_operation_id: int,
    *,
    after_page_cursor: str | None = None,
    maximum_item_count: int = 50,
    operation_caller_scope: OperationCallerScope = "workbench",
) -> ImportReceipt | AppendReceipt:
    """Read an import or append receipt by operation identifier.

    Args:
        library_media_runtime: Library owning the import.
        media_operation_id: Import operation to inspect.
        after_page_cursor: Cursor returned by the previous page.
        maximum_item_count: Maximum import units to display.
        operation_caller_scope: Scope used for retry eligibility.
    """
    with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
        media_operation_record = get_media_operation(database_read_session, media_operation_id)
        if media_operation_record is None or media_operation_record.media_operation_kind != "import":
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _build_import_receipt(
            database_read_session, media_operation_record, operation_caller_scope, after_page_cursor, maximum_item_count
        )


def _build_import_receipt(
    database_read_session: Session,
    media_operation_record: MediaOperationRecord,
    operation_caller_scope: OperationCallerScope,
    after_page_cursor: str | None,
    maximum_item_count: int,
) -> ImportReceipt | AppendReceipt:
    """Report whole-operation totals and one page of unit results.

    Args:
        database_read_session: Snapshot containing the operation and all units.
        media_operation_record: Import or append record.
        operation_caller_scope: Scope used for retry eligibility.
        after_page_cursor: Optional cursor bound to this import.
        maximum_item_count: Maximum units included on this page.
    """
    if (media_operation_record.media_operation_receipt or {}).get("append"):
        operation_summary_fields, retryable_unit_indices = _build_retry_summary(
            database_read_session, media_operation_record, operation_caller_scope
        )
        unit_result_fields = (media_operation_record.media_operation_receipt or {}).get("append_result") or {}
        if not unit_result_fields:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return AppendReceipt(
            retryable_units=retryable_unit_indices,
            expected_version=((media_operation_record.media_operation_receipt or {}).get("request_metadata") or {})
            .get("append_to", {})
            .get("expected_version"),
            **operation_summary_fields,
            asset_id=int(unit_result_fields["asset_id"]),
            added_count=unit_result_fields.get("added_count"),
            file_count=unit_result_fields.get("file_count"),
            row_version=unit_result_fields.get("row_version"),
        )
    receipt_page_offset = _read_import_cursor(media_operation_record.media_operation_id, after_page_cursor)
    grouped_items_by_unit = _group_import_units(database_read_session, media_operation_record.media_operation_id)
    operation_summary_fields, retryable_unit_indices = _build_retry_summary(
        database_read_session, media_operation_record, operation_caller_scope, grouped_items_by_unit
    )
    retryable_unit_set = set(retryable_unit_indices)
    created_import_units: list[ImportUnitResult] = []
    failed_import_units: list[ImportUnitResult] = []
    remaining_unit_indices: list[int] = []
    created_asset_count = failed_unit_count = 0
    total_unit_count = len(grouped_items_by_unit)
    receipt_end_index = min(receipt_page_offset + maximum_item_count, total_unit_count)
    for receipt_unit_position, import_unit_index in enumerate(sorted(grouped_items_by_unit)):
        import_unit_records = grouped_items_by_unit[import_unit_index]
        is_on_page = receipt_page_offset <= receipt_unit_position < receipt_end_index
        created_unit_record = next(
            (
                operation_item_record
                for operation_item_record in import_unit_records
                if operation_item_record.operation_item_receipt and operation_item_record.operation_item_receipt.get("asset_id")
            ),
            None,
        )
        if created_unit_record is not None:
            created_asset_count += 1
            if not is_on_page:
                continue
            unit_result_fields = created_unit_record.operation_item_receipt or {}
            created_import_units.append(
                ImportUnitResult(
                    unit_index=import_unit_index,
                    asset_id=int(unit_result_fields["asset_id"]),
                    media_type=unit_result_fields.get("media_type"),
                    file_count=unit_result_fields.get("file_count"),
                    row_version=unit_result_fields.get("row_version"),
                    source_index=created_unit_record.media_operation_item_intent.get("source_index")
                    if created_unit_record.media_operation_item_intent
                    else None,
                    code=None,
                    stage=None,
                    reason_code=None,
                    request_id=None,
                    retryable=None,
                )
            )
        elif (
            failed_unit_record := next(
                (
                    operation_item_record
                    for operation_item_record in import_unit_records
                    if operation_item_record.media_operation_item_error
                ),
                None,
            )
        ) is not None:
            failed_unit_count += 1
            if not is_on_page:
                continue
            operation_error_fields = failed_unit_record.media_operation_item_error or {}
            failed_import_units.append(
                ImportUnitResult(
                    unit_index=import_unit_index,
                    asset_id=None,
                    media_type=None,
                    file_count=None,
                    row_version=None,
                    source_index=failed_unit_record.media_operation_item_intent.get("source_index")
                    if failed_unit_record.media_operation_item_intent
                    else None,
                    code=str(operation_error_fields.get("code", "operation_failed")),
                    stage=str(operation_error_fields.get("stage", failed_unit_record.media_operation_item_stage)),
                    reason_code=str(operation_error_fields.get("reason_code", "operation_failed")),
                    request_id=operation_error_fields.get("request_id"),
                    retryable=import_unit_index in retryable_unit_set and bool(operation_error_fields.get("retryable", False)),
                )
            )
        elif is_on_page:
            remaining_unit_indices.append(import_unit_index)
    return ImportReceipt(
        retryable_units=retryable_unit_indices,
        **operation_summary_fields,
        planned_asset_count=int((media_operation_record.media_operation_receipt or {}).get("planned_asset_count", total_unit_count)),
        created_count=created_asset_count,
        failed_count=failed_unit_count,
        remaining_count=total_unit_count - created_asset_count - failed_unit_count,
        created=created_import_units,
        failed=failed_import_units,
        remaining=remaining_unit_indices,
        next_cursor=_encode_import_cursor(media_operation_record.media_operation_id, receipt_end_index)
        if receipt_end_index < total_unit_count
        else None,
    )


def list_operation_receipts(
    library_media_runtime: MediaLibraryService,
    operation_list_query: OperationListQuery,
    *,
    operation_caller_scope: OperationCallerScope | None = "workbench",
) -> OperationPage:
    """List operation summaries and counts in one read snapshot.

    Args:
        library_media_runtime: Library owning the operations.
        operation_list_query: Filters and pagination controls.
        operation_caller_scope: Scope allowed to act on the results.
    """
    after_page_cursor = _read_operation_cursor(operation_list_query.after)
    with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
        operation_result_page = list_media_operations(
            database_read_session,
            media_operation_kind=operation_list_query.kind,
            operation_view_kind=operation_list_query.view,
            after_operation_cursor=after_page_cursor,
            maximum_item_count=operation_list_query.limit,
        )
        return OperationPage(
            items=[
                _build_operation_summary(listed_operation_record, operation_caller_scope)
                for listed_operation_record in operation_result_page.page_item_records
            ],
            total=operation_result_page.matched_record_count,
            active_count=operation_result_page.active_operation_count,
            next_cursor=_encode_operation_cursor(operation_result_page.next_page_cursor),
        )


def read_operation_detail(
    library_media_runtime: MediaLibraryService,
    media_operation_id: int,
    *,
    operation_caller_scope: OperationCallerScope | None = "workbench",
) -> OperationDetail:
    """Return a public summary and the units eligible for retry.

    Args:
        library_media_runtime: Library owning the operation.
        media_operation_id: Operation to inspect.
        operation_caller_scope: Scope used for available actions.
    """
    with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
        media_operation_record = get_media_operation(database_read_session, media_operation_id)
        if media_operation_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _build_operation_detail(database_read_session, media_operation_record, operation_caller_scope)


def lookup_operation_receipt(
    library_media_runtime: MediaLibraryService,
    media_operation_kind: MediaOperationKind,
    operation_idempotency_key: str,
    *,
    operation_caller_scope: OperationCallerScope,
    original_operation_id: int | None = None,
) -> OperationDetail:
    """Resolve the original or retried request without replaying the write.

    Args:
        library_media_runtime: Library owning the operation.
        media_operation_kind: Expected operation category.
        operation_idempotency_key: Client key for this submission.
        operation_caller_scope: Owner of the request.
        original_operation_id: Original operation for a retry key.
    """
    with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
        if original_operation_id is None:
            media_operation_record = find_media_operation(
                database_read_session, media_operation_kind, operation_caller_scope, operation_idempotency_key
            )
        else:
            media_operation_record = get_media_operation(database_read_session, original_operation_id)
            if media_operation_record and (
                media_operation_record.media_operation_kind != media_operation_kind
                or media_operation_record.media_operation_caller_scope != operation_caller_scope
                or operation_idempotency_key not in media_operation_record.media_operation_retry_receipts
            ):
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if media_operation_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _build_operation_detail(database_read_session, media_operation_record, operation_caller_scope)


def lookup_preview_operation(
    library_media_runtime: MediaLibraryService,
    import_preview_id: str,
    *,
    operation_caller_scope: OperationCallerScope,
) -> OperationDetail:
    """Find the committed operation associated with a caller preview.

    Args:
        library_media_runtime: Library containing the preview.
        import_preview_id: Preview used to accept the import.
        operation_caller_scope: Scope that created the preview.
    """
    with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
        media_operation_record = find_media_operation_by_preview(database_read_session, operation_caller_scope, import_preview_id)
        if media_operation_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _build_operation_detail(database_read_session, media_operation_record, operation_caller_scope)


def _build_operation_detail(
    database_read_session: Session, media_operation_record: MediaOperationRecord, operation_caller_scope: OperationCallerScope | None
) -> OperationDetail:
    """Add public results and retry units without exposing internal intents.

    Args:
        database_read_session: Snapshot containing the operation.
        media_operation_record: Durable operation record.
        operation_caller_scope: Scope used for available actions.
    """
    operation_summary_fields, retryable_unit_indices = _build_retry_summary(
        database_read_session, media_operation_record, operation_caller_scope
    )
    return OperationDetail(
        **operation_summary_fields,
        resource_id=media_operation_record.target_asset_id,
        retryable_units=retryable_unit_indices,
        result=_project_public_result(media_operation_record),
    )


def read_export_receipt(
    library_media_runtime: MediaLibraryService, media_operation_id: int, *, operation_caller_scope: OperationCallerScope = "workbench"
) -> ExportReceipt:
    """Read export progress without exposing the destination path.

    Args:
        library_media_runtime: Library owning the export.
        media_operation_id: Export operation to inspect.
        operation_caller_scope: Scope used to authorize verification.
    """
    with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
        media_operation_record = get_media_operation(database_read_session, media_operation_id)
        if media_operation_record is None or media_operation_record.media_operation_kind != "export":
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return _build_export_receipt(media_operation_record, operation_caller_scope)


def _build_export_receipt(media_operation_record: MediaOperationRecord, operation_caller_scope: OperationCallerScope) -> ExportReceipt:
    """Project export totals and progress from the saved receipt.

    Args:
        media_operation_record: Export operation record.
        operation_caller_scope: Scope used to authorize verification.
    """
    export_receipt_fields = media_operation_record.media_operation_receipt or {}
    return ExportReceipt(
        **_build_operation_summary(media_operation_record, operation_caller_scope).model_dump(mode="python"),
        asset_id=media_operation_record.target_asset_id or int(export_receipt_fields.get("asset_id", 0)),
        file_count=int(export_receipt_fields.get("file_count", media_operation_record.total_item_count or 0)),
        copied_count=int(export_receipt_fields.get("copied_count", media_operation_record.processed_item_count)),
        verified_bytes=int(export_receipt_fields.get("verified_bytes", 0)),
        output_name=export_receipt_fields.get("output_name"),
    )


def _project_public_result(media_operation_record: MediaOperationRecord) -> dict[str, object]:
    """Expose only the public fields of a management receipt."""
    return {
        public_field_name: public_field_value
        for public_field_name, public_field_value in (media_operation_record.media_operation_receipt or {}).items()
        if public_field_name in {"asset_id", "id", "file_id", "deleted", "repaired", "row_version", "cleanup_pending", "released_bytes"}
    }


def _build_operation_summary(
    media_operation_record: MediaOperationRecord, operation_caller_scope: OperationCallerScope | None
) -> OperationSummary:
    """Derive permitted actions from the operation state and caller.

    Args:
        media_operation_record: Operation and current progress.
        operation_caller_scope: Scope requesting the summary.
    """
    operation_error_fields = (
        OperationError(**media_operation_record.media_operation_error) if media_operation_record.media_operation_error else None
    )
    return OperationSummary(
        operation_id=media_operation_record.media_operation_id,
        kind=media_operation_record.media_operation_kind,
        status=media_operation_record.media_operation_status,
        phase=media_operation_record.media_operation_phase,
        processed=media_operation_record.processed_item_count,
        total=media_operation_record.total_item_count,
        cancel_requested=media_operation_record.is_cancellation_requested,
        can_verify_export=media_operation_record.media_operation_caller_scope == operation_caller_scope
        and media_operation_record.media_operation_kind == "export"
        and media_operation_record.media_operation_status == "unconfirmed",
        cancellable=(
            media_operation_record.media_operation_caller_scope == operation_caller_scope
            and media_operation_record.media_operation_status in ("queued", "running")
            and (
                media_operation_record.media_operation_kind == "import"
                or (media_operation_record.media_operation_kind == "export" and media_operation_record.media_operation_phase != "verifying")
            )
        ),
        cleanup_pending=media_operation_record.is_cleanup_pending,
        created_at_utc=media_operation_record.created_at_utc,
        updated_at_utc=media_operation_record.updated_at_utc,
        error=operation_error_fields,
    )


def _encode_operation_cursor(operation_cursor_key: tuple[str, int] | None) -> str | None:
    """Encode an exclusive timestamp and identifier pair.

    Args:
        operation_cursor_key: Next page key, absent on the last page.
    """
    if operation_cursor_key is None:
        return None
    return base64.urlsafe_b64encode(json.dumps(operation_cursor_key, separators=(",", ":")).encode("utf-8")).decode("ascii").rstrip("=")


def _encode_import_cursor(media_operation_id: int, receipt_page_offset: int) -> str:
    """Bind the next unit offset to its import operation.

    Args:
        media_operation_id: Operation that owns the page.
        receipt_page_offset: First unit position on the next page.
    """
    cursor_payload_bytes = json.dumps((media_operation_id, receipt_page_offset), separators=(",", ":")).encode("ascii")
    return base64.urlsafe_b64encode(cursor_payload_bytes).decode("ascii").rstrip("=")


def _read_import_cursor(media_operation_id: int, encoded_page_cursor: str | None) -> int:
    """Reject offsets belonging to another import or outside the valid range.

    Args:
        media_operation_id: Operation requested by the caller.
        encoded_page_cursor: Optional encoded import offset.
    """
    if encoded_page_cursor is None:
        return 0
    try:
        cursor_operation_id, receipt_page_offset = json.loads(
            base64.urlsafe_b64decode(encoded_page_cursor + "=" * (-len(encoded_page_cursor) % 4))
        )
        if (
            cursor_operation_id != media_operation_id
            or isinstance(receipt_page_offset, bool)
            or not isinstance(receipt_page_offset, int)
            or receipt_page_offset < 0
        ):
            raise ValueError
        return receipt_page_offset
    except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"fields": {"after": "invalid_cursor"}}) from None


def _read_operation_cursor(encoded_page_cursor: str | None) -> tuple[str, int] | None:
    """Validate the timestamp and identifier from an operation cursor.

    Args:
        encoded_page_cursor: Optional cursor returned by the operation list.
    """
    if encoded_page_cursor is None:
        return None
    try:
        creation_timestamp_text, media_operation_id = json.loads(
            base64.urlsafe_b64decode(encoded_page_cursor + "=" * (-len(encoded_page_cursor) % 4))
        )
        if (
            not isinstance(creation_timestamp_text, str)
            or not isinstance(media_operation_id, int)
            or isinstance(media_operation_id, bool)
            or media_operation_id <= 0
        ):
            raise ValueError
        return creation_timestamp_text, media_operation_id
    except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"fields": {"after": "invalid_cursor"}}) from None
