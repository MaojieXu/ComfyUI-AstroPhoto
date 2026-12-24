"""Direct provenance and current downstream result queries."""

from collections.abc import Sequence

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ...models.assets import AssetSourceRecord, MediaAssetRecord
from ..pagination import RepositoryPageResult
from .projections import AssetSourceInput


def list_asset_sources(
    database_read_session: Session,
    asset_record_id: int,
    *,
    after_source_position: int | None = None,
    maximum_item_count: int = 50,
) -> RepositoryPageResult[AssetSourceRecord, int]:
    """List direct ordered provenance sources for one result asset.

    Args:
        database_read_session: Caller-owned database session.
        asset_record_id: Result asset whose sources are listed.
        after_source_position: Exclusive provenance position cursor.
        maximum_item_count: Maximum source rows returned in one page.

    Returns:
        Full source count together with one position-ordered page.
    """
    is_asset_source_match = AssetSourceRecord.result_asset_id == asset_record_id
    matched_source_count = (
        database_read_session.scalar(select(func.count()).select_from(AssetSourceRecord).where(is_asset_source_match)) or 0
    )
    source_page_statement = select(AssetSourceRecord).where(is_asset_source_match)
    if after_source_position is not None:
        source_page_statement = source_page_statement.where(AssetSourceRecord.asset_source_position > after_source_position)
    page_source_records = list(
        database_read_session.scalars(source_page_statement.order_by(AssetSourceRecord.asset_source_position).limit(maximum_item_count + 1))
    )
    next_page_cursor = None
    if len(page_source_records) > maximum_item_count:
        page_source_records.pop()
        next_page_cursor = page_source_records[-1].asset_source_position
    return RepositoryPageResult(
        page_item_records=page_source_records,
        matched_record_count=matched_source_count,
        next_page_cursor=next_page_cursor,
    )


def list_asset_references(
    database_read_session: Session,
    asset_record_id: int,
    asset_relation_kind: str,
    *,
    after_asset_id: int | None = None,
    maximum_item_count: int = 50,
) -> RepositoryPageResult[MediaAssetRecord, int] | None:
    """List direct derived-result references without treating unsupported relations as empty.

    Args:
        database_read_session: Caller-owned database session.
        asset_record_id: Source asset whose references are listed.
        asset_relation_kind: Requested relationship kind.
        after_asset_id: Exclusive result asset identifier cursor.
        maximum_item_count: Maximum result assets returned in one page.

    Returns:
        One reference page, or None for an unsupported relationship kind.
    """
    if asset_relation_kind != "derived_result":
        return None
    reference_asset_ids = select(AssetSourceRecord.result_asset_id).where(AssetSourceRecord.source_asset_id == asset_record_id)
    matched_reference_count = (
        database_read_session.scalar(
            select(func.count(func.distinct(AssetSourceRecord.result_asset_id))).where(AssetSourceRecord.source_asset_id == asset_record_id)
        )
        or 0
    )
    reference_page_statement = select(MediaAssetRecord).where(MediaAssetRecord.media_asset_id.in_(reference_asset_ids))
    if after_asset_id is not None:
        reference_page_statement = reference_page_statement.where(MediaAssetRecord.media_asset_id > after_asset_id)
    page_reference_records = list(
        database_read_session.scalars(reference_page_statement.order_by(MediaAssetRecord.media_asset_id).limit(maximum_item_count + 1))
    )
    next_page_cursor = None
    if len(page_reference_records) > maximum_item_count:
        page_reference_records.pop()
        next_page_cursor = page_reference_records[-1].media_asset_id
    return RepositoryPageResult(
        page_item_records=page_reference_records,
        matched_record_count=matched_reference_count,
        next_page_cursor=next_page_cursor,
    )


def append_asset_sources(
    database_write_session: Session,
    result_asset_id: int,
    source_input_records: Sequence[AssetSourceInput],
) -> list[AssetSourceRecord]:
    """Append ordered provenance inputs after the current maximum position.

    Args:
        database_write_session: Caller-owned write session.
        result_asset_id: Result asset receiving provenance rows.
        source_input_records: Ordered source inputs to append.

    Returns:
        Newly inserted provenance rows in input order.
    """
    if not source_input_records:
        return []
    last_source_position = database_write_session.scalar(
        select(func.max(AssetSourceRecord.asset_source_position)).where(AssetSourceRecord.result_asset_id == result_asset_id)
    )
    starting_source_position = last_source_position + 1 if last_source_position is not None else 0
    created_source_records = [
        AssetSourceRecord(
            result_asset_id=result_asset_id,
            asset_source_position=starting_source_position + source_offset_index,
            source_asset_id=source_input_record.source_asset_id,
            asset_source_summary=source_input_record.source_summary_payload,
            source_file_id=source_input_record.source_file_id,
            asset_source_frame_index=source_input_record.source_frame_index,
            source_offset_seconds=source_input_record.time_offset_seconds,
            asset_source_workflow_ref=source_input_record.workflow_reference_key,
            asset_source_external_reference=source_input_record.external_reference_text,
            is_source_deleted=False,
        )
        for source_offset_index, source_input_record in enumerate(source_input_records)
    ]
    database_write_session.add_all(created_source_records)
    database_write_session.flush()
    return created_source_records


def mark_source_deleted(
    database_write_session: Session,
    source_asset_id: int,
    source_file_id: int | None = None,
) -> int:
    """Mark matching provenance sources as deleted.

    Args:
        database_write_session: Caller-owned write session.
        source_asset_id: Source asset identifier to mark.
        source_file_id: Optional source file identifier to narrow the update.

    Returns:
        Number of provenance rows changed by the update.
    """
    source_deletion_statement = update(AssetSourceRecord).where(
        AssetSourceRecord.source_asset_id == source_asset_id,
        AssetSourceRecord.is_source_deleted.is_(False),
    )
    if source_file_id is not None:
        source_deletion_statement = source_deletion_statement.where(AssetSourceRecord.source_file_id == source_file_id)
    source_update_result = database_write_session.execute(source_deletion_statement.values(is_source_deleted=True))
    return source_update_result.rowcount or 0
