"""Asset-owned file queries scoped through their owning asset."""

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from ...models.assets import ManagedFileRecord, MediaAssetRecord
from .projections import AssetFilesPage


def build_file_count_columns() -> tuple[ColumnElement[int], ColumnElement[int]]:
    """Build exact and excluded managed-file count aggregates.

    Returns:
        SQL aggregate expressions for registered and excluded file counts.
    """
    return (
        func.count(ManagedFileRecord.managed_file_id).label("registered_file_count"),
        func.count(ManagedFileRecord.managed_file_id).filter(ManagedFileRecord.is_file_excluded.is_(True)).label("excluded_file_count"),
    )


def build_file_size_column() -> ColumnElement[int]:
    """Build the shared managed-file byte-sum aggregate.

    Returns:
        SQL aggregate expression for total registered file bytes.
    """
    return func.coalesce(func.sum(ManagedFileRecord.managed_file_size_bytes), 0).label("registered_size_bytes")


def build_file_total_columns() -> tuple[ColumnElement[int], ...]:
    """Build the shared managed-file counts, byte total and format aggregate.

    Returns:
        SQL aggregate expressions in count, exclusion, size and format order.
    """
    return (
        *build_file_count_columns(),
        build_file_size_column(),
        func.min(ManagedFileRecord.managed_file_format).label("minimum_file_format"),
    )


def get_asset_file(database_read_session: Session, asset_record_id: int, file_record_id: int) -> ManagedFileRecord | None:
    """Return one managed file scoped to its owning asset."""
    return database_read_session.scalar(
        select(ManagedFileRecord).where(
            ManagedFileRecord.media_asset_id == asset_record_id,
            ManagedFileRecord.managed_file_id == file_record_id,
        )
    )


def load_asset_file_totals(database_read_session: Session, asset_record_id: int) -> tuple[int, int, int, bool]:
    """Read aggregate managed-file facts for one asset.

    Args:
        database_read_session: Caller-owned database session.
        asset_record_id: Positive asset identifier.

    Returns:
        File count, excluded count, total bytes and matrix-format flag.
    """
    file_total_statement = select(*build_file_total_columns()).where(ManagedFileRecord.media_asset_id == asset_record_id)
    registered_file_count, excluded_file_count, registered_size_bytes, minimum_file_format = database_read_session.execute(
        file_total_statement
    ).one()
    return (
        int(registered_file_count),
        int(excluded_file_count),
        int(registered_size_bytes),
        minimum_file_format == "npy",
    )


def list_asset_files(
    database_read_session: Session,
    selected_asset_record: MediaAssetRecord,
    *,
    after_file_position: int | None = None,
    starting_file_position: int | None = None,
    maximum_item_count: int = 50,
) -> AssetFilesPage:
    """Return one owner's file page and version from the same read snapshot.

    `starting_file_position` is inclusive and supports searching into a sparse
    sequence without changing the whole-asset file and exclusion counts.

    Args:
        database_read_session: Caller-owned database session.
        selected_asset_record: Asset whose managed files are listed.
        after_file_position: Exclusive lower bound on sparse file positions.
        starting_file_position: Inclusive lower bound on sparse file positions.
        maximum_item_count: Maximum files returned in one page.

    Returns:
        One owned-file page with asset version and whole-asset counts.
    """
    file_page_statement = select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == selected_asset_record.media_asset_id)
    file_count_statement = select(*build_file_count_columns()).where(
        ManagedFileRecord.media_asset_id == selected_asset_record.media_asset_id
    )
    registered_file_count, excluded_file_count = database_read_session.execute(file_count_statement).one()
    if after_file_position is not None:
        file_page_statement = file_page_statement.where(ManagedFileRecord.managed_file_position > after_file_position)
    elif starting_file_position is not None:
        file_page_statement = file_page_statement.where(ManagedFileRecord.managed_file_position >= starting_file_position)

    page_file_records = list(
        database_read_session.scalars(
            file_page_statement.order_by(ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id).limit(
                maximum_item_count + 1
            )
        )
    )
    next_page_cursor = None
    if len(page_file_records) > maximum_item_count:
        page_file_records.pop()
        next_page_cursor = page_file_records[-1].managed_file_position
    return AssetFilesPage(
        page_item_records=page_file_records,
        matched_record_count=int(registered_file_count),
        next_page_cursor=next_page_cursor,
        asset_record_id=selected_asset_record.media_asset_id,
        asset_row_version=selected_asset_record.asset_row_version,
        excluded_file_count=int(excluded_file_count),
    )


def load_node_file_members(
    database_read_session: Session,
    asset_record_ids: set[int],
    file_record_ids: set[int],
) -> dict[int, tuple[MediaAssetRecord, ManagedFileRecord]]:
    """Load ordered node members from the requested asset and file identities.

    Args:
        database_read_session: Caller-owned database session.
        asset_record_ids: Asset identifiers accepted by the node source.
        file_record_ids: Managed-file identifiers accepted by the node source.

    Returns:
        Asset and file pairs keyed by managed-file identifier.
    """
    if not asset_record_ids or not file_record_ids:
        return {}
    member_query_statement = (
        select(MediaAssetRecord, ManagedFileRecord)
        .join(ManagedFileRecord, ManagedFileRecord.media_asset_id == MediaAssetRecord.media_asset_id)
        .where(
            MediaAssetRecord.media_asset_id.in_(asset_record_ids),
            ManagedFileRecord.managed_file_id.in_(file_record_ids),
        )
    )
    return {
        selected_file_record.managed_file_id: (selected_asset_record, selected_file_record)
        for selected_asset_record, selected_file_record in database_read_session.execute(member_query_statement)
    }
