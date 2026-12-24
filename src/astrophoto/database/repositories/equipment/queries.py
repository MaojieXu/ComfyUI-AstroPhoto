"""Shared predicates and keyset pagination for device and setup profiles."""

from dataclasses import dataclass

from sqlalchemy import ColumnElement, Select, func, or_, tuple_
from sqlalchemy.orm import Session

from ....domain.equipment import EquipmentSort, ProfileStatus
from ....schemas.common import SortDirection
from ...models import Equipment, EquipmentSetup

type PageKey = tuple[str, int]


@dataclass(frozen=True, slots=True)
class PageResult[T, K]:
    items: list[T]
    total: int
    next_key: K | None


def device_matches(folded: str) -> ColumnElement[bool]:
    """Build the device search predicate."""
    return or_(
        func.strpos(Equipment.name_key, folded) > 0,
        func.strpos(func.casefold(Equipment.product_name.collate("pg_unicode_fast")), folded) > 0,
    )


def profile_page[T: (Equipment, EquipmentSetup)](
    session: Session,
    model: type[T],
    statement: Select[tuple[T]],
    *,
    status: ProfileStatus | None,
    sort: EquipmentSort,
    direction: SortDirection,
    after: PageKey | None,
    limit: int,
) -> PageResult[T, PageKey]:
    if status is not None:
        statement = statement.where(model.status == status)
    # Count the same filtered parents before applying the continuation key.
    total = session.execute(statement.with_only_columns(func.count(), maintain_column_froms=True)).scalar_one()
    key = model.created_at_utc if sort == "created" else model.name_key
    if after is not None:
        pair, cursor = tuple_(key, model.id), tuple_(*after)
        statement = statement.where(pair > cursor if direction == "asc" else pair < cursor)
    ordering = (key, model.id) if direction == "asc" else (key.desc(), model.id.desc())
    items = list(session.scalars(statement.order_by(*ordering).limit(limit + 1)))
    next_key = None
    if len(items) > limit:
        items.pop()
        last = items[-1]
        next_key = (last.created_at_utc if sort == "created" else last.name_key, last.id)
    return PageResult(items, total, next_key)
