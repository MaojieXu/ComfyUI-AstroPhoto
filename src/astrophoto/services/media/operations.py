"""Operations for managed media."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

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
from ...domain.operations import MediaOperationKind, OperationCallerScope, OperationPhaseKind, OperationStatusKind
from ...schemas.media import OperationCancellationReceipt
from ...storage.media import MediaFileIdentity
from .runtime import MediaLibraryService


def _mark_management_operation_blocked(
    media_runtime_service: MediaLibraryService, media_operation_id: int, operation_refusal_reason: str
) -> None:
    """Mark a management operation blocked and remove it from runtime queues.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        operation_refusal_reason: Reason code explaining a refused operation action.
    """
    with media_runtime_service._media_state_lock:
        media_runtime_service._export_targets_by_operation.pop(media_operation_id, None)
        media_runtime_service._repair_sources_by_operation.pop(media_operation_id, None)
    _finish_management_operation(
        media_runtime_service,
        media_operation_id,
        media_operation_status="blocked",
        operation_result_payload=None,
        operation_error_payload={
            "code": operation_refusal_reason,
            "stage": "queue",
            "reason_code": operation_refusal_reason,
            "request_id": None,
        },
    )


def cancel_media_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    *,
    operation_caller_scope: OperationCallerScope,
    media_operation_kind: MediaOperationKind | None = None,
) -> OperationCancellationReceipt:
    """Request cancellation of an owned import or export operation.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        operation_caller_scope: Caller scope that owns the preview or operation.
        media_operation_kind: Kind of media operation accepted by this call.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if (
            media_operation_record is None
            or media_operation_record.media_operation_caller_scope != operation_caller_scope
            or media_operation_record.media_operation_kind not in ("import", "export")
        ):
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if media_operation_kind is not None and media_operation_record.media_operation_kind != media_operation_kind:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if media_operation_record.media_operation_kind == "export" and media_operation_record.media_operation_phase == "verifying":
            raise AstroPhotoError(
                ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "operation_not_cancellable"}
            )
        if media_operation_record.media_operation_status not in ("queued", "running"):
            return OperationCancellationReceipt(
                media_operation_identifier=media_operation_record.media_operation_id,
                operation_status_kind=media_operation_record.media_operation_status,
                is_cancellation_requested=media_operation_record.is_cancellation_requested,
            )
        media_operation_record.is_cancellation_requested = True
        media_operation_status = media_operation_record.media_operation_status
    media_runtime_service.media_operation_runner.request_operation_cancel(media_operation_id)
    return OperationCancellationReceipt(
        media_operation_identifier=media_operation_id,
        operation_status_kind=media_operation_status,
        is_cancellation_requested=True,
    )


def _list_all_operation_items(
    media_runtime_service: MediaLibraryService,
    database_read_session: Session,
    media_operation_id: int,
) -> Iterator[MediaOperationItemRecord]:
    """Yield every operation item across bounded repository pages.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        database_read_session: Open read session used for bounded repository queries.
        media_operation_id: Identifier of the durable media operation.
    """
    operation_page_cursor = None
    while True:
        operation_page_record = list_media_operation_items(
            database_read_session,
            media_operation_id,
            after_operation_item_index=operation_page_cursor,
            maximum_item_count=media_runtime_service.media_runtime_settings.max_plan_items,
        )
        yield from operation_page_record.page_item_records
        if operation_page_record.next_page_cursor is None:
            break
        operation_page_cursor = operation_page_record.next_page_cursor


def _finish_management_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    *,
    media_operation_status: OperationStatusKind,
    operation_result_payload: dict[str, object] | None,
    operation_error_payload: dict[str, object] | None = None,
    is_cleanup_pending: bool | None = None,
) -> None:
    """Persist a terminal management operation status, receipt, and error payload.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        media_operation_status: Durable operation status to persist or inspect.
        operation_result_payload: Result payload merged into an operation or item receipt.
        operation_error_payload: Optional structured error to persist with the operation.
        is_cleanup_pending: Whether cleanup state is already pending on the operation.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if media_operation_record is None:
            return
        media_operation_receipt = dict(media_operation_record.media_operation_receipt or {})
        if operation_result_payload is not None:
            media_operation_receipt.update(operation_result_payload)
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {
                "status": media_operation_status,
                "phase": "finished",
                "receipt": media_operation_receipt,
                "cleanup_pending": (media_operation_record.is_cleanup_pending and media_operation_status != "completed")
                if is_cleanup_pending is None
                else is_cleanup_pending,
                "error": operation_error_payload,
            },
        )


def _mark_cleanup_pending(media_runtime_service: MediaLibraryService, media_operation_id: int) -> None:
    """Record that owned asset-directory cleanup still requires recovery.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        if media_operation_record is not None:
            update_media_operation(
                database_write_transaction.database_write_session,
                media_operation_id,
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


def _update_operation_state(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    *,
    media_operation_status: OperationStatusKind,
    media_operation_phase: OperationPhaseKind,
) -> None:
    """Persist an operation status and phase transition.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        media_operation_status: Durable operation status to persist or inspect.
        media_operation_phase: Durable operation phase to persist or inspect.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {"status": media_operation_status, "phase": media_operation_phase},
        )


def _update_operation_item(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    operation_item_index: int,
    *,
    operation_item_stage: str,
    operation_item_intent=None,
    operation_result_payload=None,
) -> None:
    """Open a write transaction and save one operation-item checkpoint.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        operation_item_index: Zero-based index of one operation item.
        operation_item_stage: Stage value written to one operation item.
        operation_item_intent: Intent fields merged into one operation item.
        operation_result_payload: Result payload merged into an operation or item receipt.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        _set_operation_item(
            database_write_transaction.database_write_session,
            media_operation_id,
            operation_item_index,
            operation_item_stage=operation_item_stage,
            operation_item_intent=operation_item_intent,
            operation_result_payload=operation_result_payload,
        )


def _set_operation_item(
    database_write_session: Session,
    media_operation_id: int,
    operation_item_index: int,
    *,
    operation_item_stage: str,
    operation_item_intent=None,
    operation_result_payload=None,
) -> None:
    """Merge one operation-item checkpoint inside an existing write session.

    Args:
        database_write_session: Open write session that owns the database changes.
        media_operation_id: Identifier of the durable media operation.
        operation_item_index: Zero-based index of one operation item.
        operation_item_stage: Stage value written to one operation item.
        operation_item_intent: Intent fields merged into one operation item.
        operation_result_payload: Result payload merged into an operation or item receipt.
    """
    media_operation_item_row = database_write_session.get(MediaOperationItemRecord, (media_operation_id, operation_item_index))
    if media_operation_item_row is None:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    database_field_changes = {"stage": operation_item_stage}
    if operation_item_intent is not None:
        database_field_changes["intent"] = operation_item_intent
    if operation_result_payload is not None:
        database_field_changes["result"] = {**(media_operation_item_row.operation_item_receipt or {}), **operation_result_payload}
    update_media_operation_item(database_write_session, media_operation_id, operation_item_index, database_field_changes)


class _OperationCancelledError(Exception):
    """Signal cooperative cancellation from a media worker."""

    pass


def _format_utc_timestamp(utc_timestamp_value: datetime) -> str:
    """Format an aware timestamp as a UTC ISO-8601 string with microsecond precision.

    Args:
        utc_timestamp_value: Aware datetime value to format in UTC.
    """
    return utc_timestamp_value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _compute_request_digest(request_field_values: dict[str, object]) -> str:
    """Compute the canonical SHA-256 digest of request field values.

    Args:
        request_field_values: Operation request values canonicalized for hashing.
    """
    serialized_plan_json = json.dumps(request_field_values, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized_plan_json.encode("utf-8")).hexdigest()


def _encode_fingerprint_json(media_file_identity: MediaFileIdentity | None) -> dict[str, int] | None:
    """Encode a physical file identity for persistence.

    Args:
        media_file_identity: Physical identity of a verified media file.
    """
    return media_file_identity.encode_file_identity() if media_file_identity is not None else None


def _decode_file_identity(encoded_file_identity: dict[str, int]) -> MediaFileIdentity:
    """Decode a persisted file identity mapping into its typed value.

    Args:
        encoded_file_identity: Persisted mapping containing the file's physical identity.
    """
    return MediaFileIdentity.decode_file_identity(encoded_file_identity)


def _is_queue_unavailable(media_operation_record: MediaOperationRecord) -> bool:
    """Return whether an operation was blocked because the runner queue was unavailable.

    Args:
        media_operation_record: ORM record describing the operation being evaluated.
    """
    operation_error_payload = media_operation_record.media_operation_error or {}
    return (
        media_operation_record.media_operation_status == "blocked"
        and operation_error_payload.get("reason_code") == "operation_queue_unavailable"
    )


@dataclass(frozen=True, slots=True)
class _ImportRetryDecisionRecord:
    """Capture retry refusal context and sorted retryable unit indices."""

    operation_refusal_reason: str | None
    retryable_unit_indices: tuple[int, ...]


def _import_retry_refusal(media_operation_record: MediaOperationRecord) -> str | None:
    """Return the operation-level reason that prevents import retry, if any.

    Args:
        media_operation_record: ORM record describing the operation being evaluated.
    """
    if media_operation_record.media_operation_kind != "import" or media_operation_record.media_operation_status not in (
        "failed",
        "partial",
        "blocked",
        "cancelled",
    ):
        return "operation_not_retryable"
    saved_request_metadata = (media_operation_record.media_operation_receipt or {}).get("request_metadata") or {}
    if saved_request_metadata.get("project_target") is not None:
        return "project_target_retired"
    if media_operation_record.is_cleanup_pending:
        return "cleanup_pending"
    return None


def _check_import_retry_units(
    media_operation_record: MediaOperationRecord,
    database_read_session: Session | None = None,
    import_unit_groups_by_index: dict[int, list[MediaOperationItemRecord]] | None = None,
) -> _ImportRetryDecisionRecord:
    """Classify import units as retryable through one shared eligibility decision.

    Args:
        media_operation_record: ORM record describing the operation being evaluated.
        database_read_session: Open read session used for bounded repository queries.
        import_unit_groups_by_index: Operation items grouped by unit index.
    """
    retry_refusal_reason = _import_retry_refusal(media_operation_record)
    if retry_refusal_reason is not None:
        return _ImportRetryDecisionRecord(retry_refusal_reason, ())
    if import_unit_groups_by_index is None:
        if database_read_session is None:
            raise ValueError("database_read_session is required when import_unit_groups_by_index is omitted")
        import_unit_groups_by_index = _group_import_units(database_read_session, media_operation_record.media_operation_id)
    is_queue_blocked = _is_queue_unavailable(media_operation_record)
    retryable_unit_list = []
    for import_unit_index, operation_work_items in import_unit_groups_by_index.items():
        if any(
            operation_work_item.operation_item_receipt and operation_work_item.operation_item_receipt.get("asset_id")
            for operation_work_item in operation_work_items
        ):
            continue
        if (
            is_queue_blocked
            or any(
                operation_work_item.media_operation_item_error and operation_work_item.media_operation_item_error.get("retryable")
                for operation_work_item in operation_work_items
            )
            or all(not operation_work_item.operation_item_receipt for operation_work_item in operation_work_items)
        ):
            retryable_unit_list.append(import_unit_index)
    return _ImportRetryDecisionRecord(None if retryable_unit_list else "units_not_retryable", tuple(sorted(retryable_unit_list)))


def _group_import_units(
    database_read_session, media_operation_id: int, import_unit_indices: list[int] | None = None
) -> dict[int, list[MediaOperationItemRecord]]:
    # A persisted plan may predate a reduction of the runtime admission limit.
    """Group operation items by import unit with bounded repository paging.

    Args:
        database_read_session: Open read session used for bounded repository queries.
        media_operation_id: Identifier of the durable media operation.
        import_unit_indices: Selected import unit indices.
    """
    operation_page_record = list_media_operation_items(
        database_read_session, media_operation_id, selected_unit_indices=import_unit_indices, maximum_item_count=MAX_MEDIA_PLAN_ITEMS
    )
    import_unit_groups_by_index: dict[int, list[MediaOperationItemRecord]] = {}
    for operation_work_item in operation_page_record.page_item_records:
        import_unit_groups_by_index.setdefault(operation_work_item.operation_unit_index, []).append(operation_work_item)
    return import_unit_groups_by_index
