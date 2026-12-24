"""Match an Asset to outstanding work, independently of operation list pagination."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ...database.models.media_operations import MediaOperationItemRecord, MediaOperationRecord


def asset_has_active_operations(session: Session, asset_id: int, *, exclude_operation_id: int | None = None) -> bool:
    item = MediaOperationItemRecord
    referenced = (
        select(item.media_operation_id)
        .where(
            item.media_operation_id == MediaOperationRecord.media_operation_id,
            or_(item.media_asset_id == asset_id, item.media_operation_item_intent["source_asset_id"].as_integer() == asset_id),
        )
        .exists()
    )
    candidates = select(MediaOperationRecord.media_operation_id).where(
        or_(MediaOperationRecord.target_asset_id == asset_id, referenced),
        or_(
            MediaOperationRecord.is_cleanup_pending & (MediaOperationRecord.media_operation_kind != "export"),
            MediaOperationRecord.media_operation_status.in_(("queued", "running")),
            (MediaOperationRecord.media_operation_status == "unconfirmed") & (MediaOperationRecord.media_operation_kind != "export"),
        ),
    )
    if exclude_operation_id is not None:
        candidates = candidates.where(MediaOperationRecord.media_operation_id != exclude_operation_id)
    return session.scalar(candidates.limit(1)) is not None
