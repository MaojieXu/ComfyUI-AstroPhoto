"""Asset searches and inventory aggregates using shared predicates."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pydantic import MISSING
from sqlalchemy import ColumnElement, Select, and_, case, func, literal, or_, select
from sqlalchemy.orm import Session

from ....core.constants import DEFAULT_PAGE_ITEM_COUNT
from ....domain.assets import AssetMediaType, calculate_sequence_exposure
from ....schemas.assets import AssetFilterInput, AssetSortFieldName, AssetStatisticsGroupKind
from ....schemas.schema_models import SortDirectionValue
from ...models.assets import ManagedFileRecord, MediaAssetRecord
from ..pagination import RepositoryPageResult
from .files import build_file_count_columns, build_file_size_column, build_file_total_columns
from .projections import (
    AssetFileMatchRecord,
    AssetListItem,
    AssetPageKey,
    AssetStatisticsRecord,
)


@dataclass(frozen=True, slots=True)
class AssetFileCountRecord:
    """Hold one asset's aggregated managed-file facts."""

    registered_file_count: int
    excluded_file_count: int
    registered_size_bytes: int
    has_matrix_format: bool = False


def read_registered_size_bytes(database_read_session: Session) -> int:
    """Return the total registered file size as a Python integer.

    Args:
        database_read_session: Caller-owned database session.

    Returns:
        Sum of registered managed-file sizes in bytes.
    """
    return int(database_read_session.scalar(select(func.sum(ManagedFileRecord.managed_file_size_bytes))) or 0)


def _build_file_match_predicate(folded_search_text: str) -> ColumnElement[bool]:
    """Build a literal file-search predicate for managed filenames.

    Args:
        folded_search_text: Case-folded literal search text.

    Returns:
        SQL predicate matching original or stored managed filenames.
    """
    return or_(
        func.strpos(
            func.casefold(ManagedFileRecord.managed_file_original_filename.collate("pg_unicode_fast")),
            folded_search_text,
        )
        > 0,
        func.strpos(
            func.casefold(ManagedFileRecord.managed_file_stored_filename.collate("pg_unicode_fast")),
            folded_search_text,
        )
        > 0,
    )


def _build_asset_filter_statement(asset_filter_criteria: AssetFilterInput) -> Select[tuple[MediaAssetRecord]]:
    """Apply shared asset predicates to pages, categories and statistics.

    Args:
        asset_filter_criteria: Normalized asset filter values.

    Returns:
        Asset select statement with the shared filters applied.
    """
    asset_filter_statement = select(MediaAssetRecord)
    if asset_filter_criteria.asset_identifier_values is not MISSING:
        asset_filter_statement = asset_filter_statement.where(
            MediaAssetRecord.media_asset_id.in_(asset_filter_criteria.asset_identifier_values)
        )
    for filter_field_name, asset_model_column in (
        ("media_type_values", MediaAssetRecord.asset_media_type),
        ("frame_type_values", MediaAssetRecord.asset_frame_type),
        ("asset_role_values", MediaAssetRecord.media_asset_role),
    ):
        selected_filter_values = getattr(asset_filter_criteria, filter_field_name)
        if selected_filter_values is not MISSING:
            asset_filter_statement = asset_filter_statement.where(asset_model_column.in_(selected_filter_values))

    if asset_filter_criteria.asset_origin_kind is not MISSING:
        asset_filter_statement = asset_filter_statement.where(
            MediaAssetRecord.media_asset_origin == asset_filter_criteria.asset_origin_kind
        )

    if asset_filter_criteria.calibration_state_values is not MISSING:
        selected_calibration_states = set(asset_filter_criteria.calibration_state_values)
        calibration_state_predicates = []
        if "calibrated" in selected_calibration_states:
            calibration_state_predicates.append(MediaAssetRecord.is_asset_calibrated.is_(True))
        if "uncalibrated" in selected_calibration_states:
            calibration_state_predicates.append(MediaAssetRecord.is_asset_calibrated.is_(False))
        if "undeclared" in selected_calibration_states:
            calibration_state_predicates.append(MediaAssetRecord.is_asset_calibrated.is_(None))
        asset_filter_statement = asset_filter_statement.where(or_(*calibration_state_predicates))

    for filter_field_name, asset_model_column in (
        ("exposure_duration_seconds", MediaAssetRecord.asset_exposure_seconds),
        ("sensor_gain_value", MediaAssetRecord.media_asset_gain),
        ("sensor_temperature_celsius", MediaAssetRecord.sensor_temperature_celsius),
        ("pixel_binning_factor", MediaAssetRecord.sensor_binning_factor),
        ("camera_profile_identifier", MediaAssetRecord.media_asset_camera_id),
        ("primary_optics_id", MediaAssetRecord.primary_optics_id),
        ("equipment_setup_id", MediaAssetRecord.equipment_setup_id),
    ):
        selected_field_value = getattr(asset_filter_criteria, filter_field_name)
        if selected_field_value is not MISSING:
            asset_filter_statement = asset_filter_statement.where(asset_model_column == selected_field_value)

    if asset_filter_criteria.filter_profile_identifiers is not MISSING:
        asset_filter_statement = asset_filter_statement.where(
            MediaAssetRecord.media_asset_filter_id.in_(asset_filter_criteria.filter_profile_identifiers)
        )

    if asset_filter_criteria.captured_from_timestamp is not MISSING:
        asset_filter_statement = asset_filter_statement.where(
            MediaAssetRecord.captured_at_utc >= asset_filter_criteria.captured_from_timestamp
        )
    if asset_filter_criteria.captured_before_timestamp is not MISSING:
        asset_filter_statement = asset_filter_statement.where(
            MediaAssetRecord.captured_at_utc < asset_filter_criteria.captured_before_timestamp
        )

    if asset_filter_criteria.search_query_text:
        folded_search_text = asset_filter_criteria.search_query_text.casefold()
        has_matching_file = (
            select(ManagedFileRecord.managed_file_id)
            .where(
                ManagedFileRecord.media_asset_id == MediaAssetRecord.media_asset_id,
                _build_file_match_predicate(folded_search_text),
            )
            .exists()
        )
        asset_filter_statement = asset_filter_statement.where(
            or_(
                func.strpos(MediaAssetRecord.asset_name_key, folded_search_text) > 0,
                func.strpos(
                    func.casefold(func.coalesce(MediaAssetRecord.media_asset_target, "").collate("pg_unicode_fast")),
                    folded_search_text,
                )
                > 0,
                has_matching_file,
            )
        )
    return asset_filter_statement


_NUMERIC_ASSET_SORT_FIELDS = ("exposure_s", "gain", "temperature_c")
_NULLABLE_ASSET_SORT_FIELDS = ("captured", *_NUMERIC_ASSET_SORT_FIELDS)


def _resolve_asset_sort_column(asset_sort_field: AssetSortFieldName):
    """Resolve the model column used by one asset sort option."""
    return {
        "name": MediaAssetRecord.asset_name_key,
        "captured": MediaAssetRecord.captured_at_utc,
        "created": MediaAssetRecord.created_at_utc,
        "updated": MediaAssetRecord.updated_at_utc,
        "exposure_s": MediaAssetRecord.asset_exposure_seconds,
        "gain": MediaAssetRecord.media_asset_gain,
        "temperature_c": MediaAssetRecord.sensor_temperature_celsius,
    }[asset_sort_field]


def _build_asset_cursor_clause(
    asset_sort_field: AssetSortFieldName,
    asset_sort_direction: SortDirectionValue,
    asset_page_key: AssetPageKey,
) -> ColumnElement[bool]:
    """Build the keyset continuation predicate for one asset page.

    Args:
        asset_sort_field: Selected asset sort field.
        asset_sort_direction: Selected ascending or descending direction.
        asset_page_key: Last returned sort value and asset identifier.

    Returns:
        SQL predicate selecting records after the supplied page key.
    """
    sort_model_column = _resolve_asset_sort_column(asset_sort_field)
    asset_identifier_comparison = (
        MediaAssetRecord.media_asset_id > asset_page_key.asset_record_id
        if asset_sort_direction == "asc"
        else MediaAssetRecord.media_asset_id < asset_page_key.asset_record_id
    )
    if asset_page_key.asset_sort_value is None:
        return and_(sort_model_column.is_(None), asset_identifier_comparison)
    sort_python_value = (
        float(asset_page_key.asset_sort_value) if asset_sort_field in _NUMERIC_ASSET_SORT_FIELDS else asset_page_key.asset_sort_value
    )
    sort_value_comparison = (
        sort_model_column > sort_python_value if asset_sort_direction == "asc" else sort_model_column < sort_python_value
    )
    later_row_clause = or_(
        sort_value_comparison,
        and_(
            sort_model_column == sort_python_value,
            asset_identifier_comparison,
        ),
    )
    return or_(sort_model_column.is_(None), later_row_clause) if asset_sort_field in _NULLABLE_ASSET_SORT_FIELDS else later_row_clause


def _apply_asset_sort_order(
    filtered_asset_statement: Select[tuple[MediaAssetRecord]],
    asset_sort_field: AssetSortFieldName,
    asset_sort_direction: SortDirectionValue,
) -> Select[tuple[MediaAssetRecord]]:
    """Apply deterministic ordering to an asset select statement.

    Args:
        filtered_asset_statement: Asset statement to order.
        asset_sort_field: Selected asset sort field.
        asset_sort_direction: Selected ascending or descending direction.

    Returns:
        Ordered asset statement with nullable values placed last.
    """
    sort_model_column = _resolve_asset_sort_column(asset_sort_field)
    primary_sort_order = sort_model_column.asc() if asset_sort_direction == "asc" else sort_model_column.desc()
    identifier_sort_order = (
        MediaAssetRecord.media_asset_id.asc() if asset_sort_direction == "asc" else MediaAssetRecord.media_asset_id.desc()
    )
    if asset_sort_field in _NULLABLE_ASSET_SORT_FIELDS:
        return filtered_asset_statement.order_by(
            case((sort_model_column.is_(None), 1), else_=0).asc(),
            primary_sort_order,
            identifier_sort_order,
        )
    return filtered_asset_statement.order_by(primary_sort_order, identifier_sort_order)


def _load_asset_file_counts(
    database_read_session: Session,
    asset_record_ids: Sequence[int],
) -> dict[int, AssetFileCountRecord]:
    """Aggregate managed-file facts for the requested assets.

    Args:
        database_read_session: Caller-owned database session.
        asset_record_ids: Asset identifiers whose files are aggregated.

    Returns:
        File count records keyed by asset identifier.
    """
    if not asset_record_ids:
        return {}
    file_count_statement = (
        select(ManagedFileRecord.media_asset_id, *build_file_total_columns())
        .where(ManagedFileRecord.media_asset_id.in_(asset_record_ids))
        .group_by(ManagedFileRecord.media_asset_id)
    )
    return {
        selected_asset_id: AssetFileCountRecord(
            registered_file_count=int(registered_file_count),
            excluded_file_count=int(excluded_file_count),
            registered_size_bytes=int(registered_size_bytes),
            has_matrix_format=minimum_file_format == "zarr",
        )
        for (
            selected_asset_id,
            registered_file_count,
            excluded_file_count,
            registered_size_bytes,
            minimum_file_format,
        ) in database_read_session.execute(file_count_statement)
    }


def _load_asset_file_matches(
    database_read_session: Session,
    asset_record_ids: Sequence[int],
    file_search_text: str,
) -> dict[int, AssetFileMatchRecord]:
    """Load the first matching managed file for each requested asset.

    Args:
        database_read_session: Caller-owned database session.
        asset_record_ids: Asset identifiers whose files are matched.
        file_search_text: Literal filename search text.

    Returns:
        Matched file records keyed by asset identifier.
    """
    if not asset_record_ids or not file_search_text:
        return {}
    ranked_file_statement = (
        select(
            ManagedFileRecord.media_asset_id.label("asset_id"),
            ManagedFileRecord.managed_file_id.label("file_id"),
            ManagedFileRecord.managed_file_position.label("position"),
            ManagedFileRecord.managed_file_original_filename.label("name"),
            ManagedFileRecord.managed_file_stored_filename.label("stored_filename"),
            func.row_number()
            .over(
                partition_by=ManagedFileRecord.media_asset_id,
                order_by=(ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id),
            )
            .label("file_rank"),
        )
        .where(
            ManagedFileRecord.media_asset_id.in_(asset_record_ids),
            _build_file_match_predicate(file_search_text.casefold()),
        )
        .subquery()
    )
    file_match_statement = select(ranked_file_statement).where(ranked_file_statement.c.file_rank == 1)
    return {
        matched_file_row.asset_id: AssetFileMatchRecord(
            file_record_id=matched_file_row.file_id,
            file_position_index=matched_file_row.position,
            original_file_name=matched_file_row.name,
            stored_file_name=matched_file_row.stored_filename,
        )
        for matched_file_row in database_read_session.execute(file_match_statement)
    }


def get_asset_record(database_read_session: Session, asset_record_id: int) -> MediaAssetRecord | None:
    """Return one asset by its positive record identifier."""
    return database_read_session.get(MediaAssetRecord, asset_record_id)


def get_matching_asset_count(database_read_session: Session, asset_match_predicate: ColumnElement[bool]) -> int:
    """Count matching asset rows before any ID cursor or page limit is applied.

    Args:
        database_read_session: Caller-owned session for the count.
        asset_match_predicate: Filter on the asset table without joins.
    """
    return database_read_session.scalar(select(func.count()).select_from(MediaAssetRecord).where(asset_match_predicate)) or 0


def load_asset_id_page(
    database_read_session: Session,
    asset_match_predicate: ColumnElement[bool],
    *,
    matched_asset_count: int,
    maximum_item_count: int,
    after_asset_id: int | None = None,
) -> RepositoryPageResult[MediaAssetRecord, int]:
    """Read matching assets in ascending ID order without narrowing the full count.

    Args:
        database_read_session: Session that produced the count.
        asset_match_predicate: Membership condition before pagination.
        matched_asset_count: Distinct assets across all pages.
        maximum_item_count: Maximum records to return.
        after_asset_id: Exclusive cursor from the previous page.
    """
    asset_page_statement = select(MediaAssetRecord).where(asset_match_predicate)
    if after_asset_id is not None:
        asset_page_statement = asset_page_statement.where(MediaAssetRecord.media_asset_id > after_asset_id)
    page_asset_records = list(
        database_read_session.scalars(asset_page_statement.order_by(MediaAssetRecord.media_asset_id).limit(maximum_item_count + 1))
    )
    next_page_cursor = None
    if len(page_asset_records) > maximum_item_count:
        page_asset_records.pop()
        next_page_cursor = page_asset_records[-1].media_asset_id
    return RepositoryPageResult(page_asset_records, matched_asset_count, next_page_cursor)


def is_asset_name_registered(
    database_access_session: Session, asset_media_type: AssetMediaType, asset_name_key: str, *, excluded_asset_id: int | None = None
) -> bool:
    """Check ownership in the same name scope as the asset uniqueness constraint.

    Args:
        database_access_session: Current recovery read or rename transaction.
        asset_media_type: Category owning the target directory.
        asset_name_key: Normalized name shared by all spellings of the target.
        excluded_asset_id: Current owner to ignore when renaming an asset.
    """
    name_owner_query = select(MediaAssetRecord.media_asset_id).where(
        MediaAssetRecord.asset_media_type == asset_media_type,
        MediaAssetRecord.asset_name_key == asset_name_key,
    )
    if excluded_asset_id is not None:
        name_owner_query = name_owner_query.where(MediaAssetRecord.media_asset_id != excluded_asset_id)
    return database_access_session.scalar(name_owner_query.limit(1)) is not None


def find_asset_records_by_name(
    database_read_session: Session,
    asset_name_key: str,
    maximum_item_count: int,
) -> RepositoryPageResult[MediaAssetRecord, int]:
    """Find exact-name asset candidates across media types.

    Args:
        database_read_session: Caller-owned database session.
        asset_name_key: Normalized asset name lookup key.
        maximum_item_count: Maximum asset records returned in one page.

    Returns:
        Full candidate count together with identifier-ordered asset records.
    """
    asset_name_predicate: ColumnElement[bool] = MediaAssetRecord.asset_name_key == asset_name_key
    return load_asset_id_page(
        database_read_session,
        asset_name_predicate,
        matched_asset_count=get_matching_asset_count(database_read_session, asset_name_predicate),
        maximum_item_count=maximum_item_count,
    )


def list_asset_items(
    database_read_session: Session,
    asset_filter_criteria: AssetFilterInput,
    *,
    asset_sort_field: AssetSortFieldName = "created",
    asset_sort_direction: SortDirectionValue = "desc",
    asset_page_key: AssetPageKey | None = None,
    maximum_item_count: int = DEFAULT_PAGE_ITEM_COUNT,
) -> RepositoryPageResult[AssetListItem, AssetPageKey]:
    """List filtered assets with stable keyset pages and aggregate file facts.

    Args:
        database_read_session: Caller-owned database session.
        asset_filter_criteria: Normalized asset filters shared with statistics.
        asset_sort_field: Selected asset sort field.
        asset_sort_direction: Selected ascending or descending direction.
        asset_page_key: Previous page cursor for keyset continuation.
        maximum_item_count: Maximum asset items returned in one page.

    Returns:
        Full filter match count together with projected asset items.
    """
    filtered_asset_statement = _build_asset_filter_statement(asset_filter_criteria)
    matched_asset_count = (
        database_read_session.scalar(filtered_asset_statement.with_only_columns(func.count(), maintain_column_froms=True).order_by(None))
        or 0
    )
    if asset_page_key is not None:
        filtered_asset_statement = filtered_asset_statement.where(
            _build_asset_cursor_clause(asset_sort_field, asset_sort_direction, asset_page_key)
        )
    ordered_asset_statement = _apply_asset_sort_order(filtered_asset_statement, asset_sort_field, asset_sort_direction)
    page_asset_records = list(database_read_session.scalars(ordered_asset_statement.limit(maximum_item_count + 1)))
    next_page_cursor = None
    if len(page_asset_records) > maximum_item_count:
        page_asset_records.pop()
        last_asset_record = page_asset_records[-1]
        sorted_asset_column = _resolve_asset_sort_column(asset_sort_field)
        sort_attribute_value = getattr(last_asset_record, sorted_asset_column.key)
        next_page_cursor = AssetPageKey(
            str(sort_attribute_value) if sort_attribute_value is not None else None,
            last_asset_record.media_asset_id,
        )

    asset_record_ids = [selected_asset_record.media_asset_id for selected_asset_record in page_asset_records]
    file_count_records = _load_asset_file_counts(database_read_session, asset_record_ids)
    file_match_records = _load_asset_file_matches(
        database_read_session,
        asset_record_ids,
        asset_filter_criteria.search_query_text,
    )
    projected_asset_items = []
    for selected_asset_record in page_asset_records:
        file_count_record = file_count_records.get(selected_asset_record.media_asset_id, AssetFileCountRecord(0, 0, 0))
        effective_frame_count = 0 if selected_asset_record.asset_media_type == "video" else file_count_record.registered_file_count
        unknown_exposure_count = effective_frame_count if selected_asset_record.asset_exposure_seconds is None else 0
        total_exposure_seconds, unexcluded_exposure_seconds = calculate_sequence_exposure(
            selected_asset_record.asset_media_type,
            selected_asset_record.asset_exposure_seconds,
            file_count_record.registered_file_count,
            file_count_record.excluded_file_count,
        )
        projected_asset_items.append(
            AssetListItem(
                selected_asset_record=selected_asset_record,
                registered_file_count=file_count_record.registered_file_count,
                excluded_file_count=file_count_record.excluded_file_count,
                registered_size_bytes=file_count_record.registered_size_bytes,
                total_exposure_seconds=total_exposure_seconds,
                unexcluded_exposure_seconds=unexcluded_exposure_seconds,
                unknown_exposure_count=unknown_exposure_count,
                matched_file_record=file_match_records.get(selected_asset_record.media_asset_id),
                has_matrix_format=file_count_record.has_matrix_format,
            )
        )
    return RepositoryPageResult(
        page_item_records=projected_asset_items,
        matched_record_count=matched_asset_count,
        next_page_cursor=next_page_cursor,
    )


def _build_asset_statistics_statement(
    asset_filter_criteria: AssetFilterInput,
    *,
    is_filter_grouped: bool = False,
):
    """Build the aggregate asset statement shared by totals and groups.

    Args:
        asset_filter_criteria: Normalized asset filters shared with page queries.
        is_filter_grouped: Whether the first selected column is the filter ID.

    Returns:
        Aggregate SQL statement yielding one statistics row per group.
    """
    asset_filter_statement = _build_asset_filter_statement(asset_filter_criteria)
    file_total_statement = (
        select(
            ManagedFileRecord.media_asset_id.label("asset_id"),
            *build_file_count_columns(),
            build_file_size_column(),
        )
        .group_by(ManagedFileRecord.media_asset_id)
        .subquery()
    )
    effective_file_count = case(
        (MediaAssetRecord.asset_media_type == "video", 0),
        else_=func.coalesce(file_total_statement.c.registered_file_count, 0),
    )
    unexcluded_file_count = case(
        (MediaAssetRecord.asset_media_type == "video", 0),
        else_=func.coalesce(file_total_statement.c.registered_file_count, 0) - func.coalesce(file_total_statement.c.excluded_file_count, 0),
    )
    total_exposure_expression = case(
        (
            and_(
                MediaAssetRecord.asset_media_type != "video",
                MediaAssetRecord.asset_exposure_seconds.is_not(None),
            ),
            MediaAssetRecord.asset_exposure_seconds * effective_file_count,
        )
    )
    unexcluded_exposure_expression = case(
        (
            and_(
                MediaAssetRecord.asset_media_type != "video",
                MediaAssetRecord.asset_exposure_seconds.is_not(None),
            ),
            MediaAssetRecord.asset_exposure_seconds * unexcluded_file_count,
        )
    )
    unknown_exposure_expression = case(
        (
            and_(
                MediaAssetRecord.asset_media_type != "video",
                MediaAssetRecord.asset_exposure_seconds.is_(None),
            ),
            effective_file_count,
        ),
        else_=0,
    )
    return asset_filter_statement.outerjoin(
        file_total_statement,
        file_total_statement.c.asset_id == MediaAssetRecord.media_asset_id,
    ).with_only_columns(
        MediaAssetRecord.media_asset_filter_id if is_filter_grouped else literal(None),
        func.count(MediaAssetRecord.media_asset_id),
        func.coalesce(
            func.sum(func.coalesce(file_total_statement.c.registered_file_count, 0)),
            0,
        ),
        func.coalesce(
            func.sum(func.coalesce(file_total_statement.c.excluded_file_count, 0)),
            0,
        ),
        func.coalesce(
            func.sum(func.coalesce(file_total_statement.c.registered_size_bytes, 0)),
            0,
        ),
        func.sum(total_exposure_expression),
        func.sum(unexcluded_exposure_expression),
        func.coalesce(func.sum(unknown_exposure_expression), 0),
        maintain_column_froms=True,
    )


def _build_asset_statistics_record(aggregate_result_row) -> AssetStatisticsRecord:
    """Normalize aggregate counts and byte totals into one projection record.

    Args:
        aggregate_result_row: One SQLAlchemy aggregate result row.

    Returns:
        Projection record with integral counts converted from database numbers.
    """
    return AssetStatisticsRecord(
        *(
            int(selected_column_value) if isinstance(selected_column_value, Decimal) else selected_column_value
            for selected_column_value in aggregate_result_row
        )
    )


def calculate_asset_statistics(
    database_read_session: Session,
    asset_filter_criteria: AssetFilterInput,
    *,
    statistics_group_kind: AssetStatisticsGroupKind = None,
) -> tuple[AssetStatisticsRecord, list[AssetStatisticsRecord]]:
    """Return aggregate totals for asset filters and optional grouping.

    Args:
        database_read_session: Caller-owned database session.
        asset_filter_criteria: Normalized asset filters shared with page queries.
        statistics_group_kind: Optional statistics grouping dimension.

    Returns:
        Aggregate totals together with optional grouped statistics records.
    """
    statistics_total_statement = _build_asset_statistics_statement(asset_filter_criteria)
    statistics_total_record = _build_asset_statistics_record(database_read_session.execute(statistics_total_statement).one())
    if statistics_group_kind is None:
        return statistics_total_record, []
    if statistics_group_kind == "frame_type_role":
        grouped_statistics_statement = (
            statistics_total_statement.add_columns(MediaAssetRecord.asset_frame_type, MediaAssetRecord.media_asset_role)
            .group_by(MediaAssetRecord.asset_frame_type, MediaAssetRecord.media_asset_role)
            .order_by(MediaAssetRecord.asset_frame_type.nulls_first(), MediaAssetRecord.media_asset_role)
        )
    else:
        grouped_statistics_statement = (
            _build_asset_statistics_statement(asset_filter_criteria, is_filter_grouped=True)
            .group_by(MediaAssetRecord.media_asset_filter_id)
            .order_by(MediaAssetRecord.media_asset_filter_id.nulls_first())
        )
    statistics_group_records = [
        _build_asset_statistics_record(statistics_group_row)
        for statistics_group_row in database_read_session.execute(grouped_statistics_statement)
    ]
    return statistics_total_record, statistics_group_records
