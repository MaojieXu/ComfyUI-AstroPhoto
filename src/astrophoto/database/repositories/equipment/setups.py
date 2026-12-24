"""Page setup parents first, then load all members of the selected setups."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy import case, delete, func, insert, or_, select
from sqlalchemy.orm import Session

from ....core.constants import DEFAULT_PAGE_ITEM_COUNT
from ....domain.equipment import EQUIPMENT_TYPES, EquipmentSort, EquipmentType, ProfileStatus, name_key
from ....schemas.common import SortDirection
from ...models import Equipment, EquipmentSetup, EquipmentSetupMember
from .queries import PageKey, PageResult, device_matches, profile_page


@dataclass(frozen=True, slots=True)
class Member:
    role: EquipmentType
    position: int
    equipment_id: int
    equipment_type: EquipmentType
    name: str
    product_name: str
    status: ProfileStatus
    row_version: int


def list_setups(
    session: Session,
    *,
    keyword: str = "",
    exact_name: str | None = None,
    status: ProfileStatus | None = "active",
    sort: EquipmentSort = "created",
    direction: SortDirection = "desc",
    after: PageKey | None = None,
    limit: int = DEFAULT_PAGE_ITEM_COUNT,
) -> PageResult[EquipmentSetup, PageKey]:
    """List equipment setups with stable ordering and cursor pagination."""
    statement = select(EquipmentSetup)
    if exact_name is not None:
        statement = statement.where(EquipmentSetup.name_key == name_key(exact_name))
    elif folded := name_key(keyword):
        # Membership matches include inactive equipment. Status filters only the parent.
        matching_member = (
            select(EquipmentSetupMember.equipment_id)
            .join(Equipment, Equipment.id == EquipmentSetupMember.equipment_id)
            .where(EquipmentSetupMember.setup_id == EquipmentSetup.id, device_matches(folded))
            .exists()
        )
        statement = statement.where(or_(func.strpos(EquipmentSetup.name_key, folded) > 0, matching_member))
    return profile_page(session, EquipmentSetup, statement, status=status, sort=sort, direction=direction, after=after, limit=limit)


def load_setup_members(session: Session, setup_ids: Collection[int]) -> dict[int, list[Member]]:
    grouped: dict[int, list[Member]] = {key: [] for key in setup_ids}
    if not grouped:
        return grouped
    link = EquipmentSetupMember
    role_order = case({role: index for index, role in enumerate(EQUIPMENT_TYPES)}, value=link.role)
    statement = (
        select(
            link.setup_id,
            link.role,
            link.position,
            link.equipment_id,
            Equipment.equipment_type,
            Equipment.name,
            Equipment.product_name,
            Equipment.status,
            Equipment.row_version,
        )
        .join(Equipment, Equipment.id == link.equipment_id)
        .where(link.setup_id.in_(setup_ids))
        .order_by(link.setup_id, role_order, link.position)
    )
    for setup_id, role, position, equipment_id, kind, name, product, status, version in session.execute(statement):
        grouped[setup_id].append(Member(role, position, equipment_id, kind, name, product, status, version))
    return grouped


def replace_setup_members(
    session: Session,
    setup_id: int,
    replacements: Mapping[EquipmentType, Sequence[int]],
) -> None:
    """Replace validated roles in the caller's write transaction. Empty sequences clear a role."""
    if not replacements:
        return
    link = EquipmentSetupMember
    # Free all affected unique positions before inserting any new ordering.
    session.execute(delete(link).where(link.setup_id == setup_id, link.role.in_(tuple(replacements))))
    insert_setup_members(session, setup_id, replacements)


def insert_setup_members(session: Session, setup_id: int, members: Mapping[EquipmentType, Sequence[int]]) -> None:
    """Insert a new setup's roles or refill positions freed by a replacement."""
    rows = [
        {"setup_id": setup_id, "equipment_id": device_id, "role": role, "position": position}
        for role, ids in members.items()
        for position, device_id in enumerate(ids)
    ]
    if rows:
        session.execute(insert(EquipmentSetupMember), rows)
