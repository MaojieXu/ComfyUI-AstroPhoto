"""Optical train mutations using the transaction supplied by the use case."""

from ...database.equipment_models import OpticalTrain
from ..writes import insert_record, now, revise_record


def create(session, values):
    return insert_record(session, OpticalTrain, values)


def patch(session, train, changes):
    revise_record(session, train, "DRAFT_VERSION_CONFLICT", "apply_train_change", **changes)


def set_archived(session, train, archived):
    archived_at = (train.archived_at_utc or now()) if archived else None
    revise_record(session, train, "REVISION_CONFLICT", "apply_train_change", archived_at_utc=archived_at)


def remove(session, train):
    revise_record(session, train, "REVISION_CONFLICT", "delete_train", deleted_at_utc=now())


def detach_device(session, train, equipment_id):
    changes = {}
    for field in ("camera_id", "primary_optics_id", "accessory_id"):
        if getattr(train, field) == equipment_id:
            changes[field] = None
    for field in ("filter_ids", "other_ids"):
        members = getattr(train, field)
        if equipment_id in members:
            changes[field] = [member for member in members if member != equipment_id]
    revise_record(session, train, "REVISION_CONFLICT", "detach_train_reference", **changes)
