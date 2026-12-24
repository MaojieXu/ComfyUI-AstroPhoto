"""Current references include inactive setups and exclude historical capture markers."""

from typing import NamedTuple

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from ....core.constants import DEFAULT_PAGE_ITEM_COUNT
from ...models import EquipmentSetup, EquipmentSetupMember
from .queries import PageResult


class SetupReference(NamedTuple):
    id: int
    name: str


def count_setup_references(session: Session, equipment_id: int) -> int:
    # Each membership is unique per setup. Inactive setups still protect the device.
    statement = select(func.count()).select_from(EquipmentSetupMember).where(EquipmentSetupMember.equipment_id == equipment_id)
    return session.execute(statement).scalar_one()


def _references(equipment_id: int) -> Select[tuple[int, str]]:
    # The membership primary key guarantees at most one row per setup and device.
    return (
        select(EquipmentSetup.id, EquipmentSetup.name)
        .select_from(EquipmentSetup)
        .join(EquipmentSetupMember, EquipmentSetupMember.setup_id == EquipmentSetup.id)
        .where(EquipmentSetupMember.equipment_id == equipment_id)
    )


def list_setup_references(session: Session, equipment_id: int) -> list[SetupReference]:
    statement = _references(equipment_id).order_by(EquipmentSetup.name_key, EquipmentSetup.id)
    return [SetupReference(key, name) for key, name in session.execute(statement)]


def list_equipment_usage(
    session: Session, equipment_id: int, *, after: int | None = None, limit: int = DEFAULT_PAGE_ITEM_COUNT
) -> PageResult[SetupReference, int]:
    statement = _references(equipment_id)
    total = count_setup_references(session, equipment_id)
    if after is not None:
        statement = statement.where(EquipmentSetup.id > after)
    items = [SetupReference(key, name) for key, name in session.execute(statement.order_by(EquipmentSetup.id).limit(limit + 1))]
    next_key = None
    if len(items) > limit:
        items.pop()
        next_key = items[-1].id
    return PageResult(items, total, next_key)
