"""Match an Asset to outstanding work, independently of operation list pagination."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ...database.models.media_operations import AssetOperation, AssetOperationItem


def asset_has_active_operations(session: Session, asset_id: int, *, exclude_operation_id: int | None = None) -> bool:
    item = AssetOperationItem
    referenced = (
        select(item.operation_id)
        .where(
            item.operation_id == AssetOperation.id,
            or_(item.asset_id == asset_id, item.intent["source_asset_id"].as_integer() == asset_id),
        )
        .exists()
    )
    candidates = select(AssetOperation.id).where(
        or_(AssetOperation.target_asset_id == asset_id, referenced),
        or_(
            AssetOperation.cleanup_pending & (AssetOperation.kind != "export"),
            AssetOperation.status.in_(("queued", "running")),
            (AssetOperation.status == "unconfirmed") & (AssetOperation.kind != "export"),
        ),
    )
    if exclude_operation_id is not None:
        candidates = candidates.where(AssetOperation.id != exclude_operation_id)
    return session.scalar(candidates.limit(1)) is not None
