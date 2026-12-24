"""Asset searches and inventory aggregates using the same predicates."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pydantic import MISSING
from sqlalchemy import Select, and_, case, func, literal, or_, select
from sqlalchemy.orm import Session

from ....domain.assets import sequence_exposure
from ....schemas.assets import AssetFilters, AssetSort, StatisticsGroup
from ....schemas.common import SortDirection
from ...models.assets import Asset, ManagedFile
from .types import AssetFileMatch, AssetListItem, AssetPageKey, AssetPageResult, AssetStatisticsRow

type GroupBy = StatisticsGroup | None


def registered_bytes(session: Session) -> int:
    """Return the total registered file size as a Python integer."""
    return int(session.scalar(select(func.sum(ManagedFile.size_bytes))) or 0)


@dataclass(frozen=True, slots=True)
class _FileCounts:
    file_count: int
    excluded_count: int
    size_bytes: int
    matrix: bool = False


def _file_match(query: str):
    """Build a match expression for file search."""
    folded = query.casefold()
    return or_(
        func.strpos(func.casefold(ManagedFile.original_filename.collate("pg_unicode_fast")), folded) > 0,
        func.strpos(func.casefold(ManagedFile.stored_filename.collate("pg_unicode_fast")), folded) > 0,
    )


def _filtered_assets(filters: AssetFilters) -> Select[tuple[Asset]]:
    """Apply the same asset predicates to pages and statistics."""
    statement = select(Asset)
    if filters.asset_ids is not MISSING:
        statement = statement.where(Asset.id.in_(filters.asset_ids))
    for field, column in (
        ("media_type", Asset.media_type),
        ("frame_type", Asset.frame_type),
        ("role", Asset.role),
    ):
        values = getattr(filters, field)
        if values is not MISSING:
            statement = statement.where(column.in_(values))

    if filters.origin is not MISSING:
        statement = statement.where(Asset.origin == filters.origin)

    if filters.calibration_state is not MISSING:
        states = set(filters.calibration_state)
        calibration_terms = []
        if "calibrated" in states:
            calibration_terms.append(Asset.is_calibrated.is_(True))
        if "uncalibrated" in states:
            calibration_terms.append(Asset.is_calibrated.is_(False))
        if "undeclared" in states:
            calibration_terms.append(Asset.is_calibrated.is_(None))
        statement = statement.where(or_(*calibration_terms))

    for field, column in (
        ("exposure_s", Asset.exposure_s),
        ("gain", Asset.gain),
        ("temperature_c", Asset.temperature_c),
        ("bin", Asset.bin),
        ("camera_id", Asset.camera_id),
        ("primary_optics_id", Asset.primary_optics_id),
        ("equipment_setup_id", Asset.equipment_setup_id),
    ):
        value = getattr(filters, field)
        if value is not MISSING:
            statement = statement.where(column == value)

    if filters.filter_id is not MISSING:
        statement = statement.where(Asset.filter_id.in_(filters.filter_id))

    if filters.captured_from is not MISSING:
        statement = statement.where(Asset.captured_at_utc >= filters.captured_from)
    if filters.captured_before is not MISSING:
        statement = statement.where(Asset.captured_at_utc < filters.captured_before)

    if filters.q:
        folded = filters.q.casefold()
        file_hit = select(ManagedFile.id).where(ManagedFile.asset_id == Asset.id, _file_match(filters.q)).exists()
        statement = statement.where(
            or_(
                func.strpos(Asset.name_key, folded) > 0,
                func.strpos(func.casefold(func.coalesce(Asset.target, "").collate("pg_unicode_fast")), folded) > 0,
                file_hit,
            )
        )
    return statement


_NUMERIC_SORTS = ("exposure_s", "gain", "temperature_c")


def _sort_column(sort: AssetSort):
    return {
        "name": Asset.name_key,
        "captured": Asset.captured_at_utc,
        "created": Asset.created_at_utc,
        "updated": Asset.updated_at_utc,
        "exposure_s": Asset.exposure_s,
        "gain": Asset.gain,
        "temperature_c": Asset.temperature_c,
    }[sort]


def _after_clause(sort: AssetSort, direction: SortDirection, after: AssetPageKey):
    column = _sort_column(sort)
    id_comparison = Asset.id > after.asset_id if direction == "asc" else Asset.id < after.asset_id
    if after.sort_value is None:
        return and_(column.is_(None), id_comparison)
    value = float(after.sort_value) if sort in _NUMERIC_SORTS else after.sort_value
    comparison = column > value if direction == "asc" else column < value
    later = or_(comparison, and_(column == value, id_comparison))
    return or_(column.is_(None), later) if sort == "captured" or sort in _NUMERIC_SORTS else later


def _ordered_assets(statement: Select[tuple[Asset]], sort: AssetSort, direction: SortDirection):
    column = _sort_column(sort)
    order = column.asc() if direction == "asc" else column.desc()
    id_order = Asset.id.asc() if direction == "asc" else Asset.id.desc()
    if sort == "captured" or sort in _NUMERIC_SORTS:
        return statement.order_by(case((column.is_(None), 1), else_=0).asc(), order, id_order)
    return statement.order_by(order, id_order)


def _file_count_rows(session: Session, asset_ids: Sequence[int]) -> dict[int, _FileCounts]:
    """Aggregate managed file counts for the requested assets."""
    if not asset_ids:
        return {}
    statement = (
        select(
            ManagedFile.asset_id,
            func.count(ManagedFile.id),
            func.coalesce(func.sum(case((ManagedFile.excluded.is_(True), 1), else_=0)), 0),
            func.coalesce(func.sum(ManagedFile.size_bytes), 0),
            func.min(ManagedFile.file_format),
        )
        .where(ManagedFile.asset_id.in_(asset_ids))
        .group_by(ManagedFile.asset_id)
    )
    return {
        asset_id: _FileCounts(file_count, excluded_count, int(size_bytes), fmt == "npy")
        for asset_id, file_count, excluded_count, size_bytes, fmt in session.execute(statement)
    }


def _file_matches(session: Session, asset_ids: Sequence[int], query: str) -> dict[int, AssetFileMatch]:
    if not asset_ids or not query:
        return {}
    ranked = (
        select(
            ManagedFile.asset_id.label("asset_id"),
            ManagedFile.id.label("file_id"),
            ManagedFile.position.label("position"),
            ManagedFile.original_filename.label("name"),
            ManagedFile.stored_filename.label("stored_filename"),
            func.row_number().over(partition_by=ManagedFile.asset_id, order_by=(ManagedFile.position, ManagedFile.id)).label("rank"),
        )
        .where(ManagedFile.asset_id.in_(asset_ids), _file_match(query))
        .subquery()
    )
    statement = select(ranked).where(ranked.c.rank == 1)
    return {row.asset_id: AssetFileMatch(row.file_id, row.position, row.name, row.stored_filename) for row in session.execute(statement)}


def get_asset(session: Session, asset_id: int) -> Asset | None:
    return session.get(Asset, asset_id)


def find_by_name(session: Session, key: str, limit: int) -> AssetPageResult[Asset, int]:
    statement = select(Asset).where(Asset.name_key == key)
    total = session.execute(select(func.count()).select_from(statement.subquery())).scalar_one()
    items = list(session.scalars(statement.order_by(Asset.id).limit(limit + 1)))
    next_key = None
    if len(items) > limit:
        items.pop()
        next_key = items[-1].id
    return AssetPageResult(items, total, next_key)


def list_assets(
    session: Session,
    filters: AssetFilters,
    *,
    sort: AssetSort = "created",
    direction: SortDirection = "desc",
    after: AssetPageKey | None = None,
    limit: int = 50,
) -> AssetPageResult[AssetListItem, AssetPageKey]:
    statement = _filtered_assets(filters)
    total = session.execute(select(func.count()).select_from(statement.order_by(None).subquery())).scalar_one()
    if after is not None:
        statement = statement.where(_after_clause(sort, direction, after))
    items = list(session.scalars(_ordered_assets(statement, sort, direction).limit(limit + 1)))
    next_key = None
    if len(items) > limit:
        items.pop()
        last = items[-1]
        value = getattr(last, _sort_column(sort).key)
        next_key = AssetPageKey(str(value) if value is not None else None, last.id)

    asset_ids = [item.id for item in items]
    counts = _file_count_rows(session, asset_ids)
    matches = _file_matches(session, asset_ids, filters.q)
    projected = []
    for item in items:
        facts = counts.get(item.id, _FileCounts(0, 0, 0))
        frame_count = 0 if item.media_type == "video" else facts.file_count
        unknown = frame_count if item.exposure_s is None else 0
        total_exposure, unexcluded_exposure = sequence_exposure(item.media_type, item.exposure_s, facts.file_count, facts.excluded_count)
        projected.append(
            AssetListItem(
                item,
                facts.file_count,
                facts.excluded_count,
                facts.size_bytes,
                total_exposure,
                unexcluded_exposure,
                unknown,
                matches.get(item.id),
                facts.matrix,
            )
        )
    return AssetPageResult(projected, total, next_key)


def _statistics_statement(filters: AssetFilters, *, grouped: bool = False):
    matched = _filtered_assets(filters).with_only_columns(Asset.id).order_by(None).subquery()
    file_totals = (
        select(
            ManagedFile.asset_id.label("asset_id"),
            func.count(ManagedFile.id).label("file_count"),
            func.coalesce(func.sum(case((ManagedFile.excluded.is_(True), 1), else_=0)), 0).label("excluded_count"),
            func.coalesce(func.sum(ManagedFile.size_bytes), 0).label("size_bytes"),
        )
        .group_by(ManagedFile.asset_id)
        .subquery()
    )
    frame_count = case((Asset.media_type == "video", 0), else_=func.coalesce(file_totals.c.file_count, 0))
    unexcluded_count = case(
        (Asset.media_type == "video", 0),
        else_=func.coalesce(file_totals.c.file_count, 0) - func.coalesce(file_totals.c.excluded_count, 0),
    )
    total_exposure = case((and_(Asset.media_type != "video", Asset.exposure_s.is_not(None)), Asset.exposure_s * frame_count))
    unexcluded_exposure = case((and_(Asset.media_type != "video", Asset.exposure_s.is_not(None)), Asset.exposure_s * unexcluded_count))
    unknown_exposure_count = case(
        (and_(Asset.media_type != "video", Asset.exposure_s.is_(None)), frame_count),
        else_=0,
    )
    return (
        select(
            Asset.filter_id if grouped else literal(None),
            func.count(Asset.id),
            func.coalesce(func.sum(func.coalesce(file_totals.c.file_count, 0)), 0),
            func.coalesce(func.sum(func.coalesce(file_totals.c.excluded_count, 0)), 0),
            func.coalesce(func.sum(func.coalesce(file_totals.c.size_bytes, 0)), 0),
            func.sum(total_exposure),
            func.sum(unexcluded_exposure),
            func.coalesce(func.sum(unknown_exposure_count), 0),
        )
        .select_from(Asset)
        .join(matched, matched.c.id == Asset.id)
        .outerjoin(file_totals, file_totals.c.asset_id == Asset.id)
    )


def _statistics_row(row) -> AssetStatisticsRow:
    """Normalize aggregate counts and byte totals into the response model."""
    return AssetStatisticsRow(*(int(value) if isinstance(value, Decimal) else value for value in row))


def asset_statistics(
    session: Session, filters: AssetFilters, *, group_by: GroupBy = None
) -> tuple[AssetStatisticsRow, list[AssetStatisticsRow]]:
    """Return totals for the selected asset filters and grouping."""
    statement = _statistics_statement(filters)
    totals = _statistics_row(session.execute(statement).one())
    if group_by is None:
        return totals, []
    if group_by == "frame_type_role":
        grouped = (
            statement.add_columns(Asset.frame_type, Asset.role)
            .group_by(Asset.frame_type, Asset.role)
            .order_by(Asset.frame_type.nulls_first(), Asset.role)
        )
    else:
        grouped = _statistics_statement(filters, grouped=True).group_by(Asset.filter_id).order_by(Asset.filter_id.nulls_first())
    groups = [_statistics_row(row) for row in session.execute(grouped)]
    return totals, groups
