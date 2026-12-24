"""Match an Asset to outstanding work, independently of operation list pagination."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ...database.models.media_operations import MediaOperationItemRecord, MediaOperationRecord


def is_asset_operation_active(
    database_read_session: Session,
    target_asset_id: int,
    *,
    ignored_operation_id: int | None = None,
) -> bool:
    """Report whether outstanding work still references one asset.

    Args:
        database_read_session: Transaction session whose operation rows are inspected.
        target_asset_id: Asset identifier whose active work is queried.
        ignored_operation_id: Optional operation omitted from the result.

    Returns:
        Whether an uncompleted, cleanup-pending, or unconfirmed operation remains.
    """
    operation_item_model = MediaOperationItemRecord
    has_referenced_operation = (
        select(operation_item_model.media_operation_id)
        .where(
            operation_item_model.media_operation_id == MediaOperationRecord.media_operation_id,
            or_(
                operation_item_model.media_asset_id == target_asset_id,
                operation_item_model.media_operation_item_intent["source_asset_id"].as_integer() == target_asset_id,
            ),
        )
        .exists()
    )
    candidate_operation_query = select(MediaOperationRecord.media_operation_id).where(
        or_(MediaOperationRecord.target_asset_id == target_asset_id, has_referenced_operation),
        or_(
            MediaOperationRecord.is_cleanup_pending & (MediaOperationRecord.media_operation_kind != "export"),
            MediaOperationRecord.media_operation_status.in_(("queued", "running")),
            (MediaOperationRecord.media_operation_status == "unconfirmed") & (MediaOperationRecord.media_operation_kind != "export"),
        ),
    )
    if ignored_operation_id is not None:
        candidate_operation_query = candidate_operation_query.where(MediaOperationRecord.media_operation_id != ignored_operation_id)
    return database_read_session.scalar(candidate_operation_query.limit(1)) is not None
