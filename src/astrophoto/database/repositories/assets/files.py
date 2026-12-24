"""Asset-owned file queries. Files are always scoped through their owner."""

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from ...models.assets import Asset, ManagedFile
from .types import AssetFilesPage


def get_file(session: Session, asset_id: int, file_id: int) -> ManagedFile | None:
    return session.scalar(select(ManagedFile).where(ManagedFile.asset_id == asset_id, ManagedFile.id == file_id))


def _file_counts() -> tuple[ColumnElement[int], ColumnElement[int]]:
    return func.count(), func.count().filter(ManagedFile.excluded.is_(True))


def file_totals(session: Session, asset_id: int) -> tuple[int, int, int, bool]:
    """Return file counts and byte totals for the selected scope."""
    statement = select(*_file_counts(), func.coalesce(func.sum(ManagedFile.size_bytes), 0), func.min(ManagedFile.file_format)).where(
        ManagedFile.asset_id == asset_id
    )
    total, excluded, size, fmt = session.execute(statement).one()
    return total, excluded, int(size), fmt == "npy"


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
    total, excluded_count = session.execute(select(*_file_counts()).where(ManagedFile.asset_id == asset.id)).one()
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


def node_members(session: Session, asset_ids: set[int], file_ids: set[int]) -> dict[int, tuple[Asset, ManagedFile]]:
    statement = (
        select(Asset, ManagedFile)
        .join(ManagedFile, ManagedFile.asset_id == Asset.id)
        .where(Asset.id.in_(asset_ids), ManagedFile.id.in_(file_ids))
    )
    return {row.id: (asset, row) for asset, row in session.execute(statement)}
