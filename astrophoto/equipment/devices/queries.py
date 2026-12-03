"""Persistence reads for equipment devices."""

from sqlalchemy import or_, select

from ...core.errors import StorageError
from ...database.equipment_models import Equipment
from ..queries import archived_condition, columns, name_in_use, page, search_text


def get(session, equipment_id):
    return session.get(Equipment, equipment_id)


def require(session, equipment_id):
    entity = get(session, equipment_id)
    if entity is None:
        raise StorageError("EQUIPMENT_NOT_FOUND")
    return entity


def members(session, ids):
    return list(session.scalars(select(Equipment).where(Equipment.id.in_(ids))))


def name_taken(session, name, *, excluding=None):
    return name_in_use(session, Equipment, name, excluding=excluding)


def list_devices(session, *, kind, q, archived, after, limit, sort):
    conditions = [archived_condition(Equipment, archived)]
    if kind:
        conditions.append(Equipment.equipment_type == kind)
    if q:
        match = search_text(session, q)
        conditions.append(or_(match(Equipment.name), match(Equipment.product_name)))
    return page(session, Equipment, conditions, sort=sort, after=after, limit=limit,
                filters={"q": q, "archived": archived, "type": kind}, describe=columns)
