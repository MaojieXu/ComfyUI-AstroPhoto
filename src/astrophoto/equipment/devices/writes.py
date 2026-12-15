"""Device persistence mutations in the service's active write transaction."""

from ...database.equipment_models import Equipment
from ... import change_log
from ..queries import columns
from ..writes import insert_record, now, revise_record
from .schemas import CreateDevice


def update(session, row, changes):
    """Stage the actual change alongside the versioned row."""
    before = columns(row)
    revise_record(session, row, "REVISION_CONFLICT", "update_device", **changes)
    change_log.stage_equipment(session, "device", "update", before=before, after=columns(row))


def create(session, body: CreateDevice):
    device = insert_record(session, Equipment, body.model_dump())
    change_log.stage_equipment(session, "device", "create", after=columns(device))
    return device


def remove(session, device):
    change_log.stage_equipment(session, "device", "delete", before=columns(device))
    revise_record(session, device, "EQUIPMENT_VERSION_CONFLICT", "delete_equipment", deleted_at_utc=now())
