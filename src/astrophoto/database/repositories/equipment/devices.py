"""Physical equipment queries. ID lookups include inactive devices."""

from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.orm import Session

from ....core.constants import DEFAULT_PAGE_ITEM_COUNT
from ....domain.equipment import EquipmentSort, EquipmentType, ProfileStatus, name_key
from ....schemas.common import SortDirection
from ...models import Equipment
from .queries import PageKey, PageResult, device_matches, profile_page


def list_devices(
    session: Session,
    *,
    keyword: str = "",
    exact_name: str | None = None,
    equipment_type: EquipmentType | None = None,
    status: ProfileStatus | None = "active",
    sort: EquipmentSort = "created",
    direction: SortDirection = "desc",
    after: PageKey | None = None,
    limit: int = DEFAULT_PAGE_ITEM_COUNT,
) -> PageResult[Equipment, PageKey]:
    statement = select(Equipment)
    if equipment_type is not None:
        statement = statement.where(Equipment.equipment_type == equipment_type)
    if exact_name is not None:
        statement = statement.where(Equipment.name_key == name_key(exact_name))
    elif folded := name_key(keyword):
        statement = statement.where(device_matches(folded))
    return profile_page(session, Equipment, statement, status=status, sort=sort, direction=direction, after=after, limit=limit)


def get_devices_by_ids(session: Session, equipment_ids: Collection[int]) -> dict[int, Equipment]:
    if not equipment_ids:
        return {}
    statement = select(Equipment).where(Equipment.id.in_(equipment_ids))
    return {device.id: device for device in session.scalars(statement)}


def get_devices_by_name_keys(session: Session, keys: Collection[str]) -> dict[str, Equipment]:
    """Include inactive records so the service can distinguish retained and newly added members."""
    if not keys:
        return {}
    statement = select(Equipment).where(Equipment.name_key.in_(keys))
    return {device.name_key: device for device in session.scalars(statement)}
