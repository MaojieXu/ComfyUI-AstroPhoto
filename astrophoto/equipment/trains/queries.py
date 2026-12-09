"""Read current trains, validated members and their public projections."""

from sqlalchemy import func, or_, select

from ...core.errors import FailureEvidence, StorageError
from ...database.equipment_models import Equipment, OpticalTrain
from ..queries import archived_condition, columns, name_in_use, named_record, normalized_name_column, page, search_text
from ..rules import name_key
from ..snapshots import train_members

NOT_DELETED = OpticalTrain.deleted_at_utc.is_(None)


def require(session, train_id):
    train = session.get(OpticalTrain, train_id)
    if train is None:
        raise StorageError("TRAIN_NOT_FOUND", diagnostic=FailureEvidence("resolve_train", "lookup_missing"))
    return train


def name_taken(session, name, *, excluding=None):
    return name_in_use(session, OpticalTrain, name, excluding=excluding, conditions=(NOT_DELETED,))


def by_name(session, name):
    return named_record(session, OpticalTrain, name, conditions=(NOT_DELETED,))


def using_device(session, equipment_id, *, include_deleted=False):
    statement = select(OpticalTrain)
    if not include_deleted:
        statement = statement.where(NOT_DELETED)
    for train in session.scalars(statement):
        members = train_members(session, train)
        if any(member.id == equipment_id for member in members):
            yield train


def describe(session, train, *, detail=False):
    devices = train_members(session, train)
    names = {device.id: device.name for device in devices}
    summary = {
        "camera": names.get(train.camera_id),
        "primary_optics": names.get(train.primary_optics_id),
        "accessories": [names[train.accessory_id]] if train.accessory_id is not None else [],
        "filters": [names[key] for key in train.filter_ids],
        "others": [names[key] for key in train.other_ids],
    }
    status = "published" if train.camera_id and train.primary_optics_id else "draft"
    if train.deleted_at_utc:
        status = "deleted"
    elif train.archived_at_utc:
        status = "archived"
    result = {**columns(train), "status": status, "summary": summary}
    if detail:
        result["components"] = [columns(device) for device in devices]
    return result


def list_trains(session, *, q, archived, after, limit, status, sort, exact_name=None):
    conditions = [NOT_DELETED, archived_condition(OpticalTrain, "true" if status == "archived" else archived)]
    complete = OpticalTrain.camera_id.is_not(None) & OpticalTrain.primary_optics_id.is_not(None)
    if status in ("draft", "published"):
        conditions.extend([OpticalTrain.archived_at_utc.is_(None), complete if status == "published" else ~complete])
    if q:
        match = search_text(session, q)
        matches_device = [
            Equipment.id == column for column in (OpticalTrain.camera_id, OpticalTrain.primary_optics_id, OpticalTrain.accessory_id)
        ]
        for members in (OpticalTrain.filter_ids, OpticalTrain.other_ids):
            entries = func.json_each(members).table_valued("value", joins_implicitly=True)
            matches_device.append(Equipment.id.in_(select(entries.c.value)))
        device_match = select(1).select_from(Equipment).where(or_(*matches_device), match(Equipment.name)).exists()
        conditions.append(or_(match(OpticalTrain.name), device_match))
    filters = {"q": q, "archived": archived, "status": status}
    if exact_name is not None:
        filters["exact_name"] = name_key(exact_name)
        conditions.append(normalized_name_column(session, OpticalTrain) == filters["exact_name"])
    return page(session, OpticalTrain, conditions, sort=sort, after=after, limit=limit,
                filters=filters, describe=lambda train: describe(session, train))
