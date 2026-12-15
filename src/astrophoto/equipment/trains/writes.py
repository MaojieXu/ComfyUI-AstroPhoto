"""Optical train mutations using the transaction supplied by the use case."""

from ...database.equipment_models import OpticalTrain
from ... import change_log
from ..queries import columns
from ..writes import insert_record, now, revise_record


def update(session, row, changes):
    """Stage the actual change alongside the versioned row."""
    before = columns(row)
    revise_record(session, row, "REVISION_CONFLICT", "update_group", **changes)
    change_log.stage_equipment(session, "group", "update", before=before, after=columns(row))


def create(session, values):
    train = insert_record(session, OpticalTrain, values)
    change_log.stage_equipment(session, "group", "create", after=columns(train))
    return train


def remove(session, train):
    before = columns(train)
    revise_record(session, train, "REVISION_CONFLICT", "delete_train", deleted_at_utc=now())
    change_log.stage_equipment(session, "group", "delete", before=before)


def detach_device(session, train, equipment_id):
    before = columns(train)
    changes = {}
    for field in ("camera_id", "primary_optics_id", "accessory_id"):
        if getattr(train, field) == equipment_id:
            changes[field] = None
    for field in ("filter_ids", "other_ids"):
        members = getattr(train, field)
        if equipment_id in members:
            changes[field] = [member for member in members if member != equipment_id]
    revise_record(session, train, "REVISION_CONFLICT", "detach_train_reference", **changes)
    change_log.stage_equipment(session, "group", "update", before=before, after=columns(train))
