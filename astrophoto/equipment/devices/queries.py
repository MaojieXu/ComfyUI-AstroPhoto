"""Persistence reads for equipment devices."""

from sqlalchemy import or_, select

from ...core.errors import FailureEvidence, StorageError
from ...database.equipment_models import Equipment
from ..queries import columns, name_in_use, named_record, named_records, normalized_name_column, page, search_text
from ..rules import name_key

NOT_DELETED = Equipment.deleted_at_utc.is_(None)


def get(session, equipment_id):
    device = session.get(Equipment, equipment_id)
    return device if device is not None and device.deleted_at_utc is None else None


def by_name(session, name):
    return named_record(session, Equipment, name, conditions=(NOT_DELETED,))


def by_names(session, names):
    return named_records(session, Equipment, names, conditions=(NOT_DELETED,))


def require(session, equipment_id):
    entity = get(session, equipment_id)
    if entity is None:
        raise StorageError("EQUIPMENT_NOT_FOUND", diagnostic=FailureEvidence("resolve_device", "lookup_missing"))
    return entity


def members(session, ids):
    return list(session.scalars(select(Equipment).where(Equipment.id.in_(ids), NOT_DELETED)))


def name_taken(session, name, *, excluding=None):
    return name_in_use(session, Equipment, name, excluding=excluding)


def public_record(device):
    """Project a live device without its internal deletion marker."""
    result = columns(device)
    del result["deleted_at_utc"]
    return result


def list_devices(session, *, kind, q, after, limit, sort, exact_name=None):
    conditions = [NOT_DELETED]
    if kind:
        conditions.append(Equipment.equipment_type == kind)
    if q:
        match = search_text(session, q)
        conditions.append(or_(match(Equipment.name), match(Equipment.product_name)))
    filters = {"q": q, "type": kind}
    if exact_name is not None:
        filters["exact_name"] = name_key(exact_name)
        conditions.append(normalized_name_column(session, Equipment) == filters["exact_name"])
    return page(session, Equipment, conditions, sort=sort, after=after, limit=limit, filters=filters,
                describe=public_record)
