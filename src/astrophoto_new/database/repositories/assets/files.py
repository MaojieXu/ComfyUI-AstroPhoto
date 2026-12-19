"""Asset-owned file queries. Files are always scoped through their owner."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...models.assets import Asset, ManagedFile
from .types import AssetFilesPage


def get_file(session: Session, asset_id: int, file_id: int) -> ManagedFile | None:
    return session.scalar(select(ManagedFile).where(ManagedFile.asset_id == asset_id, ManagedFile.id == file_id))


def list_files(
    session: Session,
    asset_id: int,
    *,
    after: int | None = None,
    start_position: int | None = None,
    limit: int = 50,
) -> AssetFilesPage | None:
    """Return one owner's file page and version from the same read snapshot.

    `start_position` supports searching into a sparse sequence. It is inclusive,
    and intentionally leaves the full file count and exclusion count unchanged.
    """
    if after is not None and start_position is not None:
        raise ValueError("after and start_position are mutually exclusive")

    row_version = session.scalar(select(Asset.row_version).where(Asset.id == asset_id))
    if row_version is None:
        return None

    base = select(ManagedFile).where(ManagedFile.asset_id == asset_id)
    total = session.scalar(select(func.count()).select_from(ManagedFile).where(ManagedFile.asset_id == asset_id)) or 0
    excluded_count = (
        session.scalar(
            select(func.count()).select_from(ManagedFile).where(ManagedFile.asset_id == asset_id, ManagedFile.excluded.is_(True))
        )
        or 0
    )
    if after is not None:
        base = base.where(ManagedFile.position > after)
    elif start_position is not None:
        base = base.where(ManagedFile.position >= start_position)

    items = list(session.scalars(base.order_by(ManagedFile.position, ManagedFile.id).limit(limit + 1)))
    next_key = None
    if len(items) > limit:
        items.pop()
        next_key = items[-1].position
    return AssetFilesPage(asset_id, row_version, items, total, excluded_count, next_key)
