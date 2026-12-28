"""Session-scoped persistence for media operations and their work units."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import and_, func, or_, select, tuple_
from sqlalchemy.orm import Session, load_only

from ...core.constants import DEFAULT_PAGE_ITEM_COUNT
from ...domain.assets import AssetMediaType
from ...domain.equipment import normalize_search_name_key
from ...domain.operations import (
    STORAGE_OPERATION_KINDS,
    MediaOperationKind,
    OperationCallerScope,
    OperationPhaseKind,
    OperationStatusKind,
)
from ..models.assets import MediaAssetRecord
from ..models.media_operations import MediaOperationItemRecord, MediaOperationRecord
from .pagination import RepositoryPageResult

type MediaOperationViewKind = Literal["active", "attention", "all"]

_DEFAULT_OPERATION_ITEMS_PER_PAGE = 100
_ACTIVE_OPERATION_STATUSES = ("queued", "running")
_ATTENTION_OPERATION_STATUSES = (
    "paused",
    "blocked",
    "failed",
    "partial",
    "unconfirmed",
)
_OPERATION_FIELD_COLUMNS = {
    "status": "media_operation_status",
    "phase": "media_operation_phase",
    "cancel_requested": "is_cancellation_requested",
    "cleanup_pending": "is_cleanup_pending",
    "preview_id": "media_operation_preview_id",
    "target_asset_id": "target_asset_id",
    "total": "total_item_count",
    "processed": "processed_item_count",
    "retry_receipts": "media_operation_retry_receipts",
    "receipt": "media_operation_receipt",
    "error": "media_operation_error",
}
_OPERATION_ITEM_FIELD_COLUMNS = {
    "unit_index": "operation_unit_index",
    "asset_id": "media_asset_id",
    "file_id": "managed_file_id",
    "stage": "media_operation_item_stage",
    "intent": "media_operation_item_intent",
    "result": "operation_item_receipt",
    "error": "media_operation_item_error",
}


@dataclass(frozen=True, slots=True)
class MediaOperationInput:
    """Describe one media operation to create in a caller-owned transaction."""

    media_operation_kind: MediaOperationKind
    media_operation_caller_scope: OperationCallerScope
    media_operation_idempotency_key: str
    media_operation_request_digest: str
    media_operation_status: OperationStatusKind = "queued"
    media_operation_phase: OperationPhaseKind = "queued"
    is_cancel_requested: bool = False
    is_cleanup_pending: bool = False
    preview_resource_id: str | None = None
    target_asset_id: int | None = None
    total_item_count: int | None = None
    processed_item_count: int = 0
    retry_receipt_records: dict[str, object] | None = None
    media_operation_receipt: dict[str, object] | None = None
    media_operation_error: dict[str, object] | None = None


@dataclass(frozen=True, slots=True)
class MediaOperationItemInput:
    """Describe one media-operation work item to create."""

    operation_item_index: int
    operation_unit_index: int
    operation_stage_name: str
    asset_record_id: int | None = None
    file_record_id: int | None = None
    operation_intent_record: dict[str, object] | None = None
    operation_result_record: dict[str, object] | None = None
    operation_error_record: dict[str, object] | None = None


@dataclass(frozen=True, slots=True)
class MediaOperationPage(RepositoryPageResult[MediaOperationRecord, tuple[str, int]]):
    """Combine one filtered operation page with the current active count."""

    active_operation_count: int


@dataclass(frozen=True, slots=True)
class MediaOperationItemPage:
    """Hold one ordered work-item page and its continuation cursor."""

    page_item_records: list[MediaOperationItemRecord]
    next_page_cursor: int | None


def find_reserved_asset_names(
    database_read_session: Session, selected_media_type: AssetMediaType, candidate_name_keys: set[str]
) -> set[str]:
    """Read registered conflicts and names reserved by active imports in one snapshot.

    Args:
        database_read_session: Caller-owned admission or registration session.
        selected_media_type: Namespace for the new assets.
        candidate_name_keys: Normalized proposed names, one per asset.
    """
    registered_name_query = select(MediaAssetRecord.asset_name_key).where(
        MediaAssetRecord.asset_media_type == selected_media_type,
        MediaAssetRecord.asset_name_key.in_(candidate_name_keys),
    )
    # A queued import owns its names before the first directory or asset row exists.
    queued_import_intent = MediaOperationItemRecord.media_operation_item_intent
    reserved_name_query = (
        select(queued_import_intent["asset_name"].astext)
        .join(MediaOperationRecord, MediaOperationRecord.media_operation_id == MediaOperationItemRecord.media_operation_id)
        .where(
            MediaOperationRecord.media_operation_kind == "import",
            MediaOperationRecord.media_operation_status.in_((*_ACTIVE_OPERATION_STATUSES, "paused")),
            queued_import_intent["media_type"].astext == selected_media_type,
            queued_import_intent["asset_name"].astext.is_not(None),
        )
    )
    if selected_media_type == "sequence":
        reserved_name_query = reserved_name_query.where(MediaOperationItemRecord.operation_item_index == 0)
    return {
        normalize_search_name_key(occupied_asset_name)
        for occupied_asset_name in database_read_session.scalars(registered_name_query.union_all(reserved_name_query))
    }


def create_media_operation(
    database_write_session: Session,
    operation_input_record: MediaOperationInput,
    operation_item_inputs: Sequence[MediaOperationItemInput] = (),
) -> MediaOperationRecord:
    """Insert an operation and its initial items in the caller's write transaction.

    Args:
        database_write_session: Caller-owned write session.
        operation_input_record: Media operation fields to persist.
        operation_item_inputs: Initial ordered work-item inputs.

    Returns:
        Newly inserted media operation record.
    """
    created_operation_record = MediaOperationRecord(
        media_operation_kind=operation_input_record.media_operation_kind,
        media_operation_caller_scope=operation_input_record.media_operation_caller_scope,
        media_operation_idempotency_key=operation_input_record.media_operation_idempotency_key,
        media_operation_request_digest=operation_input_record.media_operation_request_digest,
        media_operation_status=operation_input_record.media_operation_status,
        media_operation_phase=operation_input_record.media_operation_phase,
        is_cancellation_requested=operation_input_record.is_cancel_requested,
        is_cleanup_pending=operation_input_record.is_cleanup_pending,
        media_operation_preview_id=operation_input_record.preview_resource_id,
        target_asset_id=operation_input_record.target_asset_id,
        total_item_count=operation_input_record.total_item_count,
        processed_item_count=operation_input_record.processed_item_count,
        media_operation_retry_receipts=(
            operation_input_record.retry_receipt_records if operation_input_record.retry_receipt_records is not None else {}
        ),
        media_operation_receipt=operation_input_record.media_operation_receipt,
        media_operation_error=operation_input_record.media_operation_error,
    )
    database_write_session.add(created_operation_record)
    database_write_session.flush()
    add_operation_items(
        database_write_session,
        created_operation_record.media_operation_id,
        operation_item_inputs,
    )
    return created_operation_record


def add_operation_items(
    database_write_session: Session,
    media_operation_id: int,
    operation_item_inputs: Sequence[MediaOperationItemInput],
) -> None:
    """Add ordered work items to an existing operation.

    Args:
        database_write_session: Caller-owned write session.
        media_operation_id: Parent media operation identifier.
        operation_item_inputs: Ordered work-item inputs to insert.
    """
    if not operation_item_inputs:
        return
    database_write_session.add_all(
        MediaOperationItemRecord(
            media_operation_id=media_operation_id,
            operation_item_index=operation_item_input.operation_item_index,
            operation_unit_index=operation_item_input.operation_unit_index,
            media_asset_id=operation_item_input.asset_record_id,
            managed_file_id=operation_item_input.file_record_id,
            media_operation_item_stage=operation_item_input.operation_stage_name,
            media_operation_item_intent=operation_item_input.operation_intent_record,
            operation_item_receipt=operation_item_input.operation_result_record,
            media_operation_item_error=operation_item_input.operation_error_record,
        )
        for operation_item_input in operation_item_inputs
    )
    database_write_session.flush()


def get_media_operation(
    database_read_session: Session,
    media_operation_id: int,
) -> MediaOperationRecord | None:
    """Return one media operation by its positive identifier."""
    return database_read_session.get(MediaOperationRecord, media_operation_id)


def find_media_operation(
    database_read_session: Session,
    media_operation_kind: MediaOperationKind,
    operation_caller_scope: OperationCallerScope,
    operation_idempotency_key: str,
) -> MediaOperationRecord | None:
    """Find one media operation by its scoped idempotency identity.

    Args:
        database_read_session: Caller-owned database session.
        media_operation_kind: Operation kind included in the scoped idempotency lookup.
        operation_caller_scope: Calling scope that owns the request and participates in the scoped lookup.
        operation_idempotency_key: Caller-supplied idempotency key.

    Returns:
        Matching media operation record when present.
    """
    operation_lookup_statement = select(MediaOperationRecord).where(
        MediaOperationRecord.media_operation_kind == media_operation_kind,
        MediaOperationRecord.media_operation_caller_scope == operation_caller_scope,
        MediaOperationRecord.media_operation_idempotency_key == operation_idempotency_key,
    )
    return database_read_session.scalar(operation_lookup_statement)


def find_media_operation_by_preview(
    database_read_session: Session,
    operation_caller_scope: OperationCallerScope,
    preview_resource_id: str,
) -> MediaOperationRecord | None:
    """Find one media operation by its scoped preview identity.

    Args:
        database_read_session: Caller-owned database session.
        operation_caller_scope: Calling scope that owns the preview.
        preview_resource_id: Preview identifier returned during planning.

    Returns:
        Matching media operation record when present.
    """
    operation_lookup_statement = select(MediaOperationRecord).where(
        MediaOperationRecord.media_operation_caller_scope == operation_caller_scope,
        MediaOperationRecord.media_operation_preview_id == preview_resource_id,
    )
    return database_read_session.scalar(operation_lookup_statement)


def list_recovery_operations(
    database_read_session: Session, *, after_operation_id: int, maximum_item_count: int
) -> list[tuple[int, MediaOperationKind]]:
    """Page through interrupted work without dashboard counts or receipt payloads.

    Args:
        database_read_session: Read snapshot owned by startup recovery.
        after_operation_id: Exclusive operation identifier, initially zero.
        maximum_item_count: Upper bound for this recovery page.
    """
    recovery_operation_query = (
        select(MediaOperationRecord.media_operation_id, MediaOperationRecord.media_operation_kind)
        .where(
            MediaOperationRecord.media_operation_id > after_operation_id,
            or_(
                MediaOperationRecord.media_operation_status.in_(_ACTIVE_OPERATION_STATUSES),
                and_(MediaOperationRecord.is_cleanup_pending.is_(True), MediaOperationRecord.media_operation_kind != "export"),
                and_(
                    MediaOperationRecord.media_operation_status == "unconfirmed",
                    MediaOperationRecord.media_operation_kind.in_(("import", "delete", "delete_frame", "repair",*STORAGE_OPERATION_KINDS)),
                ),
            ),
        )
        .order_by(MediaOperationRecord.media_operation_id)
        .limit(maximum_item_count)
    )
    return [
        (recovery_operation_id, recovery_operation_kind)
        for recovery_operation_id, recovery_operation_kind in database_read_session.execute(recovery_operation_query)
    ]


def list_pending_import_items(database_read_session: Session) -> list[tuple[MediaOperationRecord, MediaOperationItemRecord]]:
    """Group incomplete imports with their source items for upload ownership checks.

    Args:
        database_read_session: Snapshot shared by operation state and item results.
    """
    # A sibling without an upload may decide whether the entire unit can be retried.
    uploaded_unit_keys = select(MediaOperationItemRecord.media_operation_id, MediaOperationItemRecord.operation_unit_index).where(
        MediaOperationItemRecord.media_operation_item_intent["upload_key"].as_string().is_not(None)
    )
    pending_import_query = (
        select(MediaOperationRecord, MediaOperationItemRecord)
        .join(MediaOperationItemRecord, MediaOperationRecord.media_operation_id == MediaOperationItemRecord.media_operation_id)
        .options(
            load_only(
                MediaOperationRecord.media_operation_kind,
                MediaOperationRecord.media_operation_status,
                MediaOperationRecord.is_cleanup_pending,
                MediaOperationRecord.media_operation_receipt,
                MediaOperationRecord.media_operation_error,
            ),
            load_only(
                MediaOperationItemRecord.operation_unit_index,
                MediaOperationItemRecord.media_operation_item_intent,
                MediaOperationItemRecord.operation_item_receipt,
                MediaOperationItemRecord.media_operation_item_error,
            ),
        )
        .where(
            MediaOperationRecord.media_operation_kind == "import",
            MediaOperationRecord.media_operation_status != "completed",
            tuple_(MediaOperationItemRecord.media_operation_id, MediaOperationItemRecord.operation_unit_index).in_(uploaded_unit_keys),
        )
        .order_by(MediaOperationRecord.media_operation_id, MediaOperationItemRecord.operation_item_index)
    )
    return [
        (pending_import_record, pending_item_record)
        for pending_import_record, pending_item_record in database_read_session.execute(pending_import_query)
    ]


def list_media_operations(
    database_read_session: Session,
    *,
    media_operation_kind: MediaOperationKind | None = None,
    operation_view_kind: MediaOperationViewKind = "all",
    after_operation_cursor: tuple[str, int] | None = None,
    maximum_item_count: int = DEFAULT_PAGE_ITEM_COUNT,
    should_include_storage: bool = True,
) -> MediaOperationPage:
    """List filtered media operations with total and active counts.

    Args:
        database_read_session: Caller-owned database session.
        media_operation_kind: Optional media operation kind filter.
        operation_view_kind: Active, attention or all operation view.
        after_operation_cursor: Exclusive created-time and identifier cursor.
        maximum_item_count: Maximum operations returned in one page.
        should_include_storage: Only the workbench can inspect storage management operations.

    Returns:
        One operation page with full filtered and active counts.
    """
    operation_kind_filters = () if media_operation_kind is None else (MediaOperationRecord.media_operation_kind == media_operation_kind,)
    if not should_include_storage:
        operation_kind_filters += (MediaOperationRecord.media_operation_kind.not_in(STORAGE_OPERATION_KINDS),)
    active_operation_filters = (*operation_kind_filters, MediaOperationRecord.media_operation_status.in_(_ACTIVE_OPERATION_STATUSES))
    if operation_view_kind == "active":
        operation_filter_predicates = active_operation_filters
    elif operation_view_kind == "attention":
        operation_filter_predicates = (
            *operation_kind_filters,
            or_(
                MediaOperationRecord.media_operation_status.in_(_ATTENTION_OPERATION_STATUSES),
                MediaOperationRecord.is_cleanup_pending.is_(True),
            ),
        )
    elif operation_view_kind == "all":
        operation_filter_predicates = operation_kind_filters
    else:
        raise ValueError("Invalid operation view")

    operation_count_statement = select(func.count()).select_from(MediaOperationRecord)
    matched_operation_count = database_read_session.scalar(operation_count_statement.where(*operation_filter_predicates)) or 0
    if operation_view_kind == "active":
        active_operation_count = matched_operation_count
    else:
        active_operation_count = database_read_session.scalar(operation_count_statement.where(*active_operation_filters)) or 0

    operation_page_statement = select(MediaOperationRecord).where(*operation_filter_predicates)
    if after_operation_cursor is not None:
        cursor_created_at_utc, cursor_operation_id = after_operation_cursor
        operation_page_statement = operation_page_statement.where(
            or_(
                MediaOperationRecord.created_at_utc < cursor_created_at_utc,
                and_(
                    MediaOperationRecord.created_at_utc == cursor_created_at_utc,
                    MediaOperationRecord.media_operation_id < cursor_operation_id,
                ),
            )
        )
    page_operation_records = list(
        database_read_session.scalars(
            operation_page_statement.order_by(
                MediaOperationRecord.created_at_utc.desc(),
                MediaOperationRecord.media_operation_id.desc(),
            ).limit(maximum_item_count + 1)
        )
    )
    next_page_cursor = None
    if len(page_operation_records) > maximum_item_count:
        page_operation_records.pop()
        last_operation_record = page_operation_records[-1]
        next_page_cursor = (
            last_operation_record.created_at_utc,
            last_operation_record.media_operation_id,
        )
    return MediaOperationPage(
        page_item_records=page_operation_records,
        matched_record_count=matched_operation_count,
        next_page_cursor=next_page_cursor,
        active_operation_count=active_operation_count,
    )


def get_first_media_operation_item(database_access_session: Session, media_operation_id: int) -> MediaOperationItemRecord | None:
    """Read the lowest-index checkpoint without loading a continuation page.

    Args:
        database_access_session: Caller-owned session for the operation or its recovery.
        media_operation_id: Operation whose first member carries the file intent.
    """
    return database_access_session.scalar(
        select(MediaOperationItemRecord)
        .where(MediaOperationItemRecord.media_operation_id == media_operation_id)
        .order_by(MediaOperationItemRecord.operation_item_index)
        .limit(1)
    )


def list_media_operation_items(
    database_read_session: Session,
    media_operation_id: int,
    *,
    after_operation_item_index: int | None = None,
    selected_unit_indices: Collection[int] | None = None,
    maximum_item_count: int = _DEFAULT_OPERATION_ITEMS_PER_PAGE,
) -> MediaOperationItemPage:
    """List one operation's work items in item-index order.

    Args:
        database_read_session: Caller-owned database session.
        media_operation_id: Parent media operation identifier.
        after_operation_item_index: Exclusive item-index cursor.
        selected_unit_indices: Optional work-unit indices to include.
        maximum_item_count: Maximum work items returned in one page.

    Returns:
        One ordered work-item page and its continuation cursor.
    """
    item_page_statement = select(MediaOperationItemRecord).where(MediaOperationItemRecord.media_operation_id == media_operation_id)
    if selected_unit_indices is not None:
        if not selected_unit_indices:
            return MediaOperationItemPage(
                page_item_records=[],
                next_page_cursor=None,
            )
        item_page_statement = item_page_statement.where(MediaOperationItemRecord.operation_unit_index.in_(selected_unit_indices))
    if after_operation_item_index is not None:
        item_page_statement = item_page_statement.where(MediaOperationItemRecord.operation_item_index > after_operation_item_index)
    page_item_records = list(
        database_read_session.scalars(
            item_page_statement.order_by(MediaOperationItemRecord.operation_item_index).limit(maximum_item_count + 1)
        )
    )
    next_page_cursor = None
    if len(page_item_records) > maximum_item_count:
        page_item_records.pop()
        next_page_cursor = page_item_records[-1].operation_item_index
    return MediaOperationItemPage(
        page_item_records=page_item_records,
        next_page_cursor=next_page_cursor,
    )


def update_media_operation(
    database_write_session: Session,
    media_operation_id: int,
    operation_field_changes: Mapping[str, object],
) -> MediaOperationRecord | None:
    """Apply writable field changes to one media operation.

    Args:
        database_write_session: Caller-owned write session.
        media_operation_id: Media operation identifier.
        operation_field_changes: Writable business field names and new values.

    Returns:
        Updated operation record, or None when no record exists.
    """
    updated_operation_record = database_write_session.get(MediaOperationRecord, media_operation_id)
    if updated_operation_record is None:
        return None
    unsupported_field_names = operation_field_changes.keys() - _OPERATION_FIELD_COLUMNS.keys()
    if unsupported_field_names:
        raise ValueError(f"Unsupported operation fields: {sorted(unsupported_field_names)}")
    for changed_field_name, changed_field_value in operation_field_changes.items():
        setattr(
            updated_operation_record,
            _OPERATION_FIELD_COLUMNS[changed_field_name],
            changed_field_value,
        )
    return updated_operation_record


def load_operation_checkpoint(
    database_write_session: Session, media_operation_id: int, operation_item_indices: Collection[int]
) -> list[MediaOperationItemRecord]:
    """Keep selected rows resident for all item updates in the current write transaction.

    Args:
        database_write_session: Transaction that will update these rows.
        media_operation_id: Parent import identifier.
        operation_item_indices: Exact work items owned by this batch.
    """
    checkpoint_item_records = list(
        database_write_session.scalars(
            select(MediaOperationItemRecord).where(
                MediaOperationItemRecord.media_operation_id == media_operation_id,
                MediaOperationItemRecord.operation_item_index.in_(operation_item_indices),
            )
        )
    )
    if len(checkpoint_item_records) != len(operation_item_indices):
        raise ValueError("Import checkpoint does not match persisted work items")
    return checkpoint_item_records


def update_media_operation_item(
    database_write_session: Session,
    media_operation_id: int,
    operation_item_index: int,
    operation_item_changes: Mapping[str, object],
) -> MediaOperationItemRecord | None:
    """Apply writable field changes to one media-operation work item.

    Args:
        database_write_session: Caller-owned write session.
        media_operation_id: Parent media operation identifier.
        operation_item_index: Operation-local item index.
        operation_item_changes: Writable business field names and new values.

    Returns:
        Updated work-item record, or None when no record exists.
    """
    updated_item_record = database_write_session.get(MediaOperationItemRecord, (media_operation_id, operation_item_index))
    if updated_item_record is None:
        return None
    unsupported_field_names = operation_item_changes.keys() - _OPERATION_ITEM_FIELD_COLUMNS.keys()
    if unsupported_field_names:
        raise ValueError(f"Unsupported operation item fields: {sorted(unsupported_field_names)}")
    for changed_field_name, changed_field_value in operation_item_changes.items():
        if changed_field_name == "intent" and isinstance(changed_field_value, Mapping) and operation_item_changes.get("stage") != "queued":
            changed_field_value = {
                **(updated_item_record.media_operation_item_intent or {}),
                **changed_field_value,
            }
        setattr(
            updated_item_record,
            _OPERATION_ITEM_FIELD_COLUMNS[changed_field_name],
            changed_field_value,
        )
    return updated_item_record
