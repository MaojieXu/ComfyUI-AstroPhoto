"""Equipment snapshots and reverse lookups used by Asset operations."""

from collections.abc import Collection
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ....domain.equipment import EquipmentType
from ...models import EquipmentSetup
from ...models.assets import Asset
from ..equipment.devices import get_devices_by_ids
from ..equipment.setups import load_setup_members
from .types import AssetPageResult, EquipmentBasis

type EquipmentUsageKind = EquipmentType | Literal["equipment_setup"]


def load_equipment_basis(
    session: Session,
    equipment_ids: Collection[int],
    setup_id: int | None = None,
) -> EquipmentBasis:
    equipment = get_devices_by_ids(session, equipment_ids)
    setup = session.get(EquipmentSetup, setup_id) if setup_id is not None else None
    members = load_setup_members(session, [setup_id]) if setup_id is not None else {}
    return EquipmentBasis(equipment, setup, members)


def _snapshot_member_match(kind: EquipmentUsageKind, equipment_id: int):
    member = func.json_each(Asset.equipment_snapshot, "$.members").table_valued("key", "value").alias("snapshot_member")
    return (
        select(1)
        .select_from(member)
        .where(
            func.json_extract(member.c.value, "$.id") == equipment_id,
            func.json_extract(member.c.value, "$.equipment_type") == kind,
        )
        .correlate(Asset)
        .exists()
    )


def _setup_snapshot_match(setup_id: int):
    return func.json_extract(Asset.equipment_snapshot, "$.setup.id") == setup_id


def equipment_usage(
    session: Session,
    kind: EquipmentUsageKind,
    equipment_id: int,
    *,
    after: int | None = None,
    limit: int = 50,
) -> AssetPageResult[Asset, int]:
    if kind == "equipment_setup":
        predicate = or_(Asset.equipment_setup_id == equipment_id, _setup_snapshot_match(equipment_id))
    else:
        direct_column = {
            "camera": Asset.camera_id,
            "primary_optics": Asset.primary_optics_id,
            "filter": Asset.filter_id,
        }.get(kind)
        predicates = [_snapshot_member_match(kind, equipment_id)]
        if direct_column is not None:
            predicates.append(direct_column == equipment_id)
        predicate = or_(*predicates)

    base = select(Asset).where(predicate)
    total = session.scalar(select(func.count()).select_from(base.order_by(None).subquery())) or 0
    if after is not None:
        base = base.where(Asset.id > after)
    items = list(session.scalars(base.order_by(Asset.id).limit(limit + 1)))
    next_key = None
    if len(items) > limit:
        items.pop()
        next_key = items[-1].id
    return AssetPageResult(items, total, next_key)
