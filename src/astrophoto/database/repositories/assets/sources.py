"""Direct provenance and current downstream result queries."""

from collections.abc import Sequence

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ...models.assets import Asset, AssetSource
from .types import AssetPageResult, AssetSourceInput, AssetSourcesPage


def list_sources(session: Session, asset_id: int, *, after: int | None = None, limit: int = 50) -> AssetSourcesPage:
    base = select(AssetSource).where(AssetSource.result_asset_id == asset_id)
    total = session.scalar(select(func.count()).select_from(AssetSource).where(AssetSource.result_asset_id == asset_id)) or 0
    if after is not None:
        base = base.where(AssetSource.position > after)
    items = list(session.scalars(base.order_by(AssetSource.position).limit(limit + 1)))
    next_key = None
    if len(items) > limit:
        items.pop()
        next_key = items[-1].position
    return AssetSourcesPage(items, total, next_key)


def list_references(
    session: Session,
    asset_id: int,
    relation: str,
    *,
    after: int | None = None,
    limit: int = 50,
) -> AssetPageResult[Asset, int] | None:
    """List direct derived-result references; unsupported relations are not reported as empty."""
    if relation != "derived_result":
        return None
    references = select(AssetSource.result_asset_id).where(AssetSource.source_asset_id == asset_id).distinct().subquery()
    total = session.scalar(select(func.count()).select_from(references)) or 0
    statement = select(Asset).join(references, references.c.result_asset_id == Asset.id)
    if after is not None:
        statement = statement.where(Asset.id > after)
    items = list(session.scalars(statement.order_by(Asset.id).limit(limit + 1)))
    next_key = None
    if len(items) > limit:
        items.pop()
        next_key = items[-1].id
    return AssetPageResult(items, total, next_key)


def append_sources(session: Session, result_id: int, inputs: Sequence[AssetSourceInput]) -> list[AssetSource]:
    if not inputs:
        return []
    last_position = session.scalar(select(func.max(AssetSource.position)).where(AssetSource.result_asset_id == result_id))
    position = (last_position + 1) if last_position is not None else 0
    rows = [
        AssetSource(
            result_asset_id=result_id,
            position=position + offset,
            source_asset_id=item.source_asset_id,
            source_summary=item.source_summary,
            source_file_id=item.source_file_id,
            frame_index=item.frame_index,
            time_offset_s=item.time_offset_s,
            workflow_ref=item.workflow_ref,
            external_reference=item.external_reference,
            source_deleted=False,
        )
        for offset, item in enumerate(inputs)
    ]
    session.add_all(rows)
    session.flush()
    return rows


def mark_source_deleted(session: Session, asset_id: int, file_id: int | None = None) -> int:
    statement = update(AssetSource).where(AssetSource.source_asset_id == asset_id, AssetSource.source_deleted.is_(False))
    if file_id is not None:
        statement = statement.where(AssetSource.source_file_id == file_id)
    result = session.execute(statement.values(source_deleted=True))
    return result.rowcount or 0
