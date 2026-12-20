"""Asset-owned file queries. Files are always scoped through their owner."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...models.assets import Asset, ManagedFile
from .types import AssetFilesPage


def get_file(session: Session, asset_id: int, file_id: int) -> ManagedFile | None:
    return session.scalar(select(ManagedFile).where(ManagedFile.asset_id == asset_id, ManagedFile.id == file_id))


def _file_counts(asset_id: int):
    return select(func.count(), func.count().filter(ManagedFile.excluded.is_(True))).where(ManagedFile.asset_id == asset_id)


def file_totals(session: Session, asset_id: int) -> tuple[int, int, int]:
    statement = _file_counts(asset_id).add_columns(func.coalesce(func.sum(ManagedFile.size_bytes), 0))
    total, excluded, size = session.execute(statement).one()
    return total, excluded, size


def list_files(
    session: Session,
    asset: Asset,
    *,
    after: int | None = None,
    start_position: int | None = None,
    limit: int = 50,
) -> AssetFilesPage:
    """Return one owner's file page and version from the same read snapshot.

    `start_position` supports searching into a sparse sequence. It is inclusive,
    and intentionally leaves the full file count and exclusion count unchanged.
    """
    base = select(ManagedFile).where(ManagedFile.asset_id == asset.id)
    total, excluded_count = session.execute(_file_counts(asset.id)).one()
    if after is not None:
        base = base.where(ManagedFile.position > after)
    elif start_position is not None:
        base = base.where(ManagedFile.position >= start_position)

    items = list(session.scalars(base.order_by(ManagedFile.position, ManagedFile.id).limit(limit + 1)))
    next_key = None
    if len(items) > limit:
        items.pop()
        next_key = items[-1].position
    return AssetFilesPage(asset.id, asset.row_version, items, total, excluded_count, next_key)
