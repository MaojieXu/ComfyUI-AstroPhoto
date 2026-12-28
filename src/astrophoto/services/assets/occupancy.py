"""Match an asset to outstanding work independently of operation list pagination."""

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
        Whether queued or running work references the asset, or a non-export
        operation still needs cleanup or confirmation.
    """
    asset_item_reference_exists = (
        select(MediaOperationItemRecord.media_operation_id)
        .where(
            MediaOperationItemRecord.media_operation_id == MediaOperationRecord.media_operation_id,
            or_(
                MediaOperationItemRecord.media_asset_id == target_asset_id,
                MediaOperationItemRecord.media_operation_item_intent["source_asset_id"].as_integer() == target_asset_id,
            ),
        )
        .exists()
    )
    candidate_operation_query = select(MediaOperationRecord.media_operation_id).where(
        or_(MediaOperationRecord.target_asset_id == target_asset_id, asset_item_reference_exists),
        or_(
            MediaOperationRecord.media_operation_status.in_(("queued", "running", "paused")),
            (MediaOperationRecord.media_operation_kind != "export")
            & or_(MediaOperationRecord.is_cleanup_pending, MediaOperationRecord.media_operation_status == "unconfirmed"),
        ),
    )
    if ignored_operation_id is not None:
        candidate_operation_query = candidate_operation_query.where(MediaOperationRecord.media_operation_id != ignored_operation_id)
    return database_read_session.scalar(candidate_operation_query.limit(1)) is not None
