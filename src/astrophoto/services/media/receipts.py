"""Project saved media operations into public summaries, result pages and retry choices."""

from __future__ import annotations

import base64
import json

from sqlalchemy.orm import Session

from ...core.constants import DEFAULT_PAGE_ITEM_COUNT
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models.media_operations import MediaOperationItemRecord, MediaOperationRecord
from ...database.repositories.media_operations import (
    find_media_operation,
    find_media_operation_by_preview,
    get_media_operation,
    list_media_operations,
)
from ...domain.operations import STORAGE_OPERATION_KINDS, MediaOperationKind, OperationCallerScope
from ...schemas.media import (
    AssetExportReceiptRecord,
    AssetImportReceiptRecord,
    ImportUnitResult,
    MediaOperationDetailRecord,
    MediaOperationErrorRecord,
    MediaOperationPageResponse,
    MediaOperationSummaryRecord,
    OperationListInput,
    SequenceAppendReceiptRecord,
)
from .operations import _check_import_retry_units, _group_import_units, _resolve_import_unit_outcome
from .runtime import MediaLibraryService


def _build_retry_summary(
    database_read_session: Session,
    media_operation_record: MediaOperationRecord,
    operation_caller_scope: OperationCallerScope | None,
    import_items_by_unit: dict[int, list[MediaOperationItemRecord]] | None = None,
) -> tuple[dict[str, object], list[int]]:
    """Project retry eligibility from the same snapshot as the operation summary.

    Args:
        database_read_session: Current receipt snapshot.
        media_operation_record: Operation being inspected.
        operation_caller_scope: Scope allowed to retry the operation.
        import_items_by_unit: Already loaded units when rendering a paged receipt.
    """
    operation_summary_record = _build_operation_summary(media_operation_record, operation_caller_scope)
    retryable_unit_indices: list[int] = []
    if media_operation_record.media_operation_caller_scope == operation_caller_scope:
        import_retry_decision = _check_import_retry_units(
            media_operation_record, database_read_session=database_read_session, import_unit_groups_by_index=import_items_by_unit
        )
        retryable_unit_indices = list(import_retry_decision.retryable_unit_indices)
    return operation_summary_record.model_dump(mode="python"), retryable_unit_indices


def read_operation_receipt(
    library_media_runtime: MediaLibraryService,
    media_operation_id: int,
    *,
    after_page_cursor: str | None,
    maximum_item_count: int,
    operation_caller_scope: OperationCallerScope,
) -> AssetImportReceiptRecord | SequenceAppendReceiptRecord | AssetExportReceiptRecord | MediaOperationDetailRecord:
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
    maximum_item_count: int = DEFAULT_PAGE_ITEM_COUNT,
    operation_caller_scope: OperationCallerScope = "workbench",
) -> AssetImportReceiptRecord | SequenceAppendReceiptRecord:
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
) -> AssetImportReceiptRecord | SequenceAppendReceiptRecord:
    """Report whole-operation totals and one page of unit results.

    Args:
        database_read_session: Snapshot containing the operation and all units.
        media_operation_record: Import or append record.
        operation_caller_scope: Scope used for retry eligibility.
        after_page_cursor: Optional cursor bound to this import.
        maximum_item_count: Maximum units included on this page.
    """
    saved_import_receipt = media_operation_record.media_operation_receipt or {}
    if saved_import_receipt.get("append"):
        operation_summary_fields, retryable_unit_indices = _build_retry_summary(
            database_read_session, media_operation_record, operation_caller_scope
        )
        append_result_fields = saved_import_receipt.get("append_result") or {}
        if not append_result_fields:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return SequenceAppendReceiptRecord(
            retryable_unit_indices=retryable_unit_indices,
            expected_asset_version=(saved_import_receipt.get("request_metadata") or {}).get("append_to", {}).get("expected_version"),
            **operation_summary_fields,
            target_asset_identifier=int(append_result_fields["asset_id"]),
            added_file_count=append_result_fields.get("added_count"),
            asset_file_count=append_result_fields.get("file_count"),
            asset_row_version=append_result_fields.get("row_version"),
        )
    receipt_page_offset = _read_import_cursor(media_operation_record.media_operation_id, after_page_cursor)
    import_items_by_unit = _group_import_units(database_read_session, media_operation_record.media_operation_id)
    operation_summary_fields, retryable_unit_indices = _build_retry_summary(
        database_read_session, media_operation_record, operation_caller_scope, import_items_by_unit
    )
    retryable_index_set = set(retryable_unit_indices)
    created_page_results: list[ImportUnitResult] = []
    failed_page_results: list[ImportUnitResult] = []
    pending_page_indices: list[int] = []
    created_asset_count = failed_unit_count = 0
    total_unit_count = len(import_items_by_unit)
    receipt_end_index = min(receipt_page_offset + maximum_item_count, total_unit_count)
    for receipt_unit_position, (import_unit_index, operation_work_items) in enumerate(sorted(import_items_by_unit.items())):
        is_on_page = receipt_page_offset <= receipt_unit_position < receipt_end_index
        committed_operation_item, failed_operation_item = _resolve_import_unit_outcome(operation_work_items)
        if committed_operation_item is not None:
            created_asset_count += 1
            if not is_on_page:
                continue
            created_asset_fields = committed_operation_item.operation_item_receipt or {}
            created_page_results.append(
                ImportUnitResult(
                    operation_unit_index=import_unit_index,
                    failed_source_name=None,
                    created_asset_identifier=int(created_asset_fields["asset_id"]),
                    asset_media_type=created_asset_fields.get("media_type"),
                    asset_file_count=created_asset_fields.get("file_count"),
                    asset_row_version=created_asset_fields.get("row_version"),
                    plan_source_index=(committed_operation_item.media_operation_item_intent or {}).get("source_index"),
                    application_error_code=None,
                    failure_observation_stage=None,
                    failure_reason_code=None,
                    request_correlation_identifier=None,
                    is_unit_retryable=None,
                )
            )
        elif failed_operation_item is not None:
            failed_unit_count += 1
            if not is_on_page:
                continue
            item_error_fields = failed_operation_item.media_operation_item_error or {}
            failed_page_results.append(
                ImportUnitResult(
                    operation_unit_index=import_unit_index,
                    created_asset_identifier=None,
                    asset_media_type=None,
                    asset_file_count=None,
                    asset_row_version=None,
                    plan_source_index=item_error_fields.get(
                        "source_index", (failed_operation_item.media_operation_item_intent or {}).get("source_index")
                    ),
                    failed_source_name=item_error_fields.get("filename"),
                    application_error_code=str(item_error_fields.get("code", "operation_failed")),
                    failure_observation_stage=str(item_error_fields.get("stage", failed_operation_item.media_operation_item_stage)),
                    failure_reason_code=str(item_error_fields.get("reason_code", "operation_failed")),
                    request_correlation_identifier=item_error_fields.get("request_id"),
                    is_unit_retryable=import_unit_index in retryable_index_set and bool(item_error_fields.get("retryable", False)),
                )
            )
        elif is_on_page:
            pending_page_indices.append(import_unit_index)
    return AssetImportReceiptRecord(
        retryable_unit_indices=retryable_unit_indices,
        **operation_summary_fields,
        planned_asset_count=int(saved_import_receipt.get("planned_asset_count", total_unit_count)),
        created_asset_count=created_asset_count,
        failed_unit_count=failed_unit_count,
        remaining_unit_count=total_unit_count - created_asset_count - failed_unit_count,
        created_unit_results=created_page_results,
        failed_unit_results=failed_page_results,
        remaining_unit_indices=pending_page_indices,
        next_page_cursor=_encode_receipt_cursor((media_operation_record.media_operation_id, receipt_end_index))
        if receipt_end_index < total_unit_count
        else None,
    )


def list_operation_receipts(
    library_media_runtime: MediaLibraryService,
    operation_list_input: OperationListInput,
    *,
    operation_caller_scope: OperationCallerScope | None = "workbench",
) -> MediaOperationPageResponse:
    """List operation summaries and counts in one read snapshot.

    Args:
        library_media_runtime: Library owning the operations.
        operation_list_input: Filters and pagination controls.
        operation_caller_scope: Scope allowed to act on the results.
    """
    runtime_resource_manager = getattr(library_media_runtime.media_operation_runner,"runtime_resource_manager",None)
    waiting_tasks_by_owner = {
        task_wait_record.execution_owner_key:task_wait_record for task_wait_record in runtime_resource_manager.read_resource_status().resource_wait_entries
    } if runtime_resource_manager else {}
    previous_operation_key = _read_operation_cursor(operation_list_input.after_page_cursor)
    with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
        operation_result_page = list_media_operations(
            database_read_session,
            media_operation_kind=operation_list_input.media_operation_kind,
            operation_view_kind=operation_list_input.operation_view_kind,
            after_operation_cursor=previous_operation_key,
            maximum_item_count=operation_list_input.maximum_item_count,
            should_include_storage=operation_caller_scope=="workbench",
        )
        return MediaOperationPageResponse(
            operation_summary_records=[
                _build_operation_summary(listed_operation_record, operation_caller_scope).model_copy(
                    update={
                        "prepared_file_count": library_media_runtime.prepared_counts_by_operation.get(
                            listed_operation_record.media_operation_id, ((listed_operation_record.media_operation_receipt or {}).get("pause") or {}).get("prepared")
                        ),
                        "resource_wait_reason": waiting_tasks_by_owner[f"operation:{listed_operation_record.media_operation_id}"].resource_wait_reason
                        if f"operation:{listed_operation_record.media_operation_id}" in waiting_tasks_by_owner
                        and listed_operation_record.media_operation_status in ("queued","running") else None,
                        "memory_deficit_bytes": waiting_tasks_by_owner[f"operation:{listed_operation_record.media_operation_id}"].memory_deficit_bytes
                        if f"operation:{listed_operation_record.media_operation_id}" in waiting_tasks_by_owner else None,
                        "is_source_selection_required": (
                            listed_operation_record.media_operation_status == "paused"
                            and listed_operation_record.media_operation_kind == "import"
                            and ((listed_operation_record.media_operation_receipt or {}).get("pause") or {}).get("requires_selection", True)
                            and listed_operation_record.media_operation_id not in library_media_runtime.paused_plans_by_operation
                        )
                    }
                )
                for listed_operation_record in operation_result_page.page_item_records
            ],
            total_operation_count=operation_result_page.matched_record_count,
            active_operation_count=operation_result_page.active_operation_count,
            next_page_cursor=_encode_receipt_cursor(operation_result_page.next_page_cursor),
        )


def read_operation_detail(
    library_media_runtime: MediaLibraryService,
    media_operation_id: int,
    *,
    operation_caller_scope: OperationCallerScope | None = "workbench",
) -> MediaOperationDetailRecord:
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
) -> MediaOperationDetailRecord:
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
) -> MediaOperationDetailRecord:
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
) -> MediaOperationDetailRecord:
    """Add public results and retry units without exposing internal intents.

    Args:
        database_read_session: Snapshot containing the operation.
        media_operation_record: Durable operation record.
        operation_caller_scope: Scope used for available actions.
    """
    if media_operation_record.media_operation_kind in STORAGE_OPERATION_KINDS and operation_caller_scope != "workbench":
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    operation_summary_fields, retryable_unit_indices = _build_retry_summary(
        database_read_session, media_operation_record, operation_caller_scope
    )
    return MediaOperationDetailRecord(
        **operation_summary_fields,
        related_resource_identifier=media_operation_record.target_asset_id,
        retryable_unit_indices=retryable_unit_indices,
        operation_result_payload=_project_public_result(media_operation_record),
    )


def read_export_receipt(
    library_media_runtime: MediaLibraryService, media_operation_id: int, *, operation_caller_scope: OperationCallerScope = "workbench"
) -> AssetExportReceiptRecord:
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


def _build_export_receipt(
    media_operation_record: MediaOperationRecord,
    operation_caller_scope: OperationCallerScope,
) -> AssetExportReceiptRecord:
    """Project export totals and progress from the saved receipt.

    Args:
        media_operation_record: Export operation record.
        operation_caller_scope: Scope used to authorize verification.
    """
    export_receipt_fields = media_operation_record.media_operation_receipt or {}
    return AssetExportReceiptRecord(
        **_build_operation_summary(media_operation_record, operation_caller_scope).model_dump(mode="python"),
        exported_asset_identifier=media_operation_record.target_asset_id or int(export_receipt_fields.get("asset_id", 0)),
        exported_file_count=int(export_receipt_fields.get("file_count", media_operation_record.total_item_count or 0)),
        copied_file_count=int(export_receipt_fields.get("copied_count", media_operation_record.processed_item_count)),
        verified_byte_count=int(export_receipt_fields.get("verified_bytes", 0)),
        output_file_name=export_receipt_fields.get("output_name"),
    )


def _project_public_result(media_operation_record: MediaOperationRecord) -> dict[str, object]:
    """Expose only the public fields of a management receipt."""
    return {
        public_field_name: public_field_value
        for public_field_name, public_field_value in (media_operation_record.media_operation_receipt or {}).items()
        if public_field_name in {"asset_id", "id", "file_id", "deleted", "repaired", "row_version", "cleanup_pending", "released_bytes",
                                 "moved_ids","skipped","pending_ids","backup_version_id","verified","archived_count","failed_ids","copied_bytes",
                                 "restored_path","restored_library_id","missing_count","mode","remaining_count","failed_files"}
    }


def _build_operation_summary(
    media_operation_record: MediaOperationRecord, operation_caller_scope: OperationCallerScope | None
) -> MediaOperationSummaryRecord:
    """Derive permitted actions from the operation state and caller.

    Args:
        media_operation_record: Operation and current progress.
        operation_caller_scope: Scope requesting the summary.
    """
    operation_error_record = (
        MediaOperationErrorRecord(**media_operation_record.media_operation_error) if media_operation_record.media_operation_error else None
    )
    is_operation_owner = media_operation_record.media_operation_caller_scope == operation_caller_scope or (
        operation_caller_scope == "workbench" and media_operation_record.media_operation_kind == "import"
        and media_operation_record.media_operation_status == "paused"
    )
    import_result_fields = (
        media_operation_record.media_operation_receipt or {} if media_operation_record.media_operation_kind == "import" else {}
    )
    paused_import_fields = import_result_fields.get("pause", {}) if media_operation_record.media_operation_status == "paused" else {}
    return MediaOperationSummaryRecord(
        media_operation_identifier=media_operation_record.media_operation_id,
        can_resume_import=bool(paused_import_fields and operation_caller_scope == "workbench" and not media_operation_record.is_cancellation_requested),
        prepared_file_count=paused_import_fields.get("prepared"),
        import_pause_version=paused_import_fields.get("version"),
        paused_location_name=paused_import_fields.get("location_name"),
        media_operation_kind=media_operation_record.media_operation_kind,
        operation_status_kind=media_operation_record.media_operation_status,
        operation_phase_kind=media_operation_record.media_operation_phase,
        processed_item_count=media_operation_record.processed_item_count,
        operation_asset_name=import_result_fields.get("asset_name"),
        imported_media_type=(import_result_fields.get("request_metadata") or {}).get("media_type"),
        completed_asset_count=import_result_fields.get("created_count"),
        unsuccessful_asset_count=import_result_fields.get("failed_count"),
        total_item_count=media_operation_record.total_item_count,
        is_cancellation_requested=media_operation_record.is_cancellation_requested,
        can_verify_export=is_operation_owner
        and media_operation_record.media_operation_kind == "export"
        and media_operation_record.media_operation_status == "unconfirmed",
        is_operation_cancellable=(
            is_operation_owner
            and media_operation_record.media_operation_status in ("queued", "running", "paused")
            and (
                (media_operation_record.media_operation_kind in STORAGE_OPERATION_KINDS and operation_caller_scope=="workbench"
                 and media_operation_record.media_operation_phase not in ("committed","cleaning"))
                or media_operation_record.media_operation_kind == "import"
                or (media_operation_record.media_operation_kind == "export" and media_operation_record.media_operation_phase != "verifying")
            )
        ),
        is_cleanup_pending=media_operation_record.is_cleanup_pending,
        created_at_utc=media_operation_record.created_at_utc,
        updated_at_utc=media_operation_record.updated_at_utc,
        operation_error_record=operation_error_record,
    )


def _encode_receipt_cursor(receipt_cursor_key: tuple[str | int, int] | None) -> str | None:
    """Encode a two-part receipt position as compact JSON without Base64 padding.

    Args:
        receipt_cursor_key: Creation time and operation ID, or import ID and unit offset.
    """
    if receipt_cursor_key is None:
        return None
    cursor_payload_bytes = json.dumps(receipt_cursor_key, separators=(",", ":")).encode("ascii")
    return base64.urlsafe_b64encode(cursor_payload_bytes).decode("ascii").rstrip("=")


def _build_invalid_cursor_error() -> AstroPhotoError:
    """Reject an invalid receipt position without echoing the supplied cursor."""
    return AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"fields": {"after": "invalid_cursor"}})


def _decode_receipt_cursor(encoded_page_cursor: str) -> tuple[object, object]:
    """Decode the pair before the caller checks its meaning for this page.

    Args:
        encoded_page_cursor: Client-supplied cursor for operations or units.
    """
    try:
        cursor_payload_bytes = base64.urlsafe_b64decode(encoded_page_cursor + "=" * (-len(encoded_page_cursor) % 4))
        cursor_anchor_value, cursor_position_value = json.loads(cursor_payload_bytes)
    except (ValueError, TypeError):
        raise _build_invalid_cursor_error() from None
    return cursor_anchor_value, cursor_position_value


def _read_import_cursor(media_operation_id: int, encoded_page_cursor: str | None) -> int:
    """Reject offsets belonging to another import or outside the valid range.

    Args:
        media_operation_id: Operation requested by the caller.
        encoded_page_cursor: Optional encoded import offset.
    """
    if encoded_page_cursor is None:
        return 0
    cursor_operation_id, receipt_page_offset = _decode_receipt_cursor(encoded_page_cursor)
    if (
        cursor_operation_id != media_operation_id
        or isinstance(receipt_page_offset, bool)
        or not isinstance(receipt_page_offset, int)
        or receipt_page_offset < 0
    ):
        raise _build_invalid_cursor_error()
    return receipt_page_offset


def _read_operation_cursor(encoded_page_cursor: str | None) -> tuple[str, int] | None:
    """Validate the timestamp and identifier from an operation cursor.

    Args:
        encoded_page_cursor: Optional cursor returned by the operation list.
    """
    if encoded_page_cursor is None:
        return None
    creation_timestamp_text, media_operation_id = _decode_receipt_cursor(encoded_page_cursor)
    if (
        not isinstance(creation_timestamp_text, str)
        or not isinstance(media_operation_id, int)
        or isinstance(media_operation_id, bool)
        or media_operation_id <= 0
    ):
        raise _build_invalid_cursor_error()
    return creation_timestamp_text, media_operation_id
